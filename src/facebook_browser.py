
import os
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

# ==========================================
# CONFIGURACIÓN
# ==========================================

PROJECT_DIR = Path(__file__).resolve().parent.parent
PROFILE_DIR = PROJECT_DIR / "data" / "facebook_profile"

load_dotenv(PROJECT_DIR / ".env")

FACEBOOK_EMAIL = os.getenv("FACEBOOK_EMAIL")
FACEBOOK_PASSWORD = os.getenv("FACEBOOK_PASSWORD")

FACEBOOK_URL = "https://www.facebook.com/"


# ==========================================
# VALIDAR CONFIGURACIÓN
# ==========================================

def validate_configuration():

    if not FACEBOOK_EMAIL:
        raise ValueError("Falta FACEBOOK_EMAIL en el archivo .env")

    if not FACEBOOK_PASSWORD:
        raise ValueError("Falta FACEBOOK_PASSWORD en el archivo .env")


# ==========================================
# VERIFICAR SESIÓN
# ==========================================

def check_facebook_session():

    validate_configuration()

    PROFILE_DIR.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as playwright:

        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False, no_viewport=True, args=["--start-maximized"]
        )

        page = context.pages[0] if context.pages else context.new_page()

        page.goto(
            FACEBOOK_URL,
            wait_until="domcontentloaded"
        )

        page.wait_for_timeout(000)

        print("\nComprueba el estado de tu sesión en Facebook.")
        print("Si necesitas iniciar sesión, hazlo manualmente.")
        input("\nPresiona ENTER cuando hayas terminado de revisar Facebook... ")
        # Esperar 3 segundos antes de cerrar el navegador.
        page.wait_for_timeout(3000)

        print("\nVerificación finalizada.")

        context.close()


if __name__ == "__main__":
    check_facebook_session()
