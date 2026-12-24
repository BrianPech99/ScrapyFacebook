from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, get_ident
from unittest import TestCase
from unittest.mock import MagicMock, patch

from src import group_scanner as scanner
from src.database import connect_database


class ParallelTests(TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.db = Path(stack.enter_context(TemporaryDirectory())) / "test.db"
        self.groups = [dict(id=i, group_name=str(i)) for i in range(1, 9)]
        self.events = []
        self.browsers = {}

        def launch(folder, **kwargs):
            ctx = MagicMock()
            page = ctx.pages[0]
            page.is_closed.return_value = False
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

    def test_balanced(self):
        parts = scanner.distribute(self.groups + self.groups, [1, 2, 2, 3])
        self.assertEqual([[r["id"] for r in batch] for batch in parts.values()],
                         [[1,4,7], [2,5,8], [3,6]])
        self.assertEqual(list(scanner.distribute(self.groups[:1], [3,1])), [3])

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
        self.assertCountEqual(seen, [((i-1)%3+1, i) for i in range(1,9)])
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
        self.assertEqual(result, 2)
        self.assertEqual(self.events[-1][:3], (5,5,2))
        self.assertEqual(self.events[-1][3]["workers"][2]["errors"], 0)
