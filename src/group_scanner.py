"""Revisión acotada de grupos públicos pendientes."""
import argparse
from collections import Counter
from dataclasses import dataclass
from queue import SimpleQueue, Empty
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from time import monotonic, sleep
import csv
import re
from urllib.parse import urlencode, urlsplit

from playwright.sync_api import Error, TimeoutError as SearchTimeout, sync_playwright

from src.database import DATABASE_PATH, connect_database, groups_due_today, initialize_database, export_path
from src.facebook_browser import desktop_options, profile_dir, account_number
from src.group_extractor import export_groups
from src.manager import export_links_csv
from src.post_extractor import visible_posts, post_selector
from src.image_reader import ImageQueue, ImageReader, DEFAULT_LIMIT
from src.processor import process_publication, review_group
from src.whatsapp_links import extract_whatsapp_group_links, extract_direct_links

SEARCH_TERMS = (
    "chat.whatsapp.com", "únete a nuestro grupo", "únete al grupo",
    "enlace de invitación", "grupo de WhatsApp", "grupo de wpp", "WhatsApp", "wa.me",
)
DEEP_TERMS = (
    "link del grupo", "grupo de whats", "grupo de wsp", "grupo de wasap",
    "comunidad de WhatsApp",
)


def unique_terms(phrases):
    terms = {}
    for phrase in phrases:
        clean = " ".join(phrase.split())
        if clean:
            terms.setdefault(clean.casefold(), clean)
    return tuple(terms.values())


def interactive_search():
    initialize_database()
    with connect_database() as db:
        groups = {str(g["id"]): g for g in db.execute(
            "SELECT * FROM facebook_groups WHERE status != 'skipped' ORDER BY id"
        )}
    if not groups:
        print("Primero registra un grupo con python -m src.facebook_search")
        return None
    for number, group in groups.items():
        print(f"{number}. {group['group_name']}")
    while True:
        number = input("Número del grupo (Enter para cancelar): ").strip()
        if not number or number == "/volver":
            return None
        if number in groups:
            break
        print("Elige un número de la lista.")
    presets = {"1": (), "2": SEARCH_TERMS, "3": SEARCH_TERMS + DEEP_TERMS}
    print("1. Solo mis frases\n2. Ocho predeterminadas\n3. Búsqueda profunda (13)")
    while True:
        option = input("Modo [1]: ").strip() or "1"
        if option == "/volver":
            return None
        if option in presets:
            break
        print("Selecciona 1, 2 o 3.")
    while True:
        custom = input("Frases separadas por comas (opcionales en modos 2 y 3): ")
        if custom.strip() == "/volver":
            return None
        terms = unique_terms((*presets[option], *custom.split(",")))
        if terms:
            return groups[number], terms
        print("Escribe al menos una frase.")


def invite_sources(db_path=DATABASE_PATH, group_id=None):
    initialize_database(db_path)
    sources = {}
    with connect_database(db_path) as db:
        for row in db.execute("""
            SELECT w.invite_url, g.group_url, p.post_url FROM whatsapp_links w
            JOIN publications p ON p.id=w.publication_id
            JOIN facebook_groups g ON g.id=p.group_id
            WHERE (? IS NULL OR g.id=?) ORDER BY w.id
        """, (group_id, group_id)):
            links = extract_whatsapp_group_links(row["invite_url"])
            if links:
                sources.setdefault(links[0], set()).add((row["group_url"], row["post_url"]))
    return sources


