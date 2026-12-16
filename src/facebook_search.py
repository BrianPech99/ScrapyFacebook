
from pathlib import Path
import argparse

from src.database import save_groups, SCREENSHOTS
from src.group_extractor import extract_groups, export_groups

from dotenv import load_dotenv
from playwright.sync_api import (
    sync_playwright, expect, Error as PlaywrightError,
    TimeoutError as PlaywrightTimeoutError
)

# ==========================================
# CONFIGURACIÓN
# ==========================================

PROJECT_DIR = Path(__file__).resolve().parent.parent
PROFILE_DIR = PROJECT_DIR / "data" / "facebook_profile"

load_dotenv(PROJECT_DIR / ".env")

FACEBOOK_URL = "https://www.facebook.com/"


# ==========================================
# LOCALIZAR EL BUSCADOR
# ==========================================

def find_search_box(page):

    selectors = [
        'input[placeholder*="Buscar en Facebook"]',
        'input[aria-label*="Buscar en Facebook"]',
        'input[placeholder*="Buscar"]',
        'input[aria-label*="Buscar"]'
    ]

    for selector in selectors:

        search_box = page.locator(selector).first

        try:
            search_box.wait_for(
                state="visible",
                timeout=2000
            )

            print(f"Buscador localizado: {selector}")
            return search_box

        except PlaywrightTimeoutError:
            continue

    return None


# ==========================================
# SELECCIONAR CATEGORÍA GRUPOS
# ==========================================

def select_groups(page):

    print("\nLocalizando la sección Grupos...")

    page.wait_for_timeout(3000)

    # Buscar coincidencias exactas.
    groups_elements = page.get_by_text(
        "Grupos",
        exact=True
    )

    total = groups_elements.count()

    print(f"Coincidencias encontradas: {total}")

    # Buscar el elemento visible.
    for i in range(total):

        element = groups_elements.nth(i)

        try:

            if element.is_visible():

                print(f"Elemento visible encontrado: {i + 1}")

                element.scroll_into_view_if_needed()

                page.wait_for_timeout(1000)

                element.click(timeout=5000)

                print("Sección Grupos seleccionada.")

                return True

        except Exception as error:

            print(f"No se pudo seleccionar el elemento {i + 1}: {error}")

    # Intentar localizarlo mediante su rol accesible.
    for role in ["link", "button"]:

        try:

            element = page.get_by_role(
                role,
                name="Grupos",
                exact=True
            ).first

            if element.is_visible():

                element.scroll_into_view_if_needed()
                element.click(timeout=5000)

                print("Sección Grupos seleccionada mediante su rol.")
                return True

        except Exception:
            continue

    # Guardar evidencia si no se encontró.
    debug_path = SCREENSHOTS / "groups_error.png"

    page.screenshot(
        path=str(debug_path),
        full_page=True
    )

    print("\nERROR: No se pudo seleccionar Grupos.")
    print(f"Captura guardada en: {debug_path}")

    return False


# ==========================================
# ACTIVAR EL FILTRO DE GRUPOS PÚBLICOS
# ==========================================

def select_public_filter(page, timeout=10000):
    name = "Grupos públicos"
    control = page.get_by_role("switch", name=name, exact=True).or_(
        page.get_by_role("checkbox", name=name, exact=True)
    ).or_(page.get_by_role("button", name=name, exact=True))

    # Si la etiqueta está separada, limitar la búsqueda a su fila.
    label = page.get_by_text(name, exact=True).filter(visible=True)
    row = label.locator("xpath=ancestor-or-self::*[normalize-space(.)='Grupos públicos']")

    try:
        label.or_(control).first.wait_for(state="visible", timeout=timeout)
        if not control.count():
            control = row.and_(page.locator("[aria-checked], [aria-pressed]")).or_(
                row.locator("[aria-checked], [aria-pressed], input[type=checkbox]")
            ).filter(visible=True)

        control.first.wait_for(state="visible", timeout=timeout)
        if control.count() != 1:
            print("Hay varios controles posibles para Grupos públicos.")
            return False

        if control.evaluate("el => el.matches('input[type=checkbox]')"):
            control.check(timeout=timeout)
            expect(control).to_be_checked(timeout=timeout)
        else:
            attr = "aria-checked" if control.get_attribute("aria-checked", timeout=timeout) is not None else "aria-pressed"
            state = control.get_attribute(attr, timeout=timeout)
            if state == "false":
                control.click(timeout=timeout)
            elif state != "true":
                print("El interruptor no indica si está activo.")
                return False
            expect(control).to_have_attribute(attr, "true", timeout=timeout)
        return True
    except (PlaywrightError, AssertionError) as error:
        print(f"No se pudo verificar Grupos públicos: {error}")
        return False


