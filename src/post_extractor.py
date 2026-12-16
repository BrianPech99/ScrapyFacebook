"""Lectura del mensaje principal y del enlace de fecha de cada tarjeta."""
import re
from src.whatsapp_links import extract_direct_links
from src.image_reader import PHOTO
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Error

MESSAGE = '[data-ad-preview="message"]'
CARD = '[role="feed"] > div'


def permalink(href, slug):
    url = urlsplit(href)
    if url.hostname not in {"www.facebook.com", "m.facebook.com", "facebook.com"}:
        return None
    match = re.fullmatch(rf"/groups/{re.escape(slug)}/(?:posts|permalink)/(\d+)/?", url.path, re.I)
    if match:
        return f"https://www.facebook.com/groups/{slug}/posts/{match[1]}/"


def read_card(card, slug, images=None):
    message = card.query_selector(MESSAGE)
    anchor = message or (card.query_selector(PHOTO) if images and images.enabled else None)
    if not anchor:
        return None
    # Excluir enlaces del cuerpo, comentarios y publicaciones compartidas.
    timestamp = anchor.evaluate_handle("""(msg, slug) => {
        const root = msg.closest('[role=feed] > div');
        return [...root.querySelectorAll('a[href]')].find(a =>
            a.getClientRects().length &&
            (a.compareDocumentPosition(msg) & Node.DOCUMENT_POSITION_FOLLOWING) &&
            a.pathname.toLowerCase().startsWith('/groups/' + slug + '/') &&
            !a.pathname.includes('/user/') &&
            (a.pathname.split('/').filter(Boolean).length === 2 || a.pathname.endsWith('/search/') ||
             /\\/(posts|permalink)\\/\\d+/.test(a.pathname))
        );
    }""", slug).as_element()
    if not timestamp:
        return None
    href = timestamp.evaluate("a => a.href")
    url = permalink(href, slug)
    if not url:
        timestamp.hover(timeout=1800)
        for _ in range(5):
            url = permalink(timestamp.evaluate("a => a.href"), slug)
            if url:
                break
            card.owner_frame().page.wait_for_timeout(100)
    if not url:
        return None
    for button in (message.query_selector_all('[role=button]') if message else []):
        if button.inner_text().strip() == "Ver más":
            button.click(timeout=1800)
            message = card.query_selector(MESSAGE)
            break
    text = message_text(message) if message else ""
    has_image = False
    if images:
        for link, method in images.card_links(card, url).items():
            if link not in text:
                text += f"\n[{method}] {link}"
        has_image = bool(images.card_keys)
    return {"post_url": url, "post_text": text.strip()} if text or has_image else None


def message_text(message):
    text = message.inner_text().strip()
    for href in message.eval_on_selector_all("a[href]", "links => links.map(a => a.href)"):
        target = urlsplit(href)
        if target.hostname in {"l.facebook.com", "lm.facebook.com"}:
            href = parse_qs(target.query).get("u", [""])[0]
        for direct in extract_direct_links(href):
            if direct not in text:
                text += "\n" + direct
        if urlsplit(href).hostname == "chat.whatsapp.com" and href not in text:
            text += "\n" + href
    return text


def post_selector(images):
    return f"{MESSAGE}, {PHOTO}" if images and images.enabled else MESSAGE


def visible_posts(page, slug, images=None):
    cards = page.locator(CARD).filter(has=page.locator(post_selector(images))).element_handles()
    for card in cards:
        try:
            if card.is_visible() and card.evaluate("e => !e.parentElement.parentElement.closest('[role=feed]')"):
                post = read_card(card, slug, images)
                if post:
                    yield post
        except Error:
            if page.is_closed():
                raise
            print("Tarjeta no disponible durante la lectura.")
        finally:
            card.dispose()
