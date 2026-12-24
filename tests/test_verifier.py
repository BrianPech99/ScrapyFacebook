import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.database import save_groups
from src.group_extractor import parse_group
from src.processor import process_publication
from src.whatsapp_verifier import ACTIVE, INVALID, UNKNOWN, RESTRICTED, classify, verify, records


class VerifierTests(unittest.TestCase):
    def test_preview(self):
        body = "Motos\nInvitación a un chat en grupo\nAbrir aplicación"
        self.assertEqual(classify(200, "Motos", body)[:2], (ACTIVE, "Motos"))
        self.assertEqual(classify(200, "Otro", body)[0], UNKNOWN)
        self.assertEqual(classify(200, None, "WhatsApp")[0], UNKNOWN)
        self.assertEqual(classify(200, None, "Este enlace de invitación no es válido.")[0], INVALID)
        self.assertEqual(classify(429, "Motos", body)[0], RESTRICTED)

    @patch("src.whatsapp_verifier.sync_playwright")
    @patch("src.whatsapp_verifier.preview")
    def test_new_and_previous(self, preview, playwright):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "test.db"
            group = parse_group("Motos", "https://www.facebook.com/groups/123/", "Público · 500 miembros")
            save_groups([group], "Motos", "Cancun", db)
            link = "https://chat.whatsapp.com/Prueba"
            for post in ("a", "b"):
                process_publication("Facebook", "Motos", post, link, db_path=db, group_id=1)
            preview.return_value = (ACTIVE, "Grupo", "Vista previa")
            verify("new", db)
            verify("new", db)
            launch = playwright.return_value.__enter__.return_value.chromium.launch
            launch.assert_called_once_with(channel="chromium", headless=True)
            self.assertEqual(preview.call_count, 1)
            preview.return_value = (UNKNOWN, None, "Sin datos")
            verify("previous", db)
            row = records(db)[link]
            self.assertEqual(row["check_count"], 2)
            self.assertEqual(row["group_name"], "Grupo")
            with (db.parent / "exports/invitaciones_unicas.csv").open(encoding="utf-8-sig") as f:
                record, = csv.DictReader(f)
            self.assertEqual(record["verification_status"], UNKNOWN)
            self.assertEqual(record["post_count"], "2")