def export_unique(db_path=DATABASE_PATH, group_id=None):
    sources = invite_sources(db_path, group_id)
    if not sources:
        print("Sin invitaciones para exportar.")
        return sources
    name = "invitaciones_unicas.csv" if group_id is None else f"invitaciones_grupo_{int(group_id)}.csv"
    path = export_path(db_path, name)
    with connect_database(db_path) as db:
        checks = {r["invite_url"]: r for r in db.execute("SELECT * FROM whatsapp_invitations")}
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow(["invite_url", "group_count", "post_count", "group_urls", "post_urls",
                         "whatsapp_name", "verification_status", "last_checked_utc", "check_count", "verification_message",
                         "category", "category_reason"])
        for link, pairs in sources.items():
            groups, posts = zip(*sorted(pairs))
            check = checks.get(link, {})
            title = check["group_name"] or "" if check else ""
            if title.lstrip().startswith(("=", "+", "-", "@")):
                title = "'" + title
            details = [check[k] for k in ("verification_status", "last_checked_at", "check_count",
                                           "verification_message")] if check else ["Pendiente", "", 0, ""]
            writer.writerow([link, len(set(groups)), len(pairs), " ".join(groups), " ".join(posts),
                             title, *details, check["category"] if check else None,
                             check["category_reason"] if check else None])
    print(f"Invitaciones únicas acumuladas: {len(sources)} | CSV: {path}")
    return sources


def scan_group(page, group, max_posts=50, scrolls=15, idle_limit=3, db_path=DATABASE_PATH,
               first_invite=False, all_invites=False, terms=SEARCH_TERMS, report=None,
               on_term=None, images=None, feed_timeout=35000):
    if images is None:
        images = ImageReader(db_path=db_path)
    with images.listen(page):
        return _scan_group(page, group, max_posts, scrolls, idle_limit, db_path,
                           first_invite, all_invites, terms, report, on_term, images, feed_timeout)


def _scan_group(page, group, max_posts, scrolls, idle_limit, db_path,
                first_invite, all_invites, terms, report, on_term, images, feed_timeout):
    content = page.locator('[role=feed]').locator(post_selector(images))
    match = re.fullmatch(r"https://www\.facebook\.com/groups/([\w.-]+)/", group["group_url"])
    if not match or match[1] in (".", ".."):
        raise ValueError("URL de grupo inválida")
    slug = match[1]
    page.goto(group["group_url"], wait_until="domcontentloaded", timeout=45000)
    public = page.get_by_text(re.compile(r"^(Grupo público|Public group)$", re.I)).filter(visible=True)
    public.first.wait_for(timeout=30000)
    if not public.evaluate_all("els => els.some(e => !e.closest('[role=feed], [role=article], [role=dialog]'))"):
        raise ValueError("Privacidad pública sin confirmar")
    posts = {}
    if first_invite or all_invites:
        sources = {}
        new = set()
        reviewed = set()
        direct_pairs = set()
        for position, term in enumerate(terms, 1):
            if on_term:
                on_term(term, position, len(terms))
            if all_invites:
                posts = {}
            print("Buscando en el grupo:", term)
            target = group["group_url"] + "search/?" + urlencode({"q": term})
            page.goto(target, wait_until="domcontentloaded", timeout=45000)
            if urlsplit(page.url)[:3] != urlsplit(target)[:3]:
                raise ValueError("La búsqueda salió del grupo")
            try:
                content.first.wait_for(timeout=9000)
            except SearchTimeout:
                if report:
                    report(term, 0, set(), True)
                print("No se cargaron mensajes para este término.")
                continue
            result = read_results(page, group, slug, posts, max_posts, scrolls,
                                  idle_limit, db_path, first_invite, target, all_invites, images)
            if all_invites:
                reviewed.update(posts)
                previous = len(sources)
                matches = set()
                for url, post in posts.items():
                    links = extract_whatsapp_group_links(post["post_text"])
                    direct = {(link, url) for link in extract_direct_links(post["post_text"])}
                    matches.update(links)
                    if direct <= direct_pairs and all(url in sources.get(link, ()) for link in links):
                        continue
                    saved = process_publication("Facebook", group["group_name"], url,
                                                post["post_text"], db_path=db_path, group_id=group["id"])
                    new.update(saved["new_invites"])
                    direct_pairs.update(direct)
                    for link in links:
                        sources.setdefault(link, set()).add(url)
                print(f"Invitaciones distintas del término: {len(matches)} | Adicionales en el grupo: {len(sources)-previous}")
                if report:
                    report(term, len(posts), matches, False)
                continue
            if result:
                return result
            if len(posts) >= max_posts:
                break
        if all_invites and reviewed:
            if report:
                return list(sources)
            print(f"Publicaciones únicas: {len(reviewed)} | Invitaciones distintas: {len(sources)} | Nuevas: {len(new)}")
            print("Contactos directos:", len({link for link, _ in direct_pairs}))
            return list(sources)
        raise ValueError("Sin invitaciones en la muestra revisada")
    wait_for_feed(page, content, feed_timeout)
    return read_results(page, group, slug, posts, max_posts, scrolls, idle_limit,
                        db_path, False, group["group_url"], images=images)


