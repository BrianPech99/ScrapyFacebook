"""Menú de consola de ScrapyFacebook."""
import csv
import sqlite3

from playwright.sync_api import Error as BrowserError

from src import group_scanner, manager
from src.database import INPUT_PATH, connect_database, groups_due_today, initialize_database
from src.facebook_browser import check_facebook_session, account_number
from src.facebook_search import search_public_groups
from src.group_extractor import export_groups
from src.importer import import_publications_csv
from src.whatsapp_verifier import menu as verifier_menu
from src.categories import menu as category_menu


class Cancelled(Exception):
    """Volver al menú sin iniciar la operación."""


def ask(label, default=None):
    suffix = f" [{default}]" if default is not None else ""
    answer = input(f"{label}{suffix}: ").strip()
    if answer == "/volver" or (not answer and default is None):
        raise Cancelled
    return answer or str(default)


def number(label, default, minimum=1):
    while True:
        value = ask(label, default)
        if value.isdecimal() and int(value) >= minimum:
            return int(value)
        print(f"Escribe un entero mayor o igual a {minimum}.")


active_account = 1
scan_accounts = ()


def select_account():
    global active_account, scan_accounts
    raw = ask("Cuentas para escanear, separadas por comas (ej. 1,2)", active_account)
    scan_accounts = tuple(dict.fromkeys(account_number(n.strip()) for n in raw.split(",")))
    active_account = scan_accounts[0]
    print("La primera cuenta se usa para buscar grupos y revisar la sesión.")
    print("Para iniciar sesión usa Herramientas > Revisar sesión.")


def discover():
    keyword = ask("Palabra clave")
    location = ask("Ciudad o estado")
    search_public_groups(keyword, location, number("Máximo de grupos", 10), account=active_account)


def scan(mode):
    if mode == "custom":
        args = ["--interactive"]
    elif mode == "first":
        args = ["--first-invite", "--name", ask("Nombre exacto del grupo")]
    else:
        pending = groups_due_today()
        if not pending:
            print("No hay grupos pendientes. Usa la opción 4 para repetir una búsqueda.")
            return
        count = number(f"Grupos por revisar (pendientes: {len(pending)})", min(3, len(pending)))
        args = ["--groups", str(count)]
        if mode != "feed":
            args.append("--all-invites")
        if mode == "deep":
            args.append("--deep")
    args += ["--posts", str(number("Máximo de publicaciones por búsqueda", 30)),
             "--scrolls", str(number("Máximo de desplazamientos", 5, 0)),
             "--idle", str(number("Lecturas sin novedades antes de detenerse", 3))]
    limit = number("Imágenes a analizar por grupo (0 para omitir)", group_scanner.DEFAULT_LIMIT, 0)
    args += ["--images", str(limit)]
    if limit:
        if ask("Leer QR (s/n)", "s").lower() == "n":
            args.append("--no-qr")
        if ask("Leer texto con OCR (s/n)", "n").lower() in ("s", "si", "sí"):
            args.append("--ocr")
        if ask("Forzar nuevo análisis de imágenes (s/n)", "n").lower() in ("s", "si", "sí"):
            args.append("--force-images")
    if len(scan_accounts) > 1 and mode not in ("custom", "first"):
        args.extend(["--accounts", *map(str, scan_accounts)])
    else:
        args.extend(["--account", str(active_account)])
    if group_scanner.main(args):
        print("Quedaron revisiones incompletas. Consulta los mensajes anteriores.")


def show_groups():
    query = ask("Nombre, ubicación, * para todos o ? para pendientes", "*").casefold()
    if query == "?":
        rows = groups_due_today()
    else:
        with connect_database() as db:
            rows = [r for r in db.execute("SELECT * FROM facebook_groups ORDER BY id")
                    if query == "*" or query in f"{r['group_name']} {r['location']}".casefold()]
    for row in rows:
        print(f"\n{row['id']}. {row['group_name']} | {row['members_text'] or 'Sin cifra'}"
              f" | {row['status']}\n{row['group_url']}")
    print(f"Grupos encontrados: {len(rows)}")


