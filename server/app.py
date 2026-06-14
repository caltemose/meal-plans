from __future__ import annotations

import argparse
import json
import os
import sqlite3
from datetime import UTC, datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
WEB_DIR = ROOT / "web"

STANDING_PREFERENCES = [
    "Mediterranean diet baseline",
    "No garlic",
    "Avoid heavy dairy",
    "Avoid highly processed ingredients",
    "Dinner planning only",
    "Plan for 2 adults",
    "Favor meals that use what is already available",
    "Include some meals that create lunch leftovers",
]


def now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def database_path(env: str) -> Path:
    if env == "production":
        return DATA_DIR / "meal-planning.sqlite"
    return DATA_DIR / "meal-planning.dev.sqlite"


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path: Path) -> None:
    with connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS ingredients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                have INTEGER NOT NULL DEFAULT 1 CHECK (have IN (0, 1)),
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_ingredients_have_name
            ON ingredients (have, name)
            """
        )


def row_to_ingredient(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "have": bool(row["have"]),
        "notes": row["notes"],
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }


def normalize_name(value: str) -> str:
    return " ".join(value.strip().split())


def parse_json_body(handler: BaseHTTPRequestHandler) -> dict:
    length = int(handler.headers.get("Content-Length", "0"))
    if length == 0:
        return {}
    raw = handler.rfile.read(length)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError("Request body must be valid JSON") from exc
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object")
    return payload


def load_seed_names(seed_path: Path) -> list[str]:
    if not seed_path.exists():
        return []
    names: list[str] = []
    seen: set[str] = set()
    for line in seed_path.read_text(encoding="utf-8").splitlines():
        name = normalize_name(line)
        if not name or name.startswith("#"):
            continue
        key = name.casefold()
        if key in seen:
            continue
        seen.add(key)
        names.append(name)
    return names


def build_planning_snapshot(rows: list[sqlite3.Row]) -> dict:
    available = [row["name"] for row in rows if row["have"]]
    unavailable = [row["name"] for row in rows if not row["have"]]
    notes = [f"- {row['name']}: {row['notes']}" for row in rows if row["notes"]]
    generated_at = now_iso()
    date_slug = generated_at[:10]
    lines = [
        "# Current Ingredients",
        "",
        f"Generated: {generated_at}",
        "",
        "## Available",
        *(f"- {name}" for name in available),
        "",
        "## Not Currently Available",
        *(f"- {name}" for name in unavailable),
    ]
    if notes:
        lines.extend(["", "## Notes", *notes])
    return {
        "available": available,
        "unavailable": unavailable,
        "generatedAt": generated_at,
        "filename": f"{date_slug}-ingredient-snapshot.md",
        "markdown": "\n".join(lines).strip() + "\n",
    }


def build_available_ingredients_markdown(rows: list[sqlite3.Row]) -> str:
    available = [row["name"] for row in rows if row["have"]]
    notes = [f"- {row['name']}: {row['notes']}" for row in rows if row["have"] and row["notes"]]
    lines = [
        "## Available Ingredients",
        *(f"- {name}" for name in available),
    ]
    if notes:
        lines.extend(["", "## Notes", *notes])
    return "\n".join(lines).strip()


def build_planning_brief(rows: list[sqlite3.Row]) -> dict:
    snapshot = build_planning_snapshot(rows)
    generated_at = snapshot["generatedAt"]
    date_slug = generated_at[:10]
    lines = [
        "# Weekly Planning Brief",
        "",
        (
            "Create a weekly dinner meal plan using the brief below. Ask any "
            "clarifying questions needed before drafting the plan."
        ),
        "",
        f"Generated: {generated_at}",
        "",
        "## Standing Preferences",
        *(f"- {preference}" for preference in STANDING_PREFERENCES),
        "",
        "## This Week",
        "- Number of dinners:",
        "- Ingredients to use soon:",
        "- Ingredients in abundance:",
        "- Schedule constraints:",
        "- Cuisine/mood preferences:",
        "- Leftover goals:",
        "",
        "## Questions Before Planning",
        "- Are there any ingredients with limited quantities?",
        "- Are there any nights that need especially fast meals?",
        "- Are there any meals or cuisines to avoid this week?",
        "",
        "## Available Ingredients",
        "",
        build_available_ingredients_markdown(rows).removeprefix("## Available Ingredients").strip(),
        "",
        "## Request",
        (
            "Draft a weekly dinner plan with a grocery list and notes for likely "
            "lunch leftovers."
        ),
    ]
    return {
        "available": snapshot["available"],
        "unavailable": [],
        "generatedAt": generated_at,
        "filename": f"{date_slug}-planning-brief.md",
        "markdown": "\n".join(lines).strip() + "\n",
    }


class MealPlanningHandler(BaseHTTPRequestHandler):
    db_path: Path
    seed_path: Path
    app_env: str

    def log_message(self, format: str, *args) -> None:
        print(f"{self.address_string()} - {format % args}")

    def send_json(self, payload: dict | list, status: HTTPStatus = HTTPStatus.OK) -> None:
        encoded = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def send_error_json(self, message: str, status: HTTPStatus) -> None:
        self.send_json({"error": message}, status)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            self.send_json({"ok": True, "env": self.app_env, "database": str(self.db_path)})
            return
        if parsed.path == "/api/ingredients":
            self.handle_list_ingredients(parsed.query)
            return
        if parsed.path == "/api/planning-snapshot":
            self.handle_planning_snapshot()
            return
        if parsed.path == "/api/planning-brief":
            self.handle_planning_brief()
            return
        self.serve_static(parsed.path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/ingredients":
            self.handle_create_ingredient()
            return
        if parsed.path == "/api/import-seed":
            self.handle_import_seed()
            return
        self.send_error_json("Not found", HTTPStatus.NOT_FOUND)

    def do_PATCH(self) -> None:
        parsed = urlparse(self.path)
        ingredient_id = self.parse_ingredient_id(parsed.path)
        if ingredient_id is None:
            self.send_error_json("Not found", HTTPStatus.NOT_FOUND)
            return
        self.handle_update_ingredient(ingredient_id)

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        ingredient_id = self.parse_ingredient_id(parsed.path)
        if ingredient_id is None:
            self.send_error_json("Not found", HTTPStatus.NOT_FOUND)
            return
        self.handle_delete_ingredient(ingredient_id)

    def parse_ingredient_id(self, path: str) -> int | None:
        prefix = "/api/ingredients/"
        if not path.startswith(prefix):
            return None
        raw_id = path.removeprefix(prefix)
        if not raw_id.isdigit():
            return None
        return int(raw_id)

    def handle_list_ingredients(self, query: str) -> None:
        params = parse_qs(query)
        search = normalize_name(params.get("q", [""])[0])
        with connect(self.db_path) as conn:
            if search:
                rows = conn.execute(
                    """
                    SELECT * FROM ingredients
                    WHERE name LIKE ? OR notes LIKE ?
                    ORDER BY have DESC, name ASC
                    """,
                    (f"%{search}%", f"%{search}%"),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM ingredients
                    ORDER BY have DESC, name ASC
                    """
                ).fetchall()
        self.send_json([row_to_ingredient(row) for row in rows])

    def handle_create_ingredient(self) -> None:
        try:
            payload = parse_json_body(self)
            name = normalize_name(str(payload.get("name", "")))
            notes = str(payload.get("notes", "")).strip()
            have = 1 if payload.get("have", True) else 0
            if not name:
                self.send_error_json("Ingredient name is required", HTTPStatus.BAD_REQUEST)
                return
            timestamp = now_iso()
            with connect(self.db_path) as conn:
                cursor = conn.execute(
                    """
                    INSERT INTO ingredients (name, have, notes, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (name, have, notes, timestamp, timestamp),
                )
                row = conn.execute(
                    "SELECT * FROM ingredients WHERE id = ?", (cursor.lastrowid,)
                ).fetchone()
            self.send_json(row_to_ingredient(row), HTTPStatus.CREATED)
        except sqlite3.IntegrityError:
            self.send_error_json("That ingredient already exists", HTTPStatus.CONFLICT)
        except ValueError as exc:
            self.send_error_json(str(exc), HTTPStatus.BAD_REQUEST)

    def handle_update_ingredient(self, ingredient_id: int) -> None:
        try:
            payload = parse_json_body(self)
            allowed = {"name", "have", "notes"}
            updates = [key for key in allowed if key in payload]
            if not updates:
                self.send_error_json("No supported fields provided", HTTPStatus.BAD_REQUEST)
                return

            assignments: list[str] = []
            values: list[object] = []
            if "name" in payload:
                name = normalize_name(str(payload["name"]))
                if not name:
                    self.send_error_json("Ingredient name is required", HTTPStatus.BAD_REQUEST)
                    return
                assignments.append("name = ?")
                values.append(name)
            if "have" in payload:
                assignments.append("have = ?")
                values.append(1 if payload["have"] else 0)
            if "notes" in payload:
                assignments.append("notes = ?")
                values.append(str(payload["notes"]).strip())

            assignments.append("updated_at = ?")
            values.append(now_iso())
            values.append(ingredient_id)

            with connect(self.db_path) as conn:
                cursor = conn.execute(
                    f"UPDATE ingredients SET {', '.join(assignments)} WHERE id = ?",
                    values,
                )
                if cursor.rowcount == 0:
                    self.send_error_json("Ingredient not found", HTTPStatus.NOT_FOUND)
                    return
                row = conn.execute(
                    "SELECT * FROM ingredients WHERE id = ?", (ingredient_id,)
                ).fetchone()
            self.send_json(row_to_ingredient(row))
        except sqlite3.IntegrityError:
            self.send_error_json("That ingredient already exists", HTTPStatus.CONFLICT)
        except ValueError as exc:
            self.send_error_json(str(exc), HTTPStatus.BAD_REQUEST)

    def handle_delete_ingredient(self, ingredient_id: int) -> None:
        with connect(self.db_path) as conn:
            cursor = conn.execute("DELETE FROM ingredients WHERE id = ?", (ingredient_id,))
        if cursor.rowcount == 0:
            self.send_error_json("Ingredient not found", HTTPStatus.NOT_FOUND)
            return
        self.send_response(HTTPStatus.NO_CONTENT)
        self.end_headers()

    def handle_import_seed(self) -> None:
        names = load_seed_names(self.seed_path)
        timestamp = now_iso()
        imported: list[str] = []
        skipped: list[str] = []
        with connect(self.db_path) as conn:
            for name in names:
                try:
                    conn.execute(
                        """
                        INSERT INTO ingredients (name, have, notes, created_at, updated_at)
                        VALUES (?, 1, '', ?, ?)
                        """,
                        (name, timestamp, timestamp),
                    )
                    imported.append(name)
                except sqlite3.IntegrityError:
                    skipped.append(name)
        self.send_json({"imported": imported, "skipped": skipped})

    def handle_planning_snapshot(self) -> None:
        with connect(self.db_path) as conn:
            rows = conn.execute("SELECT * FROM ingredients ORDER BY name ASC").fetchall()
        self.send_json(build_planning_snapshot(rows))

    def handle_planning_brief(self) -> None:
        with connect(self.db_path) as conn:
            rows = conn.execute("SELECT * FROM ingredients ORDER BY name ASC").fetchall()
        self.send_json(build_planning_brief(rows))

    def serve_static(self, path: str) -> None:
        if path in {"", "/"}:
            target = WEB_DIR / "index.html"
        else:
            target = (WEB_DIR / path.lstrip("/")).resolve()
            if WEB_DIR.resolve() not in target.parents and target != WEB_DIR.resolve():
                self.send_error_json("Not found", HTTPStatus.NOT_FOUND)
                return
        if not target.exists() or not target.is_file():
            self.send_error_json("Not found", HTTPStatus.NOT_FOUND)
            return
        content_type = "text/plain; charset=utf-8"
        if target.suffix == ".html":
            content_type = "text/html; charset=utf-8"
        elif target.suffix == ".css":
            content_type = "text/css; charset=utf-8"
        elif target.suffix == ".js":
            content_type = "application/javascript; charset=utf-8"
        body = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def create_server(host: str, port: int, env: str) -> ThreadingHTTPServer:
    db_path = database_path(env)
    init_db(db_path)
    MealPlanningHandler.db_path = db_path
    MealPlanningHandler.seed_path = DATA_DIR / "seed-ingredients.txt"
    MealPlanningHandler.app_env = env
    return ThreadingHTTPServer((host, port), MealPlanningHandler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local meal planning app.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument(
        "--env",
        choices=["development", "production"],
        default=os.environ.get("MEAL_PLANNING_ENV", "development"),
    )
    args = parser.parse_args()

    server = create_server(args.host, args.port, args.env)
    print(f"Meal Planning running at http://{args.host}:{args.port}")
    print(f"Environment: {args.env}")
    print(f"Database: {database_path(args.env)}")
    server.serve_forever()


if __name__ == "__main__":
    main()