def wait_for_feed(page, content, timeout):
    # Una portada alta puede dejar el muro fuera de la zona de carga.
    start = monotonic()
    try:
        content.first.wait_for(timeout=min(2500, timeout))
    except SearchTimeout:
        if timeout <= 2500:
            raise
        page.evaluate("""() => {
            const feed = document.querySelector('[role=feed]');
            const y = feed?.getBoundingClientRect().top ?? innerHeight;
            window.scrollBy(0, Math.min(innerHeight, Math.max(0, y - 100)));
        }""")
        remaining = timeout - int((monotonic() - start) * 1000)
        if remaining <= 0:
            raise
        content.first.wait_for(timeout=remaining)


def advance_feed(page, images, previous_y, idle):
    # Esperar contenido nuevo, incluso si Facebook recicla las tarjetas.
    return page.evaluate("""([selector, previous, limit]) => {
        const cards = () => [...document.querySelectorAll('[role=feed] > div')]
            .filter(e => !e.parentElement.parentElement.closest('[role=feed]'));
        const ready = e => e.getClientRects().length &&
            (e.tagName !== 'IMG' || (e.complete && e.naturalWidth > 0));
        const signature = e => e.tagName === 'IMG' ? e.currentSrc : e.textContent;
        const items = card => [...card.querySelectorAll(selector)].filter(ready);
        const current = cards();
        const seen = new Map(current.flatMap(items).map(e => [e, signature(e)]));
        const last = current.filter(card => items(card).length).pop();
        const bottom = last?.getBoundingClientRect().bottom || 0;
        const y = Math.max(previous, scrollY);
        window.scrollTo(0, Math.max(y + innerHeight * 0.9,
            Math.min(scrollY + bottom - 100, y + innerHeight * 2)));
        return new Promise(resolve => {
            const start = performance.now();
            const timer = setInterval(() => {
                if (performance.now() - start >= limit ||
                    cards().some(card => items(card).some(e => seen.get(e) !== signature(e)))) {
                    clearInterval(timer);
                    resolve(scrollY);
                }
            }, 150);
        });
    }""", [post_selector(images), previous_y, min(3000, 1800 + idle * 600)])


def read_results(page, group, slug, posts, max_posts, scrolls, idle_limit, db_path,
                 first_invite, target, all_invites=False, images=None):
    idle = 0
    previous_y = 0
    for step in range(scrolls + 1):
        if page.url.split("?")[0].rstrip("/") != target.split("?")[0].rstrip("/"):
            raise ValueError("La página cambió de grupo")
        before = len(posts)
        before_images = images.image_count if images else 0
        for post in visible_posts(page, slug, images):
            if first_invite and (extract_whatsapp_group_links(post["post_text"]) or
                                 extract_direct_links(post["post_text"])):
                result = process_publication("Facebook", group["group_name"], post["post_url"],
                                             post["post_text"], db_path=db_path, group_id=group["id"])
                if result["links"]:
                    print("Invitación detectada en", post["post_url"])
                    return result["links"]
            old = posts.get(post["post_url"])
            if old:
                for line in old["post_text"].splitlines():
                    if line.startswith(("[OCR] ", "[QR] ")) and line not in post["post_text"]:
                        post["post_text"] += "\n" + line
            posts[post["post_url"]] = post
            if len(posts) >= max_posts or (images and images.sample_complete):
                break
        count = images.image_count if images else 0
        idle = idle + 1 if len(posts) == before and count == before_images else 0
        print(f"Desplazamientos: {step} | Publicaciones únicas: {len(posts)} | Imágenes: {count}")
        if len(posts) >= max_posts or idle >= idle_limit or step == scrolls or (images and images.sample_complete):
            break
        previous_y = advance_feed(page, images, previous_y, idle)
    if images:
        images.flush(posts)
    if first_invite or all_invites:
        return []
    if not posts:
        raise IncompleteScan("Sin publicaciones con URL verificable")
    found = {url for post in posts.values() for url in extract_whatsapp_group_links(post["post_text"])}
    if images and images.sample and not images.sample_complete:
        for post in posts.values():
            process_publication("Facebook", group["group_name"], post["post_url"],
                                post["post_text"], db_path=db_path, group_id=group["id"])
        images.previous_posts.update(url for urls in images.sources.values() for url in urls)
        raise IncompleteScan(f"Muestra parcial: {len(images.cache)}/{images.limit} imágenes")
    new = review_group(group, posts.values(), db_path)
    print(f"Invitaciones distintas: {len(found)} | Nuevas: {len(new)}")
    return new


