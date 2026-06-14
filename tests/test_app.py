import tempfile
import unittest
from pathlib import Path

from server.app import init_db, load_seed_names, connect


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


if __name__ == "__main__":
    unittest.main()
