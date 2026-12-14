
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import (
    sync_playwright,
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
    debug_path = PROJECT_DIR / "data" / "groups_error.png"

    page.screenshot(
        path=str(debug_path),
        full_page=True
    )

    print("\nERROR: No se pudo seleccionar Grupos.")
    print(f"Captura guardada en: {debug_path}")

    return False


# ==========================================
# DIAGNÓSTICO DEL FILTRO PÚBLICO
# ==========================================

def diagnose_public_filter(page):
    print("\nDIAGNÓSTICO DEL FILTRO PÚBLICO")
    print("--------------------------------")

    elements = page.get_by_text(
        "Grupos públicos",
        exact=True
    )

    total = elements.count()
    print(f"Coincidencias encontradas: {total}")

    if total == 0:
        print("No se encontró el texto Grupos públicos.")
        return

    for i in range(total):
        element = elements.nth(i)
        print(f"\nElemento {i + 1}")

        try:
            print("Visible:", element.is_visible())
            print(
                "Etiqueta:",
                element.evaluate("(el) => el.tagName")
            )
            print(
                "Rol:",
                element.get_attribute("role")
            )
            print(
                "ARIA checked:",
                element.get_attribute("aria-checked")
            )
            print(
                "ARIA pressed:",
                element.get_attribute("aria-pressed")
            )
            print(
                "ARIA label:",
                element.get_attribute("aria-label")
            )
            print(
                "HTML:",
                element.evaluate(
                    "(el) => el.outerHTML"
                )[:1000]
            )
        except Exception as error:
            print("Error leyendo elemento:", error)


# ==========================================
# REALIZAR BÚSQUEDA
# ==========================================

def search_public_groups(keyword, location):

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
                    PROJECT_DIR / "data" / "facebook_search_debug.png"
                )

                page.screenshot(
                    path=str(debug_path),
                    full_page=True
                )

                print(f"Captura guardada en: {debug_path}")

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

                input("\nPresiona ENTER para cerrar...")
                return

            # Esperar a que carguen los resultados
            # específicos de grupos.
            page.wait_for_timeout(7000)

            print("\nSección de grupos cargada.")

            # ==================================
            # DIAGNÓSTICO GRUPOS PÚBLICOS
            # ==================================

            print("\nLocalizando el filtro Grupos públicos...")

            page.wait_for_timeout(3000)

            diagnose_public_filter(page)

            # ==================================
            # GUARDAR CAPTURA
            # ==================================

            debug_path = (
                PROJECT_DIR / "data" / "public_filter_debug.png"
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
            print(" DIAGNÓSTICO COMPLETADO")
            print("===================================")

            print(f"Palabra clave: {keyword}")
            print(f"Ubicación: {location}")
            print("Categoría: Grupos")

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

    keyword = input("\nPalabra clave: ").strip()

    location = input("Ciudad o estado: ").strip()

    if not keyword or not location:

        print("\nDebes introducir ambos datos.")

    else:

        search_public_groups(keyword, location)