class IncompleteScan(ValueError):
    """Un nuevo recorrido puede completar los datos pendientes."""


@dataclass
class ScanJob:
    group: object
    images: ImageReader | None = None
    retries: int = 0
    ready: float = 0


class ScanStatus:
    """Publica una sola instantánea coherente de todas las cuentas."""
    def __init__(self, groups, profiles, callback, progress):
        self.lock = Lock()
        self.callback = callback
        self.progress = progress
        self.started = monotonic()
        self.counts = Counter()
        self.errors = self.done = 0
        self.total = len(groups)
        self.pending = SimpleQueue()
        for group in groups:
            self.pending.put(ScanJob(group))
        self.workers = {n: dict(done=0, errors=0, retries=0, group="", term="") for n in profiles}
        self.publish()

    def publish(self, group="", term="", position=0, terms=0):
        if self.callback:
            self.callback(self.done, self.total, group, term, position, terms, self.errors,
                          retries=sum(w["retries"] for w in self.workers.values()),
                          workers={n: w.copy() for n, w in self.workers.items()},
                          elapsed=round(monotonic()-self.started, 1), **self.counts)

    def update(self, account, group, term, position=0, terms=0):
        with self.lock:
            self.workers[account].update(group=group, term=term)
            if not self.callback:
                self.progress(f"Cuenta {account} · {group} · {term}")
            self.publish(group, term, position, terms)

    def retry(self, account, job, reason):
        with self.lock:
            job.retries += 1
            job.ready = monotonic() + 2 ** job.retries
            worker = self.workers[account]
            worker.update(group="", term="", retries=worker["retries"]+1)
            print(f"Cuenta {account} · Reintento {job.retries} en cola · {reason}")
            self.pending.put(job)
            self.publish()

    def finish(self, account, stats, error="", amount=1):
        with self.lock:
            worker = self.workers[account]
            worker.update(group="", term="")
            worker["done"] += amount
            self.done += amount
            if error:
                worker["errors"] += amount
                worker["last_error"] = error
                self.errors += amount
                print(f"Cuenta {account} · {error}")
            self.counts.update(stats)
            print(f"Cuenta {account} · {worker['done']} terminados · Total {self.done}/{self.total}")
            if stats:
                print(("Acumulado · Imágenes encontradas: {found} | Analizadas: {images} "
                       "(nuevas: {new_images}) | Ya procesadas: {known} | Reutilizadas: {reused} "
                       "| Pendientes por límite: {skipped} | Contactos OCR: {ocr_contacts} "
                       "| Originales: {originals} | Capturas: {screenshots} "
                       "| Enlaces QR: {qr_links} | Errores: {image_errors}").format(**self.counts),
                      f"| {monotonic()-self.started:.1f} s")
            self.publish()


