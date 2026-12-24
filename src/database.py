
from contextlib import contextmanager
import sqlite3
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_DIR / "data"
DATABASE_PATH = DATA_DIR / "scrapyfacebook.db"
INPUT_PATH = DATA_DIR / "imports" / "publications_input.csv"
SCREENSHOTS = DATA_DIR / "screenshots"


def export_path(db_path, name):
    folder = Path(db_path).parent / "exports"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / name


@contextmanager
def connect_database(db_path=DATABASE_PATH):
    """
    Establece una conexión con SQLite.
    Guarda los cambios y cierra la conexión automáticamente.
    """

    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    try:
        yield connection
        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def initialize_database(db_path=DATABASE_PATH):
    """
    Crea las tablas necesarias para el proyecto.
    """

    with connect_database(db_path) as connection:

        connection.execute("BEGIN IMMEDIATE")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS facebook_groups (
                id INTEGER PRIMARY KEY,
                group_name TEXT NOT NULL,
                group_url TEXT NOT NULL UNIQUE,
                privacy TEXT NOT NULL CHECK(privacy = 'Público'),
                members_count INTEGER, members_text TEXT,
                daily_posts INTEGER, daily_posts_text TEXT,
                keyword TEXT, location TEXT,
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK(status IN ('pending','processing','completed','error','skipped')),
                last_scanned_at TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # Tabla de publicaciones
        connection.execute("""
            CREATE TABLE IF NOT EXISTS publications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                platform TEXT NOT NULL,
                source_group_name TEXT,
                post_url TEXT NOT NULL,
                post_text TEXT,
                published_at TEXT,
                detected_at TEXT DEFAULT CURRENT_TIMESTAMP,

                UNIQUE(platform, post_url)
            )
        """)

        columns = connection.execute("PRAGMA table_info(publications)")
        if "group_id" not in {row["name"] for row in columns}:
            connection.execute("""
                ALTER TABLE publications ADD COLUMN group_id INTEGER
                REFERENCES facebook_groups(id)
            """)
        connection.execute("CREATE INDEX IF NOT EXISTS idx_group ON publications(group_id)")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS processed_images (
                image_hash BLOB PRIMARY KEY NOT NULL CHECK(length(image_hash)=32),
                first_seen TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                last_seen TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                times_seen INTEGER NOT NULL DEFAULT 1
            )
        """)
        # Una fila por método completado, incluso si la lista está vacía.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS image_results (
                image_hash BLOB NOT NULL REFERENCES processed_images(image_hash),
                method TEXT NOT NULL CHECK(method IN ('QR','OCR')),
                links_json TEXT NOT NULL,
                retry INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY(image_hash, method)
            )
        """)
        # Algunas búsquedas omiten las publicaciones sin enlaces en publications.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS image_posts (
                image_hash BLOB NOT NULL REFERENCES processed_images(image_hash),
                post_url TEXT NOT NULL,
                PRIMARY KEY(image_hash, post_url)
            )
        """)
        # Tabla de enlaces detectados
        connection.execute("""
            CREATE TABLE IF NOT EXISTS whatsapp_links (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                publication_id INTEGER NOT NULL,
                invite_url TEXT NOT NULL,
                detected_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY(publication_id)
                    REFERENCES publications(id),

                UNIQUE(publication_id, invite_url)
            )
        """)

        connection.execute("CREATE INDEX IF NOT EXISTS idx_invite ON whatsapp_links(invite_url)")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS image_link_sources (
                publication_id INTEGER NOT NULL REFERENCES publications(id),
                url TEXT NOT NULL,
                method TEXT NOT NULL CHECK(method IN ('QR','OCR')),
                PRIMARY KEY(publication_id,url)
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS whatsapp_direct_links (
                direct_url TEXT NOT NULL,
                publication_id INTEGER NOT NULL REFERENCES publications(id),
                detected_at TEXT DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (direct_url, publication_id)
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS whatsapp_invitations (
                invite_url TEXT PRIMARY KEY,
                group_name TEXT,
                verification_status TEXT NOT NULL,
                verification_message TEXT NOT NULL,
                last_checked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                check_count INTEGER NOT NULL DEFAULT 1
            )
        """)
        fields = {row["name"] for row in connection.execute("PRAGMA table_info(whatsapp_invitations)")}
        if "category" not in fields:
            connection.execute("ALTER TABLE whatsapp_invitations ADD COLUMN category TEXT")
        if "category_reason" not in fields:
            connection.execute("ALTER TABLE whatsapp_invitations ADD COLUMN category_reason TEXT")


def groups_due_today(db_path=DATABASE_PATH):
    """Incluye revisiones completadas antes de hoy según la fecha local."""
    initialize_database(db_path)
    with connect_database(db_path) as db:
        return db.execute("""
            SELECT * FROM facebook_groups
            WHERE status IN ('pending', 'error')
               OR (status = 'completed' AND (
                   last_scanned_at IS NULL OR
                   date(last_scanned_at, 'localtime') < date('now', 'localtime')
               ))
            ORDER BY last_scanned_at, id
        """).fetchall()


