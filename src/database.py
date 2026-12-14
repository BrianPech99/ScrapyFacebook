
from contextlib import contextmanager
import sqlite3
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_DIR / "data" / "scrapyfacebook.db"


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

        connection.execute("PRAGMA foreign_keys = ON")


def save_publication(
    platform,
    source_group_name,
    post_url,
    post_text,
    links,
    published_at=None,
    db_path=DATABASE_PATH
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

        for link in set(links):

            cursor = connection.execute("""
                INSERT OR IGNORE INTO whatsapp_links (
                    publication_id,
                    invite_url
                )
                VALUES (?, ?)
            """, (publication_id, link))

            inserted_links += cursor.rowcount

    return publication_id, inserted_links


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
                p.post_url,
                p.post_text,
                p.published_at,
                w.detected_at

            FROM whatsapp_links AS w

            INNER JOIN publications AS p
                ON w.publication_id = p.id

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
