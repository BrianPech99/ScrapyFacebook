"""Panel de ScrapyFacebook. Ejecutar con python -m src.web."""
import json
import os
import secrets
import sqlite3
import threading
from collections import Counter
from urllib.parse import urlsplit

from flask import Flask, abort, flash, redirect, render_template, request, send_file, session
from playwright.sync_api import Error as PlaywrightError, sync_playwright

from src import group_scanner as scanner
from src import manager, whatsapp_verifier
from src.categories import reclassify, classify_name, RULES
from src.database import (connect_database, initialize_database, groups_due_today,
                          DATA_DIR, INPUT_PATH)
from src.facebook_browser import desktop_options, profile_dir, account_number, accounts, FACEBOOK_URL
from src.facebook_search import search_public_groups
from src.group_extractor import export_groups
from src.importer import import_publications_csv

app = Flask(__name__)
app.config.update(SECRET_KEY=secrets.token_hex(), MAX_CONTENT_LENGTH=16*1024*1024,
                  TRUSTED_HOSTS=["localhost", "127.0.0.1"], SESSION_COOKIE_SAMESITE="Strict")
token = secrets.token_hex()
lock = threading.Lock()
nav = {
    "inicio": ("Resumen", "layout-dashboard"),
    "buscar": ("Buscar grupos", "search"),
    "grupos": ("Grupos de Facebook", "users"),
    "escanear": ("Escáner", "scan-line"),
    "invitaciones": ("Invitaciones", "link-2"),
    "contactos": ("Contactos directos", "contact"),
    "verificar": ("Verificación", "shield-check"),
    "categorias": ("Categorías", "tags"),
    "historial": ("Historial", "history"),
    "archivos": ("Archivos CSV", "folder-down"),
    "ajustes": ("Configuración", "settings"),
}
actions = {"buscar":"Buscar grupos", "escanear":"Escanear publicaciones",
           "verificar":"Verificar invitaciones", "sesion":"Sesión de Facebook",
           "clasificar":"Clasificar invitaciones"}
defaults = {"groups":3, "posts":30, "scrolls":5, "idle":3, "limit":10,
            "images":scanner.DEFAULT_LIMIT, "qr":1, "ocr":0}
categories = sorted({label for label, _ in RULES} | {"Otros"})


