
import csv
from pathlib import Path

from src.database import (
    export_path,
    direct_sources,
    get_all_links,
    groups_due_today,
    count_records,
    DATABASE_PATH
)


def export_direct(db_path=DATABASE_PATH):
    contacts = direct_sources(db_path)
    if not contacts:
        return None
    path = export_path(db_path, "contactos_directos.csv")
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow(["direct_url", "source_count", "post_urls"])
        for url, rows in contacts.items():
            posts = [r["post_url"] for r in rows if r["post_url"].startswith(("https://", "http://"))]
            writer.writerow([url, len(rows), " ".join(posts)])
    return path


def search_links(query, db_path=DATABASE_PATH):
    """
    Busca enlaces por grupo, plataforma, publicación
    o enlace de WhatsApp.
    """

    results = get_all_links(db_path)

    query = query.lower().strip()

    if not query:
        return results

    filtered_results = []

    for row in results:

        searchable_text = " ".join([
            str(row["platform"] or ""),
            str(row["source_group_name"] or ""),
            str(row["post_url"] or ""),
            str(row["post_text"] or ""),
            str(row["invite_url"] or "")
        ]).lower()

        if query in searchable_text:
            filtered_results.append(row)

    return filtered_results


def export_links_csv(
    output_path=None,
    db_path=DATABASE_PATH
):
    """
    Exporta todos los enlaces almacenados a un archivo CSV.
    """

    results = get_all_links(db_path)

    if not results:
        print("Sin enlaces para exportar.")
        return None, 0
    output_path = Path(output_path) if output_path else export_path(db_path, "whatsapp_links.csv")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    columns = [
        "link_id",
        "invite_url",
        "platform",
        "source_group_name",
        "group_url",
        "post_url",
        "post_text",
        "published_at",
        "detected_at"
    ]

    with open(
        output_path,
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=columns
        )

        writer.writeheader()

        for row in results:
            writer.writerow(dict(row))

    return output_path, len(results)


def show_records(results):

    if not results:
        print("\nNo se encontraron registros.")
        return

    print("\nENLACES REGISTRADOS")
    print("-------------------")

    for row in results:

        print(f"\nID: {row['link_id']}")
        print(f"Plataforma: {row['platform']}")
        print(f"Grupo: {row['source_group_name']}")
        print(f"Enlace: {row['invite_url']}")
        print(f"Publicación: {row['post_url']}")


def show_statistics(db_path=DATABASE_PATH):

    publications, links = count_records(db_path)

    print("\nESTADÍSTICAS DEL SISTEMA")
    print("------------------------")
    print(f"Publicaciones registradas: {publications}")
    print(f"Enlaces encontrados: {links}")


def main():

    while True:

        print("\n================================")
        print("     ADMINISTRADOR SCRAPYFACEBOOK")
        print("================================")
        print("1. Mostrar todos los registros")
        print("2. Buscar enlaces")
        print("3. Exportar resultados a CSV")
        print("4. Mostrar estadísticas")
        print("5. Salir")
        print("6. Ver grupos pendientes de revisión hoy")

        option = input("\nSelecciona una opción: ").strip()

        if option == "1":

            results = get_all_links()
            show_records(results)

        elif option == "2":

            query = input("\nEscribe lo que deseas buscar: ")

            results = search_links(query)

            show_records(results)

            print(f"\nResultados encontrados: {len(results)}")

        elif option == "3":

            path, total = export_links_csv()

            print("\nEXPORTACIÓN COMPLETADA")
            print(f"Archivo: {path}")
            print(f"Registros exportados: {total}")

        elif option == "4":

            show_statistics()

        elif option == "6":
            groups = groups_due_today()
            print(f"Grupos por revisar: {len(groups)}")
            for group in groups:
                print(group["group_name"], group["group_url"])

        elif option == "5":

            print("\nCerrando administrador...")
            break

        else:

            print("\nOpción no válida. Intenta nuevamente.")


if __name__ == "__main__":
    main()
