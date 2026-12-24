from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Event, get_ident
from unittest import TestCase
from unittest.mock import MagicMock, patch

from src import group_scanner as scanner
from src.database import connect_database


class ParallelTests(TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict("os.environ", FB_DESKTOPS="3"))
        self.db = Path(stack.enter_context(TemporaryDirectory())) / "test.db"
        self.groups = [dict(id=i, group_name=str(i)) for i in range(1, 9)]
        self.events = []
        self.browsers = {}

        def launch(folder, **kwargs):
            self.assertEqual(kwargs["env"]["DISPLAY"], f":{98 + int(folder)}")
            ctx = MagicMock()
            page = ctx.pages[0]
            page.is_closed.return_value = False
            ctx.new_page.return_value.is_closed.return_value = False
            page.owner = get_ident()
            page.profile = int(folder)
            self.browsers[page.profile] = ctx
            return ctx

        def playwright():
            runtime = MagicMock()
            runtime.__enter__.return_value.chromium.launch_persistent_context.side_effect = launch
            return runtime

        for name, value in dict(groups_due_today=lambda: self.groups, profile_dir=str,
                                DATABASE_PATH=self.db, sync_playwright=playwright,
                                connect_database=lambda: connect_database(self.db)).items():
            stack.enter_context(patch.object(scanner, name, value))
        self.exports = [stack.enter_context(patch.object(scanner, name))
                        for name in ("export_groups", "export_links_csv", "export_unique")]

    def event(self, done, total, group, term, pos, terms, errors, **stats):
        self.events.append((done, total, errors, stats))

    def test_queue_unique(self):
        seen = []
        self.groups += self.groups
        with patch.object(scanner, "scan_group", lambda page,g,*a,**k: seen.append(g["id"])):
            scanner.main(["--accounts","1","2","2","--groups","16"], on_scan=self.event)
        self.assertCountEqual(seen, range(1,9))

    @patch("src.group_scanner.sleep")
    def test_retry_after_pending(self, wait):
        seen = []
        def read(page, group, *args, **kwargs):
            seen.append(group["id"])
            if len(seen)==1:
                kwargs["images"].cache[b"test"] = {}
                raise scanner.SearchTimeout("timeout")
            if len(seen)==3:
                self.assertIn(b"test", kwargs["images"].cache)
                self.assertEqual(kwargs["feed_timeout"],60000)
                self.assertIs(page, self.browsers[1].new_page.return_value)
        with patch.object(scanner,"scan_group",read):
            self.assertEqual(scanner.main(["--groups","2"], on_scan=self.event),0)
        self.assertEqual(seen,[1,2,1])
        self.assertEqual(self.events[-1][3]["retries"],1)
        self.assertEqual(self.events[-1][3]["found"],1)

    @patch("src.group_scanner.sleep")
    def test_bounded_retry(self, wait):
        with patch.object(scanner,"scan_group",side_effect=scanner.IncompleteScan("partial")) as read:
            self.assertEqual(scanner.main(["--groups","1","--retries","2"], on_scan=self.event),1)
            self.assertEqual(read.call_count,3)
        self.assertEqual(self.events[-1][:3],(1,1,1))

    def test_free_worker_takes_next_group(self):
        taken = Event()
        seen = {}
        def read(page, group, *args, **kwargs):
            seen[group["id"]] = page.profile
            if group["id"] == 1:
                self.assertTrue(taken.wait(10))
            if group["id"] == 3:
                taken.set()
        with patch.object(scanner, "scan_group", read):
            scanner.main(["--accounts","1","2","--groups","3"])
        self.assertEqual(seen[2], seen[3])
        self.assertNotEqual(seen[1], seen[3])

    @patch("src.group_scanner.sleep")
    def test_partial_sample(self, wait):
        def visible(page, slug, images):
            key = len(images.cache)+1
            images.cache[key] = {}
            images.sources[key] = {str(key)}
            yield {"post_url":str(key), "post_text":""}

        def read(page, group, *args, **kwargs):
            page.url = "https://www.facebook.com/groups/1/"
            return scanner.read_results(page, group, "1", {}, 5, 0, 1, self.db, False,
                                        page.url, images=kwargs["images"])

        with patch.object(scanner,"scan_group",read), patch.object(scanner,"visible_posts",visible), \
                patch.object(scanner,"process_publication"), patch.object(scanner,"review_group",return_value=[]) as save:
            result = scanner.main(["--groups","1","--images","2","--sample"], on_scan=self.event)
        self.assertEqual(result,0)
        save.assert_called_once()
        self.assertEqual(self.events[-1][3]["found"],2)
        self.assertEqual(self.events[-1][3]["retries"],1)

    def test_concurrent(self):
        gate = Barrier(3, timeout=10)
        seen = []
        def read(page, group, *args, **kwargs):
            self.assertEqual(page.owner, get_ident())
            if group["id"] <= 3:
                gate.wait()
            seen.append((page.profile, group["id"]))
            with connect_database(self.db) as db:
                db.execute("INSERT INTO publications(platform,post_url) VALUES (?,?)",
                           ("Facebook", str(group["id"])))
            kwargs["images"].analyzed += 1

        with patch.object(scanner, "scan_group", read):
            result = scanner.main(["--accounts","1","2","3","--groups","8"], on_scan=self.event)
        self.assertEqual(result, 0)
        self.assertCountEqual([i for _,i in seen], range(1,9))
        self.assertEqual(len({n for n,_ in seen}),3)
        self.assertEqual(self.events[-1][:3], (8,8,0))
        self.assertEqual(self.events[-1][3]["images"], 8)
        self.assertEqual(sorted(self.events, key=lambda item:item[0]), self.events)
        for ctx in self.browsers.values():
            ctx.close.assert_called_once()
        for export in self.exports:
            export.assert_called_once()

    def test_closed_profile(self):
        def read(page, group, *args, **kwargs):
            if page.profile == 1:
                page.is_closed.return_value = True

        with patch.object(scanner, "scan_group", read):
            result = scanner.main(["--accounts","1","2","--groups","5"], on_scan=self.event)
        self.assertEqual(result, 0)
        self.assertEqual(self.events[-1][:3], (5,5,0))
        self.assertEqual(self.events[-1][3]["workers"][2]["errors"], 0)
