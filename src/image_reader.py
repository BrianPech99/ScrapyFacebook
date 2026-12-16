"""Lectura local de imágenes visibles. Cada instancia corresponde a un grupo."""
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
import logging
import re

from PIL import Image
from playwright.sync_api import Error
from src.whatsapp_links import extract_direct_links, extract_whatsapp_group_links

DEFAULT_LIMIT = 20
PHOTO = 'a[href*="/photo"] img, img[data-visualcompletion="media-vc-image"]'

WHATSAPP = r"whats[ \t]*app"
PHONE = r"(?<![\d+])(?:\+|00)?\(?[0-9](?:[ \t().-]*[0-9]){7,14}(?![ \t().-]*[0-9])"
GAP = r"[ \t:!¡.,()/–—-]*(?:(?:al|celular|tel[eé]fono|n[uú]mero)[ \t:.-]*)?\n?[ \t:!¡.,()/–—-]*"


def whatsapp_numbers(text):
    """Solo números adyacentes a WhatsApp. Diez dígitos locales se interpretan en México."""
    found = {}
    for pattern in (WHATSAPP + GAP + f"({PHONE})", f"({PHONE})" + GAP + WHATSAPP):
        for raw in re.findall(pattern, text, re.I):
            digits = re.sub(r"\D", "", raw)
            if raw.startswith("00"):
                digits = digits[2:]
            elif not raw.startswith("+") and len(digits) == 10:
                digits = "52" + digits
            elif not raw.startswith("+") and not (digits.startswith("52") and len(digits) == 12):
                continue
            if digits.startswith("52") and not re.fullmatch(r"52[2-9][0-9]{9}", digits):
                continue
            if re.fullmatch(r"[1-9][0-9]{7,14}", digits):
                found["https://wa.me/" + digits] = None
    return list(found)


@lru_cache(maxsize=1)
def ocr_engine():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)


def ocr_text(image):
    import numpy as np
    rows, _ = ocr_engine()(np.asarray(image)[:, :, ::-1].copy(), use_cls=False)
    return "\n".join(row[1] for row in rows or [])


def qr_text(image):
    import zxingcpp
    codes = zxingcpp.read_barcodes(image, formats=zxingcpp.BarcodeFormat.QRCode)
    if not codes and image.width < 800:
        larger = image.resize((image.width*3, image.height*3), Image.Resampling.BICUBIC)
        codes = zxingcpp.read_barcodes(larger, formats=zxingcpp.BarcodeFormat.QRCode)
    return "\n".join(code.text for code in codes if code.valid)


def links_in(text):
    text = re.sub(r"(?<![\w./:-])chat\.whatsapp\.com/", "https://chat.whatsapp.com/", text, flags=re.I)
    return extract_whatsapp_group_links(text) + extract_direct_links(text)


class ImageReader:
    def __init__(self, limit=DEFAULT_LIMIT, qr=True, ocr=False):
        self.limit = limit
        self.methods = []
        if qr:
            self.methods.append(("QR", qr_text))
        if ocr:
            self.methods.append(("OCR", ocr_text))
        self.cache = {}
        self.urls = {}
        self.errors = 0
        self.card_keys = set()
        self.sources = {}
        self.phone_links = set()

    @property
    def enabled(self):
        return bool(self.methods and self.limit > 0)

    def read(self, data):
        key = sha256(data).digest()
        if key in self.cache:
            return self.cache[key]
        if not self.enabled or len(self.cache) >= self.limit:
            return {}
        found = self.cache[key] = {}
        with Image.open(BytesIO(data)) as source:
            image = source.convert("RGB")
        for method, decode in self.methods:
            try:
                text = decode(image)
                for link in links_in(text):
                    found.setdefault(link, method)
                if method == "OCR":
                    for link in whatsapp_numbers(text):
                        self.phone_links.add((key, link))
                        found.setdefault(link, method)
            except Exception:
                self.errors += 1
                logging.exception("Falló la lectura %s de una imagen", method)
        return found

    def card_links(self, card, post_url):
        found = {}
        self.card_keys = set()
        if not self.enabled:
            return found
        for photo in card.query_selector_all(PHOTO):
            try:
                src = photo.evaluate("""img => {
                    const r=img.getBoundingClientRect();
                    if (!img.complete || !img.naturalWidth || Math.min(r.width,r.height)<96 ||
                        r.width*r.height>6000000 ||
                        img.closest('[role=comment], [aria-label^="Comentario de"], [role=feed] [role=feed]')) return '';
                    return img.currentSrc;
                }""")
                if not src:
                    continue
                if src not in self.urls:
                    if len(self.cache) >= self.limit:
                        continue
                    data = photo.screenshot(timeout=2500, scale="css")
                    self.read(data)
                    self.urls[src] = sha256(data).digest()
                key = self.urls[src]
                self.card_keys.add(key)
                self.sources.setdefault(key, set()).add(post_url)
                found.update(self.cache[key])
            except (Error, OSError, ValueError):
                self.errors += 1
        return found
