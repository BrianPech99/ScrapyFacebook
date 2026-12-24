"""Lectura local de imágenes visibles. Cada instancia corresponde a un grupo."""
from functools import lru_cache
from collections import OrderedDict
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from threading import Lock, BoundedSemaphore
from time import monotonic
from hashlib import sha256
from io import BytesIO
import json
import logging
from src.database import connect_database, initialize_database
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


_ocr_lock = Lock()


def ocr_text(image):
    import numpy as np
    with _ocr_lock:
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


class ImageQueue:
    """Un consumidor por lote. El límite incluye la captura en curso."""
    def __init__(self, capacity=4):
        if capacity < 1:
            raise ValueError("Capacidad de imágenes inválida")
        self.slots = BoundedSemaphore(capacity)
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ocr")

    def submit(self, reader, data, url):
        start = monotonic()
        self.slots.acquire()
        reader.backpressure += monotonic() - start
        try:
            task = self.pool.submit(reader.read, data, url)
        except BaseException:
            self.slots.release()
            raise
        task.add_done_callback(lambda _: self.slots.release())
        return task

    def close(self):
        self.pool.shutdown(wait=True)


class ImageReader:
    def __init__(self, limit=DEFAULT_LIMIT, qr=True, ocr=False, db_path=None, force=False):
        self.db_path = db_path
        if db_path is not None:
            initialize_database(db_path)
        self.force = force
        self.queue = None
        self.captured = set()
        self.deferred = {}
        self.tasks = []
        self.capture_errors = 0
        self.backpressure = self.drain_seconds = 0.0
        self.sample = False
        self.previous_posts = set()
        self.new_images = self.analyzed = self.known = self.reused = self.skipped = 0
        self.qr_links = set()
        self.limit = limit
        self.methods = []
        if qr:
            self.methods.append(("QR", qr_text))
        if ocr:
            self.methods.append(("OCR", ocr_text))
        self.cache = {}
        self.urls = {}
        self.responses = OrderedDict()
        self.origins = {}
        self.errors = 0
        self.card_keys = set()
        self.sources = {}
        self.phone_links = set()

    @property
    def enabled(self):
        return bool(self.methods and self.limit > 0)

    @property
    def sample_complete(self):
        return self.sample and self.image_count >= self.limit

    @property
    def image_count(self):
        return len(self.captured) if self.queue else len(self.cache)

    def flush(self, posts=None):
        """El hilo del navegador incorpora los enlaces antes de guardar el lote."""
        if not self.tasks and not self.deferred:
            return
        start = monotonic()
        tasks, self.tasks = self.tasks, []
        try:
            for task in tasks:
                task.result()
        finally:
            self.drain_seconds += monotonic() - start
        for url, keys in self.deferred.items():
            post = posts.get(url) if posts is not None else None
            for key in keys:
                self.add_source(key, url)
                if post is not None:
                    for link, method in self.cache[key].items():
                        if link not in post["post_text"]:
                            post["post_text"] = (post["post_text"] + f"\n[{method}] {link}").strip()
        self.deferred.clear()

    @contextmanager
    def listen(self, page):
        if not self.enabled:
            yield
            return

        def remember(response):
            if response.status == 200 and response.request.resource_type == "image":
                url = response.url.partition("#")[0]
                self.urls.pop(url, None)
                self.responses[url] = response
                self.responses.move_to_end(url)
                if len(self.responses) > 256:
                    self.responses.popitem(last=False)

        page.on("response", remember)
        try:
            yield
        finally:
            self.responses.clear()
            self.urls.clear()
            page.remove_listener("response", remember)

    def original(self, url):
        response = self.responses.get(url)
        if response is None:
            return None
        try:
            limit = 12 * 1024 * 1024
            if int(response.headers.get("content-length", 0)) <= limit:
                data = response.body()
                if len(data) <= limit:
                    with Image.open(BytesIO(data)) as image:
                        if image.width * image.height <= 16_000_000:
                            image.verify()
                            return data
        except (Error, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            pass
        return None

    def stats(self):
        return dict(found=len(self.cache), images=self.analyzed, new_images=self.new_images,
                    originals=sum(self.origins.values()),
                    screenshots=len(self.origins) - sum(self.origins.values()),
                    known=self.known, reused=self.reused, skipped=self.skipped,
                    ocr_contacts=len(self.phone_links), qr_links=len(self.qr_links),
                    image_errors=self.errors + self.capture_errors)

    def history(self, key):
        if self.db_path is None:
            return {}, set()
        with connect_database(self.db_path) as db:
            rows = db.execute("SELECT * FROM image_results WHERE image_hash=?", (key,)).fetchall()
            return ({row["method"]: json.loads(row["links_json"]) for row in rows},
                    {row["method"] for row in rows if row["retry"]})

    def record(self, key, results, post_url, failed=()):
        if self.db_path is None:
            return
        with connect_database(self.db_path) as db:
            db.execute("""
                INSERT INTO processed_images(image_hash) VALUES (?)
                ON CONFLICT(image_hash) DO UPDATE SET
                    last_seen=CURRENT_TIMESTAMP, times_seen=times_seen+1
            """, (key,))
            db.executemany("""
                INSERT INTO image_results(image_hash,method,links_json) VALUES (?,?,?)
                ON CONFLICT(image_hash,method) DO UPDATE SET links_json=excluded.links_json, retry=0
            """, ((key, method, json.dumps(links)) for method, links in results.items()))
            db.executemany("UPDATE image_results SET retry=1 WHERE image_hash=? AND method=?",
                           ((key, method) for method in failed))
            if post_url:
                db.execute("INSERT OR IGNORE INTO image_posts VALUES (?,?)", (key, post_url))

    def read(self, data, post_url=None):
        if not self.enabled:
            return {}
        key = sha256(data).digest()
        if key in self.cache:
            self.add_source(key, post_url)
            return self.cache[key]
        saved, retry = self.history(key)
        pending = [(m, fn) for m, fn in self.methods if self.force or m not in saved or m in retry]
        self.known += int(all(m in saved and m not in retry for m, _ in self.methods))
        fresh = {}
        failed = set()
        if pending and self.analyzed < self.limit:
            failed = {m for m, _ in pending}
            self.new_images += int(not saved)
            self.analyzed += 1
            try:
                with Image.open(BytesIO(data)) as source:
                    image = source.convert("RGB")
            except (OSError, ValueError, Image.DecompressionBombError):
                self.errors += 1
            else:
                for method, decode in pending:
                    try:
                        text = decode(image)
                        links = links_in(text)
                        if method == "OCR":
                            links.extend(whatsapp_numbers(text))
                        fresh[method] = list(dict.fromkeys(links))
                    except Exception:
                        self.errors += 1
                        logging.exception("Falló la lectura %s de una imagen", method)
        elif pending:
            self.skipped += 1

        self.record(key, fresh, post_url, failed - fresh.keys())
        if post_url:
            self.sources.setdefault(key, set()).add(post_url)
        self.reused += int(any(m in saved and m not in fresh for m, _ in self.methods))
        found = self.cache[key] = {}
        for method, _ in self.methods:
            for link in fresh.get(method, saved.get(method, [])):
                found.setdefault(link, method)
                if method == "QR":
                    self.qr_links.add((key, link))
                elif link.startswith("https://wa.me/"):
                    self.phone_links.add((key, link))
        return found

    def add_source(self, key, post_url):
        if post_url and post_url not in self.sources.setdefault(key, set()):
            self.record(key, {}, post_url)
            self.sources[key].add(post_url)

    def card_links(self, card, post_url):
        found = {}
        self.card_keys = set()
        if not self.enabled or post_url in self.previous_posts:
            return found
        for photo in card.query_selector_all(PHOTO):
            if self.sample_complete:
                break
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
                src = src.partition("#")[0]
                if src not in self.urls:
                    original = self.original(src)
                    data = original or photo.screenshot(timeout=2500, scale="css")
                    key = sha256(data).digest()
                    self.origins.setdefault(key, original is not None)
                    if self.queue:
                        if key not in self.captured:
                            self.tasks.append(self.queue.submit(self, data, post_url))
                            self.captured.add(key)
                    else:
                        self.read(data, post_url)
                    self.urls[src] = key
                key = self.urls[src]
                self.card_keys.add(key)
                if self.queue:
                    self.deferred.setdefault(post_url, {})[key] = None
                else:
                    self.add_source(key, post_url)
                    found.update(self.cache[key])
            except (Error, OSError, ValueError):
                self.capture_errors += 1
        return found
