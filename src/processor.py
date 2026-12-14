
from src.whatsapp_links import extract_whatsapp_group_links
from src.database import save_publication, DATABASE_PATH


def process_publication(
    platform,
    source_group_name,
    post_url,
    post_text,
    published_at=None,
    db_path=DATABASE_PATH
):
    """
    Extrae enlaces de WhatsApp y guarda la publicación
    junto con los enlaces detectados.
    """

    links = extract_whatsapp_group_links(post_text)

    publication_id, inserted_links = save_publication(
        platform=platform,
        source_group_name=source_group_name,
        post_url=post_url,
        post_text=post_text,
        links=links,
        published_at=published_at,
        db_path=db_path
    )

    return {
        "publication_id": publication_id,
        "detected_links": len(links),
        "inserted_links": inserted_links,
        "links": links
    }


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
