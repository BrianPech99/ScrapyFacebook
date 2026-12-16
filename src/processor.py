
from src.whatsapp_links import extract_whatsapp_group_links, extract_direct_links
from src.database import save_publication, connect_database, DATABASE_PATH


def process_publication(
    platform,
    source_group_name,
    post_url,
    post_text,
    published_at=None,
    db_path=DATABASE_PATH,
    group_id=None
):
    """
    Extrae enlaces de WhatsApp y guarda la publicación
    junto con los enlaces detectados.
    """

    links = extract_whatsapp_group_links(post_text)
    direct = extract_direct_links(post_text)

    publication_id, inserted_links, new_invites = save_publication(
        return_details=True,
        platform=platform,
        source_group_name=source_group_name,
        post_url=post_url,
        post_text=post_text,
        links=links,
        direct_links=direct,
        group_id=group_id,
        published_at=published_at,
        db_path=db_path
    )

    return {
        "publication_id": publication_id,
        "detected_links": len(links) + len(direct),
        "direct_links": direct,
        "inserted_links": inserted_links,
        "new_invites": new_invites,
        "links": links
    }


def review_group(group, posts, db_path=DATABASE_PATH):
    """Procesa un lote completo, incluidas publicaciones anteriores editadas."""
    new_invites = []
    for post in posts:
        result = process_publication(
            "Facebook", group["group_name"], post["post_url"], post["post_text"],
            published_at=post.get("published_at"), db_path=db_path, group_id=group["id"]
        )
        new_invites.extend(result["new_invites"])
    with connect_database(db_path) as db:
        db.execute("""
            UPDATE facebook_groups SET status='completed', last_scanned_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (group["id"],))
    return new_invites


if __name__ == "__main__":

    publication = {
        "platform": "Facebook",
        "source_group_name": "Grupo de prueba",
        "post_url": "https://facebook.com/publicacion/prueba001",
        "post_text": """
        ¡Únete a nuestra comunidad!

        Grupo principal:
        https://chat.whatsapp.com/AbCd123456

        Grupo secundario:
        https://chat.whatsapp.com/XyZ987654
        """
    }

    result = process_publication(**publication)

    print("\nRESULTADO DEL PROCESAMIENTO")
    print("---------------------------")
    print(f"ID de publicación: {result['publication_id']}")
    print(f"Enlaces detectados: {result['detected_links']}")
    print(f"Enlaces nuevos guardados: {result['inserted_links']}")

    for link in result["links"]:
        print(f"- {link}")
