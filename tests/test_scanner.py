import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.database import get_all_links, groups_due_today, save_groups
from src.group_extractor import parse_group
from src.group_scanner import (scan_group, export_unique, interactive_search,
                               SEARCH_TERMS, DEEP_TERMS)
from src.processor import process_publication
from src.post_extractor import permalink


class ScannerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "db.sqlite"
        self.page = MagicMock()
        self.page.url = "https://www.facebook.com/groups/123/"
        group = parse_group("Motos", self.page.url, "Público · 500 miembros")
        save_groups([group], "Motos", "Cancun", self.path)
        self.group, = groups_due_today(self.path)

    @patch("src.group_scanner.monotonic", side_effect=[0, 2.6])
    def test_feed_recovery_uses_remaining_budget(self, clock):
        from src.group_scanner import wait_for_feed, SearchTimeout
        content = MagicMock()
        content.first.wait_for.side_effect = [SearchTimeout("slow"), None]
        wait_for_feed(self.page, content, 35000)
        self.page.evaluate.assert_called_once()
        content.first.wait_for.assert_called_with(timeout=32400)

    def test_ready_feed_does_not_scroll(self):
        from src.group_scanner import wait_for_feed
        wait_for_feed(self.page, MagicMock(), 35000)
        self.page.evaluate.assert_not_called()

    def test_scroll_budget_is_bounded(self):
        from src.group_scanner import advance_feed
        for idle, limit in [(0, 1800), (1, 2400), (8, 3000)]:
            advance_feed(self.page, None, 120, idle)
            self.assertEqual(self.page.evaluate.call_args.args[1][1:], [120, limit])

    def test_url(self):
        self.assertEqual(permalink(self.page.url + "permalink/456/?ref=x", "123"),
                         self.page.url + "posts/456/")
        self.assertIsNone(permalink(self.page.url + "posts/456/", "999"))

    @patch("src.group_scanner.visible_posts")
    def test_direct_contacts(self, read):
        from src.database import direct_sources
        from src.whatsapp_verifier import records
        self.page.goto.side_effect = lambda url, **kwargs: setattr(self.page, "url", url)
        read.return_value = [
            dict(post_url=self.page.url+"posts/1/", post_text="wa.me/12025550123?text=Hola"),
            dict(post_url=self.page.url+"posts/2/", post_text="https://api.whatsapp.com/send?phone=12025550123 https://chat.whatsapp.com/AbC"),
        ]
        scan_group(self.page, self.group, scrolls=0, db_path=self.path,
                   all_invites=True, terms=["WhatsApp", "wa.me"])
        contacts = direct_sources(self.path)
        self.assertEqual(list(contacts), ["https://wa.me/12025550123"])
        self.assertEqual(len(next(iter(contacts.values()))), 2)
        self.assertEqual(list(records(self.path)), ["https://chat.whatsapp.com/AbC"])

    def test_interactive_modes(self):
        from src.database import connect_database
        for mode, text, expected in [
            ("", " Prueba, prueba , Mi   frase, ", ("Prueba", "Mi frase")),
            ("2", "whatsapp", SEARCH_TERMS),
            ("3", "Otra", SEARCH_TERMS + DEEP_TERMS + ("Otra",)),
        ]:
            with patch("src.group_scanner.initialize_database"), patch(
                "src.group_scanner.connect_database", return_value=connect_database(self.path)
            ), patch("builtins.input", side_effect=[str(self.group["id"]), mode, text]):
                group, terms = interactive_search()
                self.assertEqual(group["id"], self.group["id"])
                self.assertEqual(terms, expected)
        self.assertEqual(len(SEARCH_TERMS), 8)
        self.assertEqual(len(DEEP_TERMS), 5)

    def test_global_duplicates_preserve_sources(self):
        import csv
        other = parse_group("Otro", "https://www.facebook.com/groups/456/", "Público · 500 miembros")
        save_groups([other], "Motos", "Cancun", self.path)
        links = ["https://chat.whatsapp.com/AbC?ref=1", "http://CHAT.WHATSAPP.COM/AbC"]
        for group, link in zip(groups_due_today(self.path), links):
            process_publication("Facebook", group["group_name"], group["group_url"] + "posts/1/",
                                link, db_path=self.path, group_id=group["id"])
        self.assertEqual(len(export_unique(self.path)), 1)
        with (self.path.parent / "exports" / "invitaciones_unicas.csv").open(encoding="utf-8-sig") as f:
            row, = csv.DictReader(f)
        self.assertEqual(row["invite_url"], "https://chat.whatsapp.com/AbC")
        self.assertEqual(row["group_count"], "2")
        self.assertEqual(row["post_count"], "2")
        self.assertEqual(len(get_all_links(self.path)), 2)

    @patch("src.group_scanner.visible_posts")
    def test_scroll(self, read):
        a = dict(post_url=self.page.url + "posts/1/", post_text="https://chat.whatsapp.com/TestA")
        b = dict(post_url=self.page.url + "posts/2/", post_text="https://chat.whatsapp.com/TestB")
        read.side_effect = [[a], [a, b], [b], [b], [b]]
        result = scan_group(self.page, self.group, db_path=self.path)
        self.assertEqual(result, [a["post_text"], b["post_text"]])
        self.assertEqual(len(get_all_links(self.path)), 2)
        self.assertEqual(self.page.evaluate.call_count, 4)
        self.assertFalse(groups_due_today(self.path))

    @patch("src.group_scanner.visible_posts", return_value=[])
    def test_empty(self, read):
        with self.assertRaises(ValueError):
            scan_group(self.page, self.group, db_path=self.path)
        self.assertTrue(groups_due_today(self.path))

    @patch("src.group_scanner.visible_posts")
    def test_new_image_resets_idle_counter(self, read):
        from src.image_reader import ImageReader
        images = ImageReader()
        def next_card(page, slug, reader):
            if read.call_count <= 3:
                reader.cache[read.call_count] = {}
            return [dict(post_url=self.page.url + "posts/3/", post_text="")]
        read.side_effect = next_card
        scan_group(self.page, self.group, scrolls=6, idle_limit=1,
                   db_path=self.path, images=images)
        self.assertEqual(read.call_count, 4)
        self.assertFalse(groups_due_today(self.path))

    @patch("src.group_scanner.visible_posts")
    def test_four_searches_keep_all_sources(self, read):
        import csv
        self.page.goto.side_effect = lambda url, **kwargs: setattr(self.page, "url", url)
        a = "https://chat.whatsapp.com/TestA"
        b = "https://chat.whatsapp.com/TestB"
        first = dict(post_url=self.page.url + "posts/1/", post_text=a)
        second = dict(post_url=self.page.url + "posts/2/", post_text=a + " " + b)
        for _ in range(2):
            read.side_effect = [[first], [first], [], [], [], [], [], [second]]
            links = scan_group(self.page, self.group, scrolls=0, max_posts=1,
                               db_path=self.path, all_invites=True)
            self.assertEqual(links, [a, b])
            self.assertEqual(len(get_all_links(self.path)), 3)
            self.assertFalse(list(self.path.parent.rglob("invitaciones_*.csv")))
        export_unique(self.path, group_id=self.group["id"])
        with (self.path.parent / "exports" / "invitaciones_grupo_1.csv").open(encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["post_urls"].split(), [first["post_url"], second["post_url"]])
        self.assertTrue(groups_due_today(self.path))

    @patch("src.group_scanner.visible_posts")
    def test_retry_with_second_keyword(self, read):
        self.page.goto.side_effect = lambda url, **kwargs: setattr(self.page, "url", url)
        read.side_effect = [[], [dict(post_url=self.page.url + "posts/3/",
                                    post_text="https://chat.whatsapp.com/TestC")]]
        result = scan_group(self.page, self.group, scrolls=0, db_path=self.path, first_invite=True)
        self.assertEqual(result, ["https://chat.whatsapp.com/TestC"])
        self.assertTrue(self.page.url.endswith("/search/?q=%C3%BAnete+a+nuestro+grupo"))

    @patch("src.group_scanner.visible_posts")
    def test_first_invite_stops_without_marking_complete(self, read):
        self.page.goto.side_effect = lambda url, **kwargs: setattr(self.page, "url", url)
        a = dict(post_url=self.page.url + "posts/1/", post_text="Venta")
        b = dict(post_url=self.page.url + "posts/2/", post_text="https://chat.whatsapp.com/TestB")
        read.side_effect = [[a], [a, b]]
        result = scan_group(self.page, self.group, db_path=self.path, first_invite=True)
        self.assertEqual(result, [b["post_text"]])
        self.assertEqual(self.page.evaluate.call_count, 1)
        self.assertEqual(get_all_links(self.path)[0]["post_url"], b["post_url"])
        self.assertTrue(groups_due_today(self.path))
