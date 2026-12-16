import sqlite3
import tempfile
import unittest
from pathlib import Path

from src.database import connect_database, get_all_links, save_groups
from src.group_extractor import parse_group, export_groups
from src.processor import process_publication


class GroupTests(unittest.TestCase):
    url = "https://www.facebook.com/groups/Motos/?ref=search"

    def test_privacy_and_counts(self):
        for text in ["Privado · 10 miembros", "Sin información"]:
            self.assertIsNone(parse_group("Motos", self.url, text))
        group = parse_group("Motos", self.url, "Público · 2,9 mil miembros · 10+ publicaciones al día")
        self.assertEqual(group["members_count"], 2900)
        self.assertEqual(group["daily_posts"], 10)
        self.assertEqual(group["group_url"], "https://www.facebook.com/groups/motos/")

    def test_migration_and_repeat(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.db"
            with connect_database(path) as db:
                db.execute("""CREATE TABLE publications(id INTEGER PRIMARY KEY,
                    platform TEXT, source_group_name TEXT, post_url TEXT, post_text TEXT,
                    published_at TEXT, detected_at TEXT, UNIQUE(platform,post_url))""")
                db.execute("INSERT INTO publications(platform,post_url) VALUES ('Facebook','post')")
            group = parse_group("Motos", self.url, "Público · 500 miembros")
            self.assertEqual(save_groups([group], "motos", "Cancun", path), 1)
            with connect_database(path) as db:
                self.assertEqual(db.execute("SELECT status FROM facebook_groups").fetchone()[0], "pending")
                db.execute("UPDATE facebook_groups SET status='completed'")
            process_publication("Facebook", "Motos", "post", "https://chat.whatsapp.com/Test",
                                db_path=path, group_id=1)
            group.update(members_count=600, members_text="600 miembros")
            self.assertEqual(save_groups([group], "motos", "Cancun", path), 0)
            self.assertEqual(get_all_links(path)[0]["group_url"], group["group_url"])
            with connect_database(path) as db:
                row = db.execute("SELECT status,members_count FROM facebook_groups").fetchone()
                self.assertEqual(tuple(row), ("completed", 600))
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("UPDATE publications SET group_id=999")
            csv = export_groups(path, Path(tmp) / "groups.csv")
            self.assertIn(group["group_url"], csv.read_text(encoding="utf-8-sig"))