def setup():
    initialize_database()
    with connect_database() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS web_jobs (
            id INTEGER PRIMARY KEY, label TEXT, state TEXT, detail TEXT,
            started TEXT DEFAULT CURRENT_TIMESTAMP, finished TEXT)""")
        if "scan" not in {r["name"] for r in db.execute("PRAGMA table_info(web_jobs)")}:
            db.execute("ALTER TABLE web_jobs ADD COLUMN scan TEXT")
        db.execute("CREATE TABLE IF NOT EXISTS web_settings (key TEXT PRIMARY KEY, value INTEGER)")
        db.execute("UPDATE web_jobs SET state='Interrumpida',finished=CURRENT_TIMESTAMP WHERE state='En curso'")


def settings():
    with connect_database() as db:
        return {**defaults, **dict(db.execute("SELECT key,value FROM web_settings"))}


@app.before_request
def protect():
    if request.method == "POST" and request.form.get("_token") != token:
        abort(403)


@app.after_request
def headers(response):
    response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store"
    return response


def safe_url(value):
    try:
        url = urlsplit(value or "")
        if url.scheme == "https" and url.netloc in ("facebook.com","www.facebook.com","m.facebook.com","chat.whatsapp.com"):
            return value
    except ValueError:
        pass
    return "#"


def numbers(form):
    result = settings()
    for key in defaults:
        if key in form:
            value = int(form[key])
            if value < (0 if key in ("scrolls","images","qr","ocr") else 1):
                raise ValueError("Revisa los límites.")
            result[key] = value
    if "image_options" in form:
        for key in ("qr", "ocr"):
            result[key] = int(form.get(key) == "1")
    return result


def run_task(action, form, progress):
    opts = numbers(form)
    account = account_number(form.get("account", 1))
    if action == "buscar":
        return search_public_groups(form["keyword"].strip(), form["location"].strip(),
                                    opts["limit"], interactive=False, account=account)
    if action == "sesion":
        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(str(profile_dir(account)), **desktop_options(account), headless=False,
                    no_viewport=True, args=["--start-maximized"])
            try:
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                page.goto(FACEBOOK_URL, wait_until="domcontentloaded")
                progress("Revisa la sesión en Chromium y cierra esa pestaña al terminar.")
                if not page.is_closed():
                    page.wait_for_event("close", timeout=0)
            finally:
                # Al cerrar la última pestaña Chromium también cierra el contexto.
                try:
                    ctx.close()
                except PlaywrightError as error:
                    if "Target page, context or browser has been closed" not in str(error):
                        raise
        return "Ventana de sesión cerrada."
    if action == "verificar":
        if form["mode"] not in ("all", "previous", "new"):
            raise ValueError("Selección inválida.")
        return whatsapp_verifier.verify(form["mode"], progress=progress)
    if action == "clasificar":
        reclassify()
        scanner.export_unique()
        return "Categorías actualizadas."
    mode = form["mode"]
    if mode not in ("standard","deep","first","custom","feed"):
        raise ValueError("Modo desconocido.")
    scope = form.get("scope", "single" if form.get("group") else "limit")
    if scope not in ("single", "manual", "all", "limit"):
        raise ValueError("Selección desconocida.")
    selected = None
    ids = None
    if mode == "first" and scope != "single":
        raise ValueError("Primera invitación requiere un grupo específico.")
    if scope == "single":
        if not form.get("group"):
            raise ValueError("Selecciona un grupo.")
        selected = int(form["group"])
    elif scope == "manual":
        ids = list(dict.fromkeys(int(i) for i in form.get("group_ids", [])))
        if not ids:
            raise ValueError("Marca al menos un grupo.")
        opts["groups"] = len(ids)
    else:
        pending = groups_due_today()
        if not pending:
            return "No quedan grupos pendientes hoy."
        if scope == "all":
            opts["groups"] = len(pending)
    terms = () if mode == "custom" else scanner.SEARCH_TERMS
    if mode == "deep":
        terms += scanner.DEEP_TERMS
    terms = scanner.unique_terms((*terms, *form.get("terms","").split(",")))
    if not terms:
        raise ValueError("Escribe al menos una frase.")
    args = [item for key in ("posts","scrolls","idle","groups","images") for item in ("--"+key,str(opts[key]))]
    profiles = list(dict.fromkeys(account_number(n) for n in form.get("accounts", [account])))
    if len(profiles) > 1:
        args.extend(["--accounts", *map(str, profiles)])
    else:
        args.extend(["--account", str(profiles[0])])
    retries = int(form.get("retries", 2))
    if not 0 <= retries <= 3:
        raise ValueError("Elige entre 0 y 3 reintentos.")
    args.extend(["--retries", str(retries)])
    if mode == "feed" and form.get("sample") == "1":
        if not opts["images"] or not (opts["ocr"] or opts["qr"]):
            raise ValueError("Activa la lectura de imágenes para completar la muestra.")
        args.append("--sample")
    if form.get("force_images") == "1":
        args.append("--force-images")
    if opts["ocr"]:
        args.append("--ocr")
    if not opts["qr"]:
        args.append("--no-qr")
    if mode != "feed":
        args.append("--first-invite" if mode == "first" else "--all-invites")
    before = scanner.invite_sources()
    direct_before = manager.direct_sources().keys()
    def update(done, total, group, term, position, term_count, errors, images=0, image_errors=0, **metrics):
        new = len(scanner.invite_sources().keys() - before.keys())
        progress(f"{done}/{total} grupos procesados · {new} invitaciones nuevas", {
            "done":done, "total":total, "group":group, "term":term,
            "position":position, "terms":term_count, "errors":errors, "new":new,
            "direct":len(manager.direct_sources().keys() - direct_before),
            "images":images, "image_errors":image_errors, **metrics
        })

    failures = scanner.main(args, selected_id=selected, selected_ids=ids, custom_terms=terms,
                            progress=progress, on_scan=update)
    if failures:
        raise ValueError(f"{failures} revisiones incompletas. Comprueba la sesión o los resultados disponibles.")
    return (f"{len(scanner.invite_sources().keys()-before.keys())} invitaciones nuevas · "
            f"{len(manager.direct_sources().keys()-direct_before)} contactos nuevos.")


def worker(job, action, form):
    def progress(message, scan=None):
        with connect_database() as db:
            db.execute("UPDATE web_jobs SET detail=?,scan=? WHERE id=?",
                       (message, json.dumps(scan) if scan else None, job))
    try:
        try:
            message = run_task(action, form, progress)
            state = "Finalizada"
        except Exception as exc:
            app.logger.exception("Error en tarea %s", job)
            state = "Error"
            message = str(exc).splitlines()[0][:240] if str(exc) else type(exc).__name__
        with connect_database() as db:
            db.execute("UPDATE web_jobs SET state=?,detail=?,finished=CURRENT_TIMESTAMP WHERE id=?",
                       (state,message,job))
    finally:
        lock.release()


@app.post("/ejecutar/<action>")
def execute(action):
    if action not in actions:
        abort(404)
    facebook = action in ("buscar", "escanear", "sesion")
    if facebook:
        try:
            values = request.form.getlist("account") or ["1"]
            profiles = list(dict.fromkeys(map(account_number, values)))
            account = profiles[0]
        except ValueError:
            abort(400)
    if not lock.acquire(False):
        flash("Hay una tarea en curso. Espera a que termine.")
        return redirect("/historial")
    try:
        form = request.form.to_dict()
        if action == "escanear":
            form["group_ids"] = request.form.getlist("group_ids")
            form["accounts"] = profiles
        label = actions[action]
        if facebook:
            form["account"] = session["account"] = account
            label += (" · Cuentas " + ", ".join(map(str, profiles))
                      if action == "escanear" and len(profiles)>1 else f" · Cuenta {account}")
        if action == "buscar":
            if not all(form.get(k,"").strip() for k in ("keyword","location")):
                raise ValueError("Escribe el tema y la ubicación.")
            label += f" · {form['keyword']} · {form['location']}"
        with connect_database() as db:
            job = db.execute("INSERT INTO web_jobs(label,state,detail) VALUES (?,'En curso','Iniciando…')",
                             (label,)).lastrowid
        threading.Thread(target=worker, args=(job, action, form), daemon=True).start()
    except Exception:
        lock.release()
        raise
    return redirect("/historial")


@app.post("/guardar")
def save():
    values = numbers(request.form)
    with connect_database() as db:
        db.executemany("INSERT OR REPLACE INTO web_settings VALUES (?,?)", values.items())
    flash("Preferencias guardadas para el panel.")
    return redirect("/ajustes")


@app.post("/categoria")
def category():
    link = request.form["url"]
    choice = request.form["category"]
    if choice and choice not in categories:
        abort(400)
    if not lock.acquire(False):
        raise ValueError("Espera a que termine la tarea.")
    try:
        with connect_database() as db:
            row = db.execute("SELECT group_name FROM whatsapp_invitations WHERE invite_url=?", (link,)).fetchone()
            if not row:
                abort(404)
            label, reason = (choice, "Manual") if choice else classify_name(row[0])
            db.execute("UPDATE whatsapp_invitations SET category=?,category_reason=? WHERE invite_url=?",
                       (label, reason, link))
        scanner.export_unique()
    finally:
        lock.release()
    flash("Categoría actualizada.")
    return redirect("/invitaciones")


@app.post("/importar")
def upload():
    if not lock.acquire(False):
        raise ValueError("Hay una tarea en curso.")
    try:
        file = request.files.get("csv")
        if file and file.filename:
            if not file.filename.lower().endswith(".csv"):
                raise ValueError("Selecciona un CSV.")
            INPUT_PATH.parent.mkdir(exist_ok=True)
            path = INPUT_PATH.with_name("web_"+secrets.token_hex(6)+".csv")
            file.save(path)
            try:
                result = import_publications_csv(path)
            finally:
                path.unlink(missing_ok=True)
        else:
            result = import_publications_csv(INPUT_PATH)
        flash(f"{result['processed']} publicaciones · {len(result['new_invites'])} invitaciones nuevas · "
              f"{len(result['direct_links'])} contactos detectados · {len(result['errors'])} errores.")
        for err in result["errors"][:3]:
            flash(f"Fila {err['row']}: {err['error']}")
    finally:
        lock.release()
    return redirect("/archivos")


@app.post("/descargar/<kind>")
def download(kind):
    if not lock.acquire(False):
        raise ValueError("Espera a que termine la tarea para generar el CSV.")
    try:
        if kind == "grupos":
            path = export_groups()
        elif kind == "contactos":
            path = manager.export_direct()
        elif kind == "fuentes":
            path, _ = manager.export_links_csv()
        elif kind == "invitaciones":
            gid = int(request.form["group"]) if request.form.get("group") else None
            rows = scanner.export_unique(group_id=gid)
            name = "invitaciones_unicas.csv" if gid is None else f"invitaciones_grupo_{gid}.csv"
            path = DATA_DIR / "exports" / name if rows else None
        else:
            abort(404)
        if not path:
            raise ValueError("No hay datos para esta exportación.")
        return send_file(path, as_attachment=True)
    finally:
        lock.release()


@app.errorhandler(ValueError)
@app.errorhandler(OSError)
@app.errorhandler(sqlite3.Error)
def failed(error):
    flash(str(error))
    return redirect("/inicio")


@app.post("/historial/errores/<int:job_id>")
@app.post("/historial/errores/todos", defaults={"job_id": None})
def delete_errors(job_id):
    with connect_database() as db:
        if job_id is None:
            count = db.execute(
                "DELETE FROM web_jobs WHERE state='Error' AND id <= ?",
                (int(request.form["last_error"]),)
            ).rowcount
        else:
            count = db.execute(
                "DELETE FROM web_jobs WHERE state='Error' AND id=?", (job_id,)
            ).rowcount
    flash("Se eliminó un error del historial." if count == 1 else
          f"Errores eliminados del historial: {count}.")
    return redirect("/historial")


@app.get("/estado")
def status():
    with connect_database() as db:
        row = db.execute("SELECT * FROM web_jobs ORDER BY id DESC LIMIT 1").fetchone()
    result = dict(row) if row else {}
    if result.get("scan"):
        result["scan"] = json.loads(result["scan"])
    return result


@app.get("/")
@app.get("/<section>")
def index(section="inicio"):
    if section not in nav:
        abort(404)
    with connect_database() as db:
        groups = db.execute("""SELECT g.*,COUNT(DISTINCT w.invite_url) AS total
            FROM facebook_groups g LEFT JOIN publications p ON g.id=p.group_id
            LEFT JOIN whatsapp_links w ON w.publication_id=p.id GROUP BY g.id ORDER BY g.id DESC""").fetchall()
        jobs = db.execute("SELECT *,datetime(started,'localtime') as localtime FROM web_jobs ORDER BY id DESC LIMIT 100").fetchall()
        errors = db.execute("SELECT COUNT(*) AS total, MAX(id) AS last_id FROM web_jobs WHERE state='Error'").fetchone() if section == "historial" else None
        posts = db.execute("SELECT count(*) FROM publications").fetchone()[0]
        sources = db.execute("""SELECT w.invite_url,p.post_url,p.source_group_name,p.post_text,
            p.group_id,w.detected_at,i.method FROM whatsapp_links w JOIN publications p ON p.id=w.publication_id
            LEFT JOIN image_link_sources i ON i.publication_id=p.id AND i.url=w.invite_url
            ORDER BY w.id DESC""").fetchall()
    checks = whatsapp_verifier.records()
    by_link = {}
    for row in sources:
        link = row["invite_url"]
        if row["group_id"] and link in checks:
            by_link.setdefault(link, []).append(row)
    invites = [dict(checks[k], url=k, sources=v, category=checks[k].get("category") or "Sin clasificar")
               for k,v in by_link.items()]
    cats = Counter(r["category"] for r in invites)
    states = Counter(r["verification_status"] for r in invites)
    due = {g["id"] for g in groups_due_today()}
    return render_template("panel.html", page=section, nav=nav, token=token, opts=settings(),
        accounts=accounts(), active_account=session.get("account", 1),
        groups=groups, invites=invites, cats=cats, states=states, posts=posts, jobs=jobs, due=due,
        sources=sources, safe=safe_url, terms=scanner.SEARCH_TERMS, extra=scanner.DEEP_TERMS,
        busy=lock.locked(), active=whatsapp_verifier.ACTIVE, categories=categories, errors=errors,
        contacts=manager.direct_sources() if section=="contactos" else {},
        last_scan=json.loads(jobs[0]["scan"]) if jobs and jobs[0]["scan"] else None)


if __name__ == "__main__":
    setup()
    app.run(host=os.environ.get("PANEL_HOST", "127.0.0.1"), port=5050, debug=False, use_reloader=False)
