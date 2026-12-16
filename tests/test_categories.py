import tempfile
import unittest
from pathlib import Path

from src.categories import classify_name, reclassify
from src.database import connect_database
from src.whatsapp_verifier import ACTIVE, UNKNOWN, save_check


class CategoryTests(unittest.TestCase):
    def test_names(self):
        self.assertEqual(classify_name("𝐃𝐈𝐏𝐋𝐎𝐌𝐀𝐃𝐎 🐾")[0], "Educación")
        self.assertEqual(classify_name("Vacantes de ventas")[0], "Empleos")
        self.assertEqual(classify_name("Hacked")[0], "Otros")
        self.assertEqual(classify_name(None), (None, None))

    def test_preserve_and_refresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.db"
            reclassify(path)
            url = "https://chat.whatsapp.com/Test"
            save_check(url, (ACTIVE, "Adopción", "OK"), path)
            save_check(url, (UNKNOWN, None, "Sin nombre"), path)
            with connect_database(path) as db:
                row = db.execute("SELECT category, check_count FROM whatsapp_invitations").fetchone()
                self.assertEqual(tuple(row), ("Mascotas y bienestar animal", 2))
            save_check(url, (ACTIVE, "Empleos", "OK"), path)
            reclassify(path)
            with connect_database(path) as db:
                row = db.execute("SELECT category, check_count FROM whatsapp_invitations").fetchone()
                self.assertEqual(tuple(row), ("Empleos", 3))
