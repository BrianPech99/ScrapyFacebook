import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

from test_image_reader import sample
from src.database import connect_database, initialize_database
from src.image_reader import ImageQueue, ImageReader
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

    def test_original_bytes_across_urls_and_readers(self):
        from hashlib import sha256
        for url in ("a", "b"):
            page, photo, card = Mock(), Mock(), Mock()
            card.query_selector_all.return_value = [photo]
            photo.evaluate.return_value = url + "#fragment"
            response = Mock(status=200, url=url, headers={})
            response.request.resource_type = "image"
            response.body.return_value = self.data
            reader = self.reader(ocr=True)
            with reader.listen(page):
                page.on.call_args.args[1](response)
                reader.card_links(card, url)
            self.assertIn(sha256(self.data).digest(), reader.cache)
            self.assertEqual(reader.stats()["originals"], 1)
            photo.screenshot.assert_not_called()
            self.assertFalse(reader.responses)
            page.remove_listener.assert_called_once_with(*page.on.call_args.args)
        self.assertEqual(reader.reused, 1)
        self.ocr.assert_called_once()
        self.qr.assert_called_once()

    def test_invalid_body_uses_screenshot(self):
        page, photo, card = Mock(), Mock(), Mock()
        card.query_selector_all.return_value = [photo]
        photo.evaluate.return_value = "a"
        photo.screenshot.return_value = self.data
        response = Mock(status=200, url="a", headers={})
        response.request.resource_type = "image"
        response.body.return_value = b"invalid"
        reader = self.reader()
        with reader.listen(page):
            page.on.call_args.args[1](response)
            reader.card_links(card, "post")
        self.assertEqual(reader.stats()["screenshots"], 1)
        self.assertEqual(reader.stats()["originals"], 0)

    def test_queue_sources_and_sample(self):
        from threading import Event, get_ident
        ready, resume = Event(), Event()
        owner = get_ident()
        worker = []
        def slow(image):
            worker.append(get_ident())
            ready.set()
            resume.wait(5)
            return "WhatsApp 9981234567"
        self.ocr.side_effect = slow
        q = ImageQueue(1)
        self.addCleanup(q.close)
        self.addCleanup(resume.set)
        reader = self.reader(ocr=True, limit=2)
        reader.sample = True
        reader.queue = q
        photo, card = Mock(), Mock()
        photo.evaluate.return_value = "a"
        photo.screenshot.return_value = self.data
        card.query_selector_all.return_value = [photo]
        posts = {u: {"post_text":"anuncio"} for u in ("one", "two")}
        for url in posts:
            self.assertEqual(reader.card_links(card, url), {})
        self.assertTrue(ready.wait(3))
        self.assertFalse(q.slots.acquire(blocking=False))
        self.assertEqual(reader.image_count, 1)
        self.assertNotEqual(owner, worker[0])
        resume.set()
        reader.flush(posts)
        self.assertEqual(len(worker), 1)
        for post in posts.values():
            self.assertIn("[OCR] https://wa.me/529981234567", post["post_text"])
        with connect_database(self.path) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM image_posts").fetchone()[0],2)
        photo.evaluate.return_value = "b"
        photo.screenshot.return_value = sample("red")
        reader.card_links(card, "three")
        self.assertTrue(reader.sample_complete)
        reader.flush()
        self.assertEqual(worker, [worker[0]] * 2)

    def test_queue_shared_history_and_failure(self):
        q = ImageQueue(2)
        self.addCleanup(q.close)
        a,b = self.reader(ocr=True),self.reader(ocr=True)
        self.qr.return_value = "https://wa.me/12025550101"
        self.ocr.side_effect = [ValueError("fallo"), "WhatsApp 9981234567"]
        with self.assertLogs(level="ERROR"):
            first = q.submit(a,self.data,"one")
            second = q.submit(b,self.data,"two")
            self.assertEqual(len(first.result()),1)
            self.assertEqual(len(second.result()),2)
        self.qr.assert_called_once()
        self.assertEqual(b.reused,1)
        self.assertEqual(a.errors,1)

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
