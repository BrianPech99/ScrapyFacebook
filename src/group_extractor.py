"""Metadatos de las tarjetas públicas cargadas en la búsqueda de Facebook."""
import csv
import re
from decimal import Decimal

from src.database import DATABASE_PATH, connect_database, initialize_database, export_path

URL = re.compile(r"https://(?:www\.|m\.)?facebook\.com/groups/([\w.-]+)/?(?:[?#].*)?", re.I)
MEMBERS = re.compile(r"(\d+(?:[., ]\d+)*)(?: (mil|millón|millones))?(?: de)? miembros?\b", re.I)
POSTS = re.compile(r"(\d+)\+? publicaci(?:ón|ones) al día", re.I)


def parse_group(name, url, metadata):
    match = URL.fullmatch(url)
    text = " ".join(metadata.split())
    if not match or not name.strip() or not re.match(r"^Público\s*[·•]", text, re.I):
        return None
    slug = match[1].lower()
    if slug in {"feed", "discover", "create", "joins", "search", ".", ".."}:
        return None
    members = MEMBERS.search(text)
    count = None
    if members:
        number, unit = members.groups()
        if unit:
            factor = 1000 if unit.lower() == "mil" else 1_000_000
            count = int(Decimal(number.replace(" ", "").replace(",", ".")) * factor)
        else:
            count = int(re.sub(r"\D", "", number))
    posts = POSTS.search(text)
    return {
        "group_name": name.strip(),
        "group_url": f"https://www.facebook.com/groups/{slug}/",
        "privacy": "Público",
        "members_count": count,
        "members_text": members[0] if members else None,
        "daily_posts": int(posts[1]) if posts else None,
        "daily_posts_text": posts[0] if posts else None,
    }


# Buscar la línea de privacidad más cercana sin mezclar tarjetas vecinas.
CARDS = r"""
links => {
    const cards = [];
    for (const link of links) {
        const name = link.innerText.trim();
        if (!name || !link.getClientRects().length) continue;
        for (let node = link.parentElement; node && node !== document.body; node = node.parentElement) {
            const lines = node.innerText.split('\n').filter(s => /^\s*(Público|Privado)\s*[·•]/i.test(s));
            if (lines.length > 1) break;
            if (lines.length === 1) {
                const other = Array.from(node.querySelectorAll('a[href*="/groups/"]'))
                    .some(a => a.innerText.trim() && a.pathname !== link.pathname);
                if (!other) cards.push([name, link.href, lines[0]]);
                break;
            }
        }
    }
    return cards;
}
"""


def extract_groups(page, limit=10):
    links = page.locator('a[href*="/groups/"]:visible')
    previous = None
    stable = 0
    for attempt in range(12):
        groups = {}
        for card in links.evaluate_all(CARDS):
            group = parse_group(*card)
            if group:
                groups[group["group_url"]] = group
                if len(groups) >= limit:
                    break
        # Facebook sustituye las tarjetas al aplicar el filtro.
        stable = stable + 1 if groups and groups == previous else 0
        if stable >= 3:
            break
        previous = groups
        page.wait_for_timeout(500)
    return list(groups.values())


def export_groups(db_path=DATABASE_PATH, output=None):
    initialize_database(db_path)
    with connect_database(db_path) as db:
        rows = db.execute("""
            SELECT g.*, COUNT(DISTINCT p.id) AS saved_posts, COUNT(w.id) AS links_found
            FROM facebook_groups g LEFT JOIN publications p ON p.group_id = g.id
            LEFT JOIN whatsapp_links w ON w.publication_id = p.id
            GROUP BY g.id ORDER BY g.members_count DESC
        """)
        columns = [col[0] for col in rows.description]
        rows = rows.fetchall()
    if not rows:
        print("Sin grupos para exportar.")
        return None
    output = output or export_path(db_path, "facebook_groups.csv")
    with open(output, "w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(columns)
        for row in rows:
            writer.writerow("'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@"))
                            else v for v in row)
    return output


if __name__ == "__main__":
    print(export_groups())