def run_job(page, account, job, args, terms, batch, status):
    group = job.group
    if job.images is None:
        job.images = ImageReader(args.images, not args.no_qr, args.ocr, DATABASE_PATH, args.force_images)
        job.images.sample = args.sample
        job.images.queue = status.image_queue
    images = job.images

    def notify(term, position, total):
        status.update(account, group["group_name"], term, position, total)

    notify(f"Reintento {job.retries}" if job.retries else "Abriendo grupo", 0, 0)
    if job.retries:
        sleep(max(0, job.ready - monotonic()))
    error = ""
    try:
        idle = max(args.idle, 6) if job.retries and args.sample else args.idle
        scan_group(page, group, args.posts, args.scrolls, idle,
                   first_invite=args.first_invite, all_invites=args.all_invites,
                   terms=terms, on_term=notify, images=images,
                   feed_timeout=60000 if job.retries else 35000)
        if batch:
            with connect_database() as db:
                db.execute("UPDATE facebook_groups SET status='completed', "
                           "last_scanned_at=CURRENT_TIMESTAMP WHERE id=?", (group["id"],))
    except (Error, ValueError) as exc:
        images.flush()
        error = f"{group['group_name']} · {str(exc)[:180] or type(exc).__name__}".splitlines()[0]
        temporary = isinstance(exc, (SearchTimeout, IncompleteScan)) or (
            isinstance(exc, Error) and any(code in str(exc) for code in
            ("ERR_CONNECTION_RESET", "ERR_TIMED_OUT", "ERR_NETWORK_CHANGED")))
        if temporary and job.retries < args.retries and not page.is_closed():
            status.retry(account, job, error)
            return
        if not args.first_invite and (batch or not args.all_invites):
            with connect_database() as db:
                db.execute("UPDATE facebook_groups SET status='error' WHERE id=?", (group["id"],))
    status.finish(account, images.stats(), error)


def scan_account(account, args, terms, batch, status):
    # Cada hilo es propietario de su Playwright, contexto y página.
    try:
        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                str(profile_dir(account)), **desktop_options(account), headless=False,
                no_viewport=True, args=["--start-maximized"])
            try:
                page = context.pages[0] if context.pages else context.new_page()
                while not page.is_closed():
                    try:
                        job = status.pending.get_nowait()
                    except Empty:
                        return
                    if job.retries:
                        try:
                            previous = page
                            page = context.new_page()
                            previous.close()
                        except Error:
                            status.pending.put(job)
                            return
                    run_job(page, account, job, args, terms, batch, status)
            finally:
                context.close()
    except (Error, ValueError, OSError) as exc:
        reason = (str(exc) or type(exc).__name__).splitlines()[0][:180]
        status.update(account, "", f"Perfil no disponible: {reason}")