# ==========================================
# REALIZAR BÚSQUEDA
# ==========================================

def search_public_groups(keyword, location, limit=10, interactive=True):

    search_query = f"{keyword} {location}"

    with sync_playwright() as playwright:

        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False,
            no_viewport=True,
            args=["--start-maximized"]
        )

        page = context.pages[0] if context.pages else context.new_page()

        try:

            # ==================================
            # ABRIR FACEBOOK
            # ==================================

            print("\nAbriendo Facebook...")

            page.goto(
                FACEBOOK_URL,
                wait_until="domcontentloaded"
            )

            page.wait_for_timeout(5000)

            # ==================================
            # BUSCADOR
            # ==================================

            print("\nBuscando el campo de búsqueda...")

            search_box = find_search_box(page)

            if search_box is None:

                print("ERROR: No se encontró el buscador.")

                debug_path = (
                    SCREENSHOTS / "facebook_search_debug.png"
                )

                page.screenshot(
                    path=str(debug_path),
                    full_page=True
                )

                print(f"Captura guardada en: {debug_path}")

                if not interactive:
                    raise ValueError("No se encontró el buscador. Revisa la sesión.")
                input("\nPresiona ENTER para cerrar...")
                return

            # ==================================
            # INTRODUCIR BÚSQUEDA
            # ==================================

            print(f"\nRealizando búsqueda: {search_query}")

            search_box.fill(search_query)
            search_box.press("Enter")

            page.wait_for_timeout(7000)

            print("\nResultados de búsqueda cargados.")
            print("URL actual:", page.url)

            # ==================================
            # SELECCIONAR GRUPOS
            # ==================================

            groups_selected = select_groups(page)

            if not groups_selected:
                if not interactive:
                    raise ValueError("No se pudo abrir la sección Grupos.")
                input("\nPresiona ENTER para cerrar...")
                return

            print('\nActivando el filtro Grupos públicos...')
            active = select_public_filter(page)
            if active:
                groups = extract_groups(page, limit)
                if groups:
                    new = save_groups(groups, keyword, location)
                    print(f"Grupos nuevos: {new}. Actualizados: {len(groups) - new}.")
                    for group in groups:
                        print(group["group_name"], group["members_text"] or "Sin cifra", group["group_url"])
                    try:
                        print("CSV:", export_groups())
                    except OSError as error:
                        print(f"Datos guardados en SQLite. Error de exportación: {error}")
                else:
                    print("No se identificaron tarjetas públicas. Revisa la captura.")
            else:
                print("Se omitió la recopilación porque el filtro no se confirmó.")

            # GUARDAR CAPTURA
            # ==================================

            debug_path = (
                SCREENSHOTS / "public_filter_debug.png"
            )

            page.screenshot(
                path=str(debug_path),
                full_page=True
            )

            print("\nCaptura guardada en:")
            print(debug_path)

            # ==================================
            # RESULTADO
            # ==================================

            print("\n===================================")
            print("Grupos públicos: activo" if active else "Grupos públicos: sin confirmar")
            print("===================================")

            print(f"Palabra clave: {keyword}")
            print(f"Ubicación: {location}")
            print("Categoría: Grupos")

            if not interactive:
                if not active:
                    raise ValueError("No se pudo confirmar el filtro público.")
                return f"{len(groups)} grupos encontrados, {new if groups else 0} nuevos."
            print("\nEl navegador permanecerá abierto.")

            input("\nPresiona ENTER para finalizar...")

        finally:

            context.close()


# ==========================================
# EJECUCIÓN
# ==========================================

if __name__ == "__main__":

    print("===================================")
    print(" BUSCADOR DE GRUPOS DE FACEBOOK")
    print("===================================")

    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=10, help="Máximo de grupos públicos")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit debe ser positivo")
    keyword = input("\nPalabra clave: ").strip()

    location = input("Ciudad o estado: ").strip()

    if not keyword or not location:

        print("\nDebes introducir ambos datos.")

    else:

        search_public_groups(keyword, location, args.limit)
