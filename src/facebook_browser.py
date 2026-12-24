"""Perfiles persistentes e independientes de Chromium para Facebook."""
import argparse
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
from src.database import DATA_DIR

PROFILE_DIR = Path(os.environ.get("FACEBOOK_PROFILE_ROOT", DATA_DIR)) / "facebook_profile"
FACEBOOK_URL = "https://www.facebook.com/"


def account_number(value):
    raw = str(value)
    if not (raw.isascii() and raw.isdecimal() and 1 <= len(raw) <= 4 and raw[0] != "0"):
        raise ValueError("Usa un número de cuenta del 1 al 9999, sin ceros iniciales.")
    return int(raw)


def desktop_options(account):
    """Configura solo el proceso hijo, sin cambiar DISPLAY en otros hilos."""
    if not os.environ.get("FB_DESKTOPS"):
        return {}
    number = account_number(account)
    if number > int(os.environ["FB_DESKTOPS"]):
        raise ValueError(f"Cuenta {number} sin escritorio. Amplía FB_DESKTOPS y los puertos en Compose.")
    return {"env": dict(os.environ, DISPLAY=f":{98 + number}")}


def profile_dir(account=1):
    number = account_number(account)
    return PROFILE_DIR if number == 1 else PROFILE_DIR.with_name(f"facebook_profile_{number}")


def accounts():
    numbers = {1, 2}
    for path in PROFILE_DIR.parent.glob("facebook_profile_*"):
        if path.is_dir():
            try:
                numbers.add(account_number(path.name.removeprefix("facebook_profile_")))
            except ValueError:
                continue
    return sorted(numbers)


def add_account_argument(parser):
    parser.add_argument("--account", type=account_number, default=1,
                        help="Número de perfil local de Facebook (predeterminado 1)")


def check_facebook_session(account=1):
    folder = profile_dir(account)
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(folder), **desktop_options(account), headless=False, no_viewport=True, args=["--start-maximized"]
        )
        try:
            page = context.pages[0] if context.pages else context.new_page()
            page.goto(FACEBOOK_URL, wait_until="domcontentloaded")
            print(f"Cuenta {account}. Inicia sesión directamente en Chromium si es necesario.")
            input("Presiona ENTER para cerrar el navegador... ")
        finally:
            context.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    add_account_argument(parser)
    check_facebook_session(parser.parse_args().account)
