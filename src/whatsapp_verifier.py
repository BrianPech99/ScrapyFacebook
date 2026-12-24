"""Consulta únicamente la vista previa pública, sin interacción con WhatsApp."""
from collections import Counter
import re

from playwright.sync_api import Error, sync_playwright

from src.database import DATABASE_PATH, connect_database
from src.group_scanner import export_unique, invite_sources
from src.categories import classify_name

ACTIVE = "Probablemente activo"
INVALID = "Inválido"
UNKNOWN = "Indeterminado"
RESTRICTED = "Restringido"
PENDING = "Pendiente"


def classify(status, title, body):
    if status in (401, 403, 429):
        return RESTRICTED, None, f"Acceso limitado (HTTP {status})"
    if status >= 500:
        return "Error", None, f"HTTP {status}"
    lines = [" ".join(line.split()) for line in body.splitlines() if line.strip()]
    title = " ".join((title or "").split())
    messages = {line.casefold().rstrip(".") for line in lines if line != title}
    invalid = {"este enlace de invitación no es válido", "enlace de invitación no válido",
               "este enlace de invitación se restableció", "this invite link is invalid",
               "this invite link was reset", "this invite link has been reset"}
    if messages & invalid:
        return INVALID, None, "Aviso explícito de enlace inválido o restablecido"
    generic = {"whatsapp", "whatsapp group invite", "invitación a grupo de whatsapp",
               "whatsapp group invitation", "invitación a un chat en grupo", "group chat invitation"}
    if (status == 200 and title and title in lines and title.casefold() not in generic
            and messages & {"invitación a un chat en grupo", "group chat invitation",
                             "invitación a grupo de whatsapp", "invitación a una comunidad",
                             "community invitation"}):
        return ACTIVE, title, "Nombre coincidente en la página y en og:title"
    return UNKNOWN, None, f"Sin vista previa específica confirmada (HTTP {status})"


def preview(browser, url):
    if not re.fullmatch(r"https://chat\.whatsapp\.com/[A-Za-z0-9]+", url):
        return UNKNOWN, None, "Formato no admitido"
    context = browser.new_context(locale="es-MX", accept_downloads=False, service_workers="block")
    try:
        page = context.new_page()

        def guard(route):
            request = route.request
            if request.method != "GET" or (request.is_navigation_request() and request.url != url):
                route.abort()
            elif request.resource_type in {"image", "font", "media"}:
                route.abort()
            else:
                route.continue_()

        page.route("**/*", guard)
        response = page.goto(url, wait_until="domcontentloaded", timeout=20000)
        if not response or page.url != url:
            return UNKNOWN, None, "No se pudo confirmar el destino"
        title = page.locator('meta[property="og:title"]').evaluate_all("els => els[0]?.content")
        return classify(response.status, title, page.locator("body").inner_text(timeout=4000))
    except Error as exc:
        return "Error", None, f"No se pudo leer la vista previa ({type(exc).__name__})"
    finally:
        context.close()


def records(db_path=DATABASE_PATH):
    links = invite_sources(db_path)
    with connect_database(db_path) as db:
        checks = {r["invite_url"]: dict(r) for r in db.execute("SELECT * FROM whatsapp_invitations")}
    return {link: checks.get(link, {"verification_status": PENDING}) for link in links}


def save_check(url, result, db_path=DATABASE_PATH):
    status, name, message = result
    with connect_database(db_path) as db:
        db.execute("""
            INSERT INTO whatsapp_invitations
                (invite_url, verification_status, group_name, verification_message, category, category_reason)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(invite_url) DO UPDATE SET
                group_name=COALESCE(excluded.group_name, whatsapp_invitations.group_name),
                category=CASE WHEN category_reason='Manual' THEN category
                              ELSE COALESCE(excluded.category, category) END,
                category_reason=CASE WHEN category_reason='Manual' THEN category_reason
                                     ELSE COALESCE(excluded.category_reason, category_reason) END,
                verification_status=excluded.verification_status,
                verification_message=excluded.verification_message,
                last_checked_at=CURRENT_TIMESTAMP, check_count=check_count+1
        """, (url, status, name, message, *classify_name(name)))


def verify(mode="all", db_path=DATABASE_PATH, progress=None):
    rows = records(db_path)
    links = [link for link, row in rows.items()
             if mode == "all" or (mode == "new" and row["verification_status"] == PENDING)
             or (mode == "previous" and row["verification_status"] != PENDING)]
    if not links:
        print("Sin invitaciones para esta selección.")
        return "Sin invitaciones para esta selección."
    try:
        with sync_playwright() as p:
            # Docker instala Chromium completo con --no-shell.
            browser = p.chromium.launch(channel="chromium", headless=True)
            try:
                for index, link in enumerate(links, 1):
                    result = preview(browser, link)
                    save_check(link, result, db_path)
                    if progress:
                        progress(f"{index}/{len(links)} · {result[0]}")
                    print(f"{index}/{len(links)} {result[0]} | {result[2]}", flush=True)
                    if "429" in result[2]:
                        print("WhatsApp limitó las consultas. Se detuvo el lote.")
                        return f"Consulta limitada por WhatsApp tras {index} de {len(links)}."
            finally:
                browser.close()
    finally:
        export_unique(db_path)
    return f"{len(links)} vistas previas consultadas."


def menu():
    while True:
        print("\nVERIFICAR INVITACIONES DE WHATSAPP")
        print("1. Todas   2. Solo nuevas   3. Repetir anteriores")
        print("4. Probablemente activas   5. Inválidas   6. Estadísticas")
        print("7. Buscar por nombre o listar todas   0. Volver")
        choice = input("Opción: ").strip()
        if choice in {"", "0", "/volver"}:
            return
        if choice in {"1", "2", "3"}:
            verify({"1": "all", "2": "new", "3": "previous"}[choice])
            continue
        rows = records()
        if choice == "6":
            print("Total:", len(rows))
            for status, count in Counter(r["verification_status"] for r in rows.values()).items():
                print(status, count)
        elif choice in {"4", "5", "7"}:
            query = input("Nombre (Enter para todos): ").strip().casefold() if choice == "7" else ""
            status = {"4": ACTIVE, "5": INVALID}.get(choice)
            total = 0
            for url, row in rows.items():
                name = row.get("group_name") or ""
                if (not status or row["verification_status"] == status) and query in name.casefold():
                    print(name or "Sin nombre", "|", row["verification_status"], "|",
                          row.get("last_checked_at", "Sin fecha"), "|", url)
                    total += 1
            print("Resultados:", total)
        else:
            print("Opción inválida.")
