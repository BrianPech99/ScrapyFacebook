
import csv
from pathlib import Path

from src.database import (
    get_all_links,
    count_records,
    DATABASE_PATH
)


PROJECT_DIR = Path(__file__).resolve().parent.parent
EXPORT_PATH = PROJECT_DIR / "data" / "whatsapp_links.csv"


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
    output_path=EXPORT_PATH,
    db_path=DATABASE_PATH
):
    """
    Exporta todos los enlaces almacenados a un archivo CSV.
    """

    results = get_all_links(db_path)

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    columns = [
        "link_id",
        "invite_url",
        "platform",
        "source_group_name",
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

        elif option == "5":

            print("\nCerrando administrador...")
            break

        else:

            print("\nOpción no válida. Intenta nuevamente.")


if __name__ == "__main__":
    main()