def save_groups(groups, keyword, location, db_path=DATABASE_PATH):
    initialize_database(db_path)
    with connect_database(db_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        before = connection.execute("SELECT COUNT(*) FROM facebook_groups").fetchone()[0]
        connection.executemany("""
            INSERT INTO facebook_groups (
                group_name, group_url, privacy, members_count, members_text,
                daily_posts, daily_posts_text, keyword, location
            ) VALUES (
                :group_name, :group_url, :privacy, :members_count, :members_text,
                :daily_posts, :daily_posts_text, :keyword, :location
            )
            ON CONFLICT(group_url) DO UPDATE SET
                group_name = excluded.group_name,
                members_count = COALESCE(excluded.members_count, members_count),
                members_text = COALESCE(excluded.members_text, members_text),
                daily_posts = excluded.daily_posts,
                daily_posts_text = excluded.daily_posts_text,
                keyword = excluded.keyword, location = excluded.location,
                updated_at = CURRENT_TIMESTAMP
        """, (dict(group, keyword=keyword, location=location) for group in groups))
        return connection.execute("SELECT COUNT(*) FROM facebook_groups").fetchone()[0] - before


def save_publication(
    platform,
    source_group_name,
    post_url,
    post_text,
    links,
    published_at=None,
    db_path=DATABASE_PATH,
    group_id=None,
    return_details=False,
    direct_links=()
):
    """
    Guarda una publicación y los enlaces encontrados.

    Evita registrar dos veces la misma publicación
    o el mismo enlace dentro de una publicación.
    """

    if not platform or not post_url:
        raise ValueError(
            "La plataforma y la URL de la publicación son obligatorias."
        )

    initialize_database(db_path)

    inserted_links = 0
    new_invites = []

    with connect_database(db_path) as connection:

        connection.execute("PRAGMA foreign_keys = ON")

        connection.execute("""
            INSERT OR IGNORE INTO publications (
                platform,
                source_group_name,
                post_url,
                post_text,
                published_at
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            platform,
            source_group_name,
            post_url,
            post_text,
            published_at
        ))

        publication = connection.execute("""
            SELECT id
            FROM publications
            WHERE platform = ? AND post_url = ?
        """, (platform, post_url)).fetchone()

        publication_id = publication["id"]
        if group_id is not None:
            changed = connection.execute("""
                UPDATE publications SET group_id = ?
                WHERE id = ? AND (group_id IS NULL OR group_id = ?)
            """, (group_id, publication_id, group_id))
            if not changed.rowcount:
                raise ValueError("La publicación ya pertenece a otro grupo.")

        connection.executemany("""
            INSERT OR IGNORE INTO whatsapp_direct_links(direct_url,publication_id)
            VALUES (?,?)
        """, ((url, publication_id) for url in direct_links))

        for url in (*links, *direct_links):
            for method in ("QR", "OCR"):
                if f"[{method}] {url}" in (post_text or "").splitlines():
                    connection.execute("""
                        INSERT OR IGNORE INTO image_link_sources(publication_id,url,method)
                        VALUES (?,?,?)
                    """, (publication_id, url, method))
                    break
        for link in dict.fromkeys(links):
            known = connection.execute(
                "SELECT 1 FROM whatsapp_links WHERE invite_url = ? LIMIT 1", (link,)
            ).fetchone()

            cursor = connection.execute("""
                INSERT OR IGNORE INTO whatsapp_links (
                    publication_id,
                    invite_url
                )
                VALUES (?, ?)
            """, (publication_id, link))

            inserted_links += cursor.rowcount
            if cursor.rowcount and not known:
                new_invites.append(link)

    if return_details:
        return publication_id, inserted_links, new_invites
    return publication_id, inserted_links


def direct_sources(db_path=DATABASE_PATH):
    initialize_database(db_path)
    result = {}
    with connect_database(db_path) as db:
        for row in db.execute("""
            SELECT d.direct_url, d.detected_at, p.post_url, p.source_group_name, g.group_url, i.method
            FROM whatsapp_direct_links d JOIN publications p ON p.id=d.publication_id
            LEFT JOIN image_link_sources i ON i.publication_id=p.id AND i.url=d.direct_url
            LEFT JOIN facebook_groups g ON g.id=p.group_id
            ORDER BY d.detected_at DESC, d.publication_id DESC
        """):
            result.setdefault(row["direct_url"], []).append(row)
    return result


def get_all_links(db_path=DATABASE_PATH):
    """
    Recupera todos los enlaces y sus publicaciones de origen.
    """

    initialize_database(db_path)

    with connect_database(db_path) as connection:

        results = connection.execute("""
            SELECT
                w.id AS link_id,
                w.invite_url,
                p.platform,
                p.source_group_name,
                g.group_url,
                p.post_url,
                p.post_text,
                p.published_at,
                w.detected_at

            FROM whatsapp_links AS w

            INNER JOIN publications AS p
                ON w.publication_id = p.id
            LEFT JOIN facebook_groups AS g ON g.id = p.group_id

            ORDER BY w.id DESC
        """).fetchall()

    return results


def count_records(db_path=DATABASE_PATH):
    """
    Cuenta publicaciones y enlaces almacenados.
    """

    initialize_database(db_path)

    with connect_database(db_path) as connection:

        publications = connection.execute("""
            SELECT COUNT(*) FROM publications
        """).fetchone()[0]

        links = connection.execute("""
            SELECT COUNT(*) FROM whatsapp_links
        """).fetchone()[0]

    return publications, links


if __name__ == "__main__":

    initialize_database()

    publications, links = count_records()

    print("BASE DE DATOS INICIALIZADA")
    print("--------------------------")
    print(f"Publicaciones: {publications}")
    print(f"Enlaces: {links}")
    print(f"Ubicación: {DATABASE_PATH}")
