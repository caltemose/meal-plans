import tempfile
import unittest
from pathlib import Path

from server.app import (
    build_planning_brief,
    build_planning_snapshot,
    init_db,
    load_seed_names,
    connect,
)


class AppTests(unittest.TestCase):
    def test_init_db_creates_ingredients_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.sqlite"
            init_db(db_path)
            with connect(db_path) as conn:
                row = conn.execute(
                    """
                    SELECT name FROM sqlite_master
                    WHERE type = 'table' AND name = 'ingredients'
                    """
                ).fetchone()
            self.assertIsNotNone(row)

    def test_seed_loader_ignores_comments_blanks_and_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            seed_path = Path(tmp) / "seed.txt"
            seed_path.write_text(
                "\n# comment\njasmine rice\nJasmine Rice\n green lentils \n",
                encoding="utf-8",
            )
            self.assertEqual(load_seed_names(seed_path), ["jasmine rice", "green lentils"])

    def test_planning_snapshot_groups_status_and_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.sqlite"
            init_db(db_path)
            with connect(db_path) as conn:
                conn.executemany(
                    """
                    INSERT INTO ingredients (name, have, notes, created_at, updated_at)
                    VALUES (?, ?, ?, '2026-06-14T00:00:00+00:00', '2026-06-14T00:00:00+00:00')
                    """,
                    [
                        ("green lentils", 1, "Use soon"),
                        ("chickpeas", 0, ""),
                    ],
                )
                rows = conn.execute("SELECT * FROM ingredients ORDER BY name ASC").fetchall()

            snapshot = build_planning_snapshot(rows)

            self.assertEqual(snapshot["available"], ["green lentils"])
            self.assertEqual(snapshot["unavailable"], ["chickpeas"])
            self.assertIn("- green lentils", snapshot["markdown"])
            self.assertIn("- chickpeas", snapshot["markdown"])
            self.assertIn("- green lentils: Use soon", snapshot["markdown"])
            self.assertTrue(snapshot["filename"].endswith("-ingredient-snapshot.md"))

    def test_planning_brief_includes_preferences_questions_and_available_ingredients(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.sqlite"
            init_db(db_path)
            with connect(db_path) as conn:
                conn.executemany(
                    """
                    INSERT INTO ingredients (name, have, notes, created_at, updated_at)
                    VALUES (?, ?, ?, '2026-06-14T00:00:00+00:00', '2026-06-14T00:00:00+00:00')
                    """,
                    [
                        ("farro", 1, ""),
                        ("chickpeas", 0, ""),
                    ],
                )
                rows = conn.execute("SELECT * FROM ingredients ORDER BY name ASC").fetchall()

            brief = build_planning_brief(rows)

            self.assertIn("Create a weekly dinner meal plan", brief["markdown"])
            self.assertIn("## Standing Preferences", brief["markdown"])
            self.assertIn("- No garlic", brief["markdown"])
            self.assertIn("## Questions Before Planning", brief["markdown"])
            self.assertIn("## Available Ingredients", brief["markdown"])
            self.assertIn("- farro", brief["markdown"])
            self.assertNotIn("- chickpeas", brief["markdown"])
            self.assertEqual(brief["unavailable"], [])
            self.assertTrue(brief["filename"].endswith("-planning-brief.md"))


if __name__ == "__main__":
    unittest.main()
