import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

from test_image_reader import sample
from src.database import connect_database, initialize_database
from src.image_reader import ImageReader
from src.processor import process_publication
from src import main


class HistoryTests(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.db"
        self.data = sample("blue")
        self.qr = Mock(return_value="")
        self.ocr = Mock(return_value="WhatsApp 9981234567")
        for name, engine in (("qr_text", self.qr), ("ocr_text", self.ocr)):
            patcher = patch("src.image_reader." + name, engine)
            patcher.start()
            self.addCleanup(patcher.stop)

    def reader(self, **opts):
        return ImageReader(db_path=self.path, **opts)

    def test_empty_and_limit(self):
        self.reader().read(self.data)
        reader = self.reader(limit=1)
        reader.read(self.data)
        reader.read(sample("red"))
        reader.read(sample("white"))
        self.assertEqual((reader.analyzed, reader.reused, reader.skipped), (1, 1, 1))
        self.assertEqual(self.qr.call_count, 2)
        reader = self.reader(limit=1)
        reader.read(sample("white"))
        reader.read(self.data)
        self.assertEqual(reader.known, 1)
        self.reader(limit=0).read(self.data)
        with connect_database(self.path) as db:
            self.assertEqual(db.execute("SELECT sum(times_seen) FROM processed_images").fetchone()[0], 6)

    @patch("src.group_scanner.visible_posts")
    def test_known_only_stops_at_idle_limit(self, visible):
        from src.group_scanner import read_results
        from unittest.mock import MagicMock
        self.reader().read(self.data)
        reader = self.reader()
        page = MagicMock(url="https://www.facebook.com/groups/123/")
        url = page.url + "posts/1/"

        def cards(*args):
            reader.read(self.data, url)
            return [dict(post_url=url, post_text="")]

        visible.side_effect = cards
        with patch("src.group_scanner.review_group"):
            read_results(page, {}, "123", {}, 20, 10, 2, self.path, False, page.url, images=reader)
        self.assertEqual(visible.call_count, 3)
        self.assertEqual((reader.analyzed, reader.reused), (0, 1))
        self.qr.assert_called_once()

    def test_partial_failure_and_force(self):
        self.reader().read(self.data)
        self.ocr.side_effect = ValueError()
        with self.assertLogs(level="ERROR"):
            self.reader(ocr=True).read(self.data)
        self.ocr.side_effect = None
        expected = self.reader(ocr=True).read(self.data)
        self.assertEqual(expected, {"https://wa.me/529981234567": "OCR"})
        self.assertEqual(self.reader(ocr=True).read(self.data), expected)
        self.assertEqual((self.qr.call_count, self.ocr.call_count), (1, 2))
        self.ocr.side_effect = ValueError()
        with self.assertLogs(level="ERROR"):
            self.assertEqual(self.reader(ocr=True, force=True).read(self.data), expected)
        self.ocr.side_effect = None
        self.reader(ocr=True).read(self.data)
        self.assertEqual((self.qr.call_count, self.ocr.call_count), (2, 4))

    def test_migration_and_sources(self):
        with connect_database(self.path) as db:
            db.execute("CREATE TABLE publications(id INTEGER PRIMARY KEY, platform TEXT, "
                       "post_url TEXT, post_text TEXT, source_group_name TEXT, published_at TEXT, "
                       "UNIQUE(platform,post_url))")
            db.execute("INSERT INTO publications(platform,post_url) VALUES ('Facebook','old')")
        initialize_database(self.path)
        self.qr.return_value = "https://chat.whatsapp.com/TestAbC"
        card = Mock()
        photo = Mock()
        photo.evaluate.return_value = "photo"
        photo.screenshot.return_value = self.data
        card.query_selector_all.return_value = [photo]
        for url in ("one", "two"):
            reader = self.reader(ocr=True)
            links = reader.card_links(card, url)
            self.assertEqual(reader.card_links(card, url), links)
            text = "\n".join(f"[{method}] {link}" for link, method in links.items())
            process_publication("Facebook", url, url, text, db_path=self.path)
        self.qr.assert_called_once()
        self.ocr.assert_called_once()
        with connect_database(self.path) as db:
            for table, count in (("publications", 3), ("image_posts", 2), ("image_results", 2),
                                 ("whatsapp_direct_links", 2), ("image_link_sources", 4),
                                 ("whatsapp_links", 2)):
                self.assertEqual(db.execute("SELECT count(*) FROM " + table).fetchone()[0], count, table)
            self.assertEqual(db.execute("SELECT times_seen FROM processed_images").fetchone()[0], 2)
            self.assertEqual(db.execute("SELECT count(DISTINCT direct_url) FROM whatsapp_direct_links").fetchone()[0], 1)

    @patch("src.main.group_scanner.main", return_value=0)
    @patch("builtins.input", side_effect=["", "", "", "2", "n", "s", "s"])
    def test_console(self, inputs, scan):
        main.scan("custom")
        self.assertEqual(scan.call_args.args[0][-7:], ["--images", "2", "--no-qr", "--ocr", "--force-images", "--account", "1"])