def show_links():
    query = ask("Grupo, texto o URL (* para todos)", "*")
    rows = manager.search_links("" if query == "*" else query)
    manager.show_records(rows)
    print(f"Invitaciones distintas: {len({r['invite_url'] for r in rows})}")
    for url, sources in manager.direct_sources().items():
        if query == "*" or query in url or any(query.casefold() in (s["source_group_name"] or "").casefold() for s in sources):
            print("Contacto directo:", url)
            for s in sources:
                print(s["source_group_name"], s["post_url"])


def export():
    choice = ask("1. Grupos   2. Enlaces y publicaciones   3. Invitaciones únicas   4. Todos   5. Un grupo   6. Contactos")
    if choice in ("4", "6"):
        print(manager.export_direct() or "Sin contactos directos.")
        if choice == "6":
            return
    if choice == "5":
        group_id = ask("ID del grupo (consulta la opción 5 del menú principal)")
        if not group_id.isdecimal():
            raise ValueError("ID inválido")
        group_scanner.export_unique(group_id=int(group_id))
        return
    if choice not in ("1", "2", "3", "4"):
        print("Opción inválida.")
        return
    if choice in ("1", "4"):
        print("Grupos:", export_groups())
    if choice in ("2", "4"):
        path, total = manager.export_links_csv()
        print(f"{total} registros exportados a {path}")
    if choice in ("3", "4"):
        group_scanner.export_unique()


def statistics():
    manager.show_statistics()
    with connect_database() as db:
        print("Grupos registrados:", db.execute("SELECT COUNT(*) FROM facebook_groups").fetchone()[0])
        print("Invitaciones únicas de grupos registrados:", db.execute("""
            SELECT COUNT(DISTINCT invite_url) FROM whatsapp_links w
            JOIN publications p ON p.id=w.publication_id WHERE p.group_id IS NOT NULL
        """).fetchone()[0])
    print("Pendientes de revisión:", len(groups_due_today()))


def tools():
    choice = ask("1. Revisar sesión   2. Importar CSV   3. Recorrer muro   4. Primera invitación")
    if choice == "1":
        check_facebook_session(active_account)
    elif choice == "2":
        path = ask("Archivo CSV", INPUT_PATH)
        result = import_publications_csv(path.strip('"'))
        print(f"Publicaciones: {result['processed']} | Invitaciones nuevas: {len(result['new_invites'])}")
        for error in result["errors"]:
            print(f"Fila {error['row']}: {error['error']}")
    elif choice in ("3", "4"):
        scan("feed" if choice == "3" else "first")
    else:
        print("Opción inválida.")


ACTIONS = {
    "12": ("Cambiar cuenta de Facebook", select_account),
    "1": ("Buscar grupos por palabra clave y ubicación", discover),
    "2": ("Procesar grupos pendientes (8 frases)", lambda: scan("standard")),
    "3": ("Búsqueda profunda en pendientes (13 frases)", lambda: scan("deep")),
    "4": ("Búsqueda personalizada en un grupo", lambda: scan("custom")),
    "5": ("Consultar grupos guardados o pendientes", show_groups),
    "6": ("Consultar invitaciones de WhatsApp", show_links),
    "7": ("Exportar a CSV", export),
    "8": ("Mostrar estadísticas", statistics),
    "10": ("Verificar invitaciones de WhatsApp y buscar por nombre", verifier_menu),
    "11": ("Consultar o actualizar categorías de WhatsApp", category_menu),
    "0": ("Herramientas de sesión, importación y escaneo", tools),
}


def main():
    global active_account, scan_accounts
    active_account = 1
    scan_accounts = ()
    initialize_database()
    while True:
        print("\n========== SCRAPY FACEBOOK ==========")
        print("Facebook · Cuentas:", ", ".join(map(str, scan_accounts or (active_account,))))
        for key, (label, _) in ACTIONS.items():
            print(f"{key}. {label}")
        print("9. Salir\nUsa /volver en los campos del menú para cancelar.")
        try:
            choice = input("Selecciona una opción: ").strip()
        except (EOFError, KeyboardInterrupt):
            return
        if choice == "9":
            return
        if choice not in ACTIONS:
            print("Opción inválida.")
            continue
        try:
            ACTIONS[choice][1]()
        except (Cancelled, KeyboardInterrupt):
            print("\nOperación cancelada.")
        except EOFError:
            return
        except (OSError, ValueError, sqlite3.Error, BrowserError, csv.Error) as error:
            print(f"No se pudo completar la operación: {error}")


if __name__ == "__main__":
    main()