def main(argv=None, *, selected_id=None, selected_ids=None, custom_terms=None,
         progress=print, on_scan=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--groups", type=int)
    parser.add_argument("--extra-term", action="append", default=[], help="Añadir una búsqueda opcional")
    parser.add_argument("--posts", type=int, default=50)
    parser.add_argument("--images", type=int, default=DEFAULT_LIMIT, help="Máximo de imágenes por grupo")
    parser.add_argument("--no-qr", action="store_true", help="Desactivar ZXing")
    parser.add_argument("--force-images", action="store_true", help="Repetir los métodos activos")
    parser.add_argument("--ocr", action="store_true", help="Activar RapidOCR")
    parser.add_argument("--scrolls", type=int, default=15)
    parser.add_argument("--idle", type=int, default=3)
    parser.add_argument("--name", help="Nombre exacto del grupo")
    parser.add_argument("--deep", action="store_true", help="Añadir las cinco frases opcionales")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--interactive", action="store_true", help="Elegir grupo y escribir frases en consola")
    mode.add_argument("--first-invite", action="store_true", help="Probar un solo grupo hasta la primera invitación")
    mode.add_argument("--all-invites", action="store_true", help="Buscar invitaciones en los grupos pendientes o en --name")
    mode.add_argument("--export-unique", action="store_true", help="Regenerar CSV sin abrir Facebook")
    parser.add_argument("--retries", type=int, choices=range(4), default=2, help="Reintentos por grupo")
    parser.add_argument("--sample", action="store_true", help="Completar --images capturas distintas en el muro")
    profiles = parser.add_mutually_exclusive_group()
    profiles.add_argument("--account", type=account_number, default=1)
    profiles.add_argument("--accounts", type=account_number, nargs="+", help="Perfiles para repartir el lote")
    args = parser.parse_args(argv)
    if args.sample and (args.first_invite or args.all_invites or args.interactive or
                        args.images < 1 or (args.no_qr and not args.ocr)):
        parser.error("--sample requiere recorrido del muro con lectura de imágenes activa")
    if args.deep and not (args.first_invite or args.all_invites):
        parser.error("--deep requiere --first-invite o --all-invites")
    if args.interactive and (args.name or args.groups is not None or args.extra_term):
        parser.error("En modo interactivo elige el grupo y las frases en la consola")
    if args.export_unique:
        export_unique()
        return
    if args.extra_term and (not args.all_invites or not all(t.strip() for t in args.extra_term)):
        parser.error("--extra-term requiere --all-invites y texto")
    terms = unique_terms((*SEARCH_TERMS, *(DEEP_TERMS if args.deep else ()), *args.extra_term))
    if (args.groups is not None and args.groups < 1) or min(args.posts, args.idle) < 1 or min(args.images, args.scrolls) < 0:
        parser.error("Límites inválidos")
    batch = args.all_invites and not args.name and selected_id is None
    if custom_terms:
        terms = custom_terms
    if selected_ids is not None:
        ids = list(dict.fromkeys(selected_ids))
        with connect_database() as db:
            available = {r["id"]: r for r in db.execute(
                "SELECT * FROM facebook_groups WHERE status!='skipped'")}
        if not ids or any(i not in available for i in ids):
            raise ValueError("Elige grupos disponibles.")
        groups = [available[i] for i in ids]
        args.groups = len(groups)
    elif selected_id is not None:
        with connect_database() as db:
            groups = db.execute("SELECT * FROM facebook_groups WHERE id=? AND status!='skipped'",
                                (selected_id,)).fetchall()
        if not groups:
            raise ValueError("Grupo no disponible")
    elif args.interactive:
        choice = interactive_search()
        if choice is None:
            return
        group, terms = choice
        groups = [group]
        args.all_invites = True
        print("Frases seleccionadas:", ", ".join(terms))
    elif args.first_invite or (args.all_invites and args.name):
        with connect_database() as db:
            groups = db.execute("SELECT * FROM facebook_groups WHERE group_name=? AND status != 'skipped'",
                                (args.name,)).fetchall()
        if len(groups) != 1:
            if argv is not None:
                raise ValueError("El nombre debe coincidir con un único grupo registrado.")
            parser.error("Indica un único grupo registrado con --name")
    else:
        groups = [g for g in groups_due_today() if not args.name or g["group_name"] == args.name]
    if not batch and args.groups is None:
        args.groups = 3
    if args.all_invites:
        before = invite_sources()
    if not groups:
        print("Sin grupos pendientes que coincidan.")
        return
    selected = list({g["id"]: g for g in groups[:args.groups]}.values())
    profiles = list(dict.fromkeys(args.accounts or [args.account]))[:len(selected)]
    status = ScanStatus(selected, profiles, on_scan, progress)
    status.image_queue = ImageQueue() if args.ocr and args.images and not args.first_invite else None
    try:
        if len(profiles) == 1:
            scan_account(profiles[0], args, terms, batch, status)
        else:
            with ThreadPoolExecutor(max_workers=len(profiles), thread_name_prefix="facebook") as pool:
                jobs = [pool.submit(scan_account, n, args, terms, batch, status) for n in profiles]
                for job in jobs:
                    job.result()
        while not status.pending.empty():
            pending = status.pending.get_nowait()
            status.finish(profiles[0], pending.images.stats() if pending.images else {},
                          f"{pending.group['group_name']} · Sin navegadores disponibles")
    finally:
        if status.image_queue:
            status.image_queue.close()
        export_groups()
        export_links_csv()
        after = export_unique()
        if args.all_invites:
            print("Invitaciones agregadas al consolidado:", len(after.keys() - before.keys()))
    failures = status.errors
    if failures and argv is None:
        raise SystemExit(1)
    return failures


if __name__ == "__main__":
    main()
