import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import web
from src.database import connect_database, initialize_database
from src.whatsapp_verifier import save_check, ACTIVE
from src.categories import reclassify


class WebTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "test.db"
        for name, replacement in (
            ("connect_database", lambda: connect_database(self.db)),
            ("initialize_database", lambda: initialize_database(self.db)),
            ("groups_due_today", lambda: []),
        ):
            p = patch.object(web, name, replacement)
            p.start()
            self.addCleanup(p.stop)
        web.setup()
        self.client = web.app.test_client()

    @patch("src.web.whatsapp_verifier.records", return_value={})
    def test_pages_empty(self, records):
        for key in web.nav:
            self.assertEqual(self.client.get("/" + key).status_code, 200, key)
        self.assertEqual(self.client.post("/ejecutar/verificar").status_code, 403)
        self.assertEqual(self.client.get("/", headers={"Host":"outside.example"}).status_code, 400)

    def test_preferences(self):
        response = self.client.post("/guardar", data={"_token": web.token, "posts": 22})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(web.settings()["posts"], 22)

    @patch("src.web.scanner.invite_sources", return_value={})
    @patch("src.web.scanner.main", return_value=0)
    def test_image_preferences(self, scan, sources):
        self.assertEqual(web.settings()["qr"], 1)
        self.assertEqual(web.settings()["ocr"], 0)
        self.assertEqual(web.settings()["images"], 20)
        data = {"_token":web.token, "images":"4", "ocr":"1", "image_options":"1"}
        self.client.post("/guardar", data=data)
        web.run_task("escanear", dict(mode="standard",group="1"), print)
        args = scan.call_args.args[0]
        self.assertIn("--no-qr", args)
        self.assertIn("--ocr", args)
        self.assertEqual(args[args.index("--images")+1],"4")
        web.run_task("escanear", dict(mode="standard",group="1",image_options="1",qr="1"),print)
        self.assertNotIn("--ocr", scan.call_args.args[0])
        self.assertEqual(web.settings()["ocr"],1)

    @patch("src.web.whatsapp_verifier.records", return_value={})
    def test_history_only_deletes_errors(self, records):
        with connect_database(self.db) as db:
            db.executemany("INSERT INTO web_jobs(state) VALUES (?)",
                           [(s,) for s in ("Error", "Finalizada", "Error", "Interrumpida", "En curso")])
            db.execute("INSERT INTO publications(platform,post_url) VALUES ('Facebook','test')")
            db.execute("INSERT INTO whatsapp_links(publication_id,invite_url) VALUES (1,'test')")
        html = self.client.get("/historial").get_data(as_text=True)
        self.assertIn("Limpiar errores", html)
        self.assertIn("/historial/errores/1", html)
        self.assertNotIn("/historial/errores/2", html)
        base = "/historial/errores/"
        self.assertEqual(self.client.post(base+"1").status_code, 403)
        data = {"_token":web.token}
        for i in (1, 2, 4, 5):
            self.assertEqual(self.client.post(base+str(i), data=data).status_code, 302)
        with connect_database(self.db) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM web_jobs").fetchone()[0], 4)
            db.execute("INSERT INTO web_jobs(state) VALUES ('Error')")
        self.client.post(base+"todos", data=dict(data, last_error=3))
        with connect_database(self.db) as db:
            self.assertEqual([r[0] for r in db.execute("SELECT id FROM web_jobs ORDER BY id")], [2,4,5,6])
            self.assertEqual(db.execute("SELECT invite_url FROM whatsapp_links").fetchone()[0], "test")
            self.assertEqual(db.execute("SELECT post_url FROM publications").fetchone()[0], "test")

    @patch("src.web.sync_playwright")
    def test_session_tab_closed(self, playwright):
        ctx = playwright.return_value.__enter__.return_value.chromium.launch_persistent_context.return_value
        page = ctx.pages[0]
        page.is_closed.return_value = False
        ctx.close.side_effect = web.PlaywrightError(
            "BrowserContext.close: Target page, context or browser has been closed")
        with connect_database(self.db) as db:
            job = db.execute("INSERT INTO web_jobs(state) VALUES ('En curso')").lastrowid
        web.lock.acquire()
        web.worker(job, "sesion", {})
        page.wait_for_event.assert_called_once_with("close", timeout=0)
        self.assertEqual(self.client.get("/estado").json["state"], "Finalizada")
        page.goto.side_effect = web.PlaywrightError("Error de navegación")
        with self.assertRaisesRegex(web.PlaywrightError, "Error de navegación"):
            web.run_task("sesion", {}, print)
        page.goto.side_effect = None
        ctx.close.side_effect = web.PlaywrightError("Error al guardar perfil")
        with self.assertRaisesRegex(web.PlaywrightError, "guardar perfil"):
            web.run_task("sesion", {}, print)

    @patch("src.web.scanner.export_unique")
    def test_override(self, export):
        url = "https://chat.whatsapp.com/Test"
        save_check(url, (ACTIVE, "Mascotas", "OK"), self.db)
        data = {"_token": web.token, "url":url, "category":"Otros"}
        self.assertEqual(self.client.post("/categoria", data=data).status_code, 302)
        reclassify(self.db)
        save_check(url, (ACTIVE, "Empleos", "OK"), self.db)
        with connect_database(self.db) as db:
            self.assertEqual(db.execute("SELECT category FROM whatsapp_invitations").fetchone()[0], "Otros")
        data["category"] = ""
        self.client.post("/categoria", data=data)
        with connect_database(self.db) as db:
            self.assertEqual(db.execute("SELECT category FROM whatsapp_invitations").fetchone()[0], "Empleos")

    @patch("src.web.scanner.invite_sources", return_value={})
    @patch("src.web.scanner.main", return_value=0)
    def test_custom_scan(self, scan, sources):
        web.run_task("escanear", {"group":"3", "mode":"custom","terms":"Uno, uno, dos"}, print)
        self.assertEqual(scan.call_args.kwargs["custom_terms"], ("Uno", "dos"))
        self.assertEqual(scan.call_args.kwargs["selected_id"], 3)

    @patch("src.web.groups_due_today", return_value=list(range(8)))
    @patch("src.web.scanner.invite_sources", return_value={})
    @patch("src.web.scanner.main", return_value=0)
    def test_scan_scope(self, scan, sources, due):
        for scope, size in (("all", "8"), ("limit", "2"), ("manual", "3")):
            form = dict(mode="standard", scope=scope, groups="2", group_ids=["3","1","3","5"])
            web.run_task("escanear", form, print)
            args = scan.call_args.args[0]
            self.assertEqual(args[args.index("--groups")+1], size)
            if scope == "manual":
                self.assertEqual(scan.call_args.kwargs["selected_ids"], [3,1,5])
        with self.assertRaises(ValueError):
            web.run_task("escanear", {"mode":"standard", "scope":"manual"}, print)

    @patch("src.web.scanner.invite_sources", return_value={})
    @patch("src.web.scanner.main")
    def test_live_progress(self, scan, sources):
        def simulate(args, **kwargs):
            kwargs["on_scan"](1,2,"Grupo dos","WhatsApp",2,7,0)
            snapshot = self.client.get("/estado").json["scan"]
            self.assertEqual(snapshot["done"],1)
            self.assertEqual(snapshot["term"],"WhatsApp")
            sources.return_value={"new":set()}
            kwargs["on_scan"](2,2,"","",0,0,0)
            return 0
        scan.side_effect=simulate
        with connect_database(self.db) as db:
            job=db.execute("INSERT INTO web_jobs(state) VALUES ('En curso')").lastrowid
        web.lock.acquire()
        web.worker(job,"escanear",dict(mode="standard", scope="manual",group_ids=["1","2"]))
        status=self.client.get("/estado").json
        self.assertEqual(status["state"],"Finalizada")
        self.assertEqual(status["scan"]["new"],1)
        self.assertEqual(status["scan"]["done"],2)
