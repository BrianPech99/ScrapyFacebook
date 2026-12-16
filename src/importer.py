
import csv
from pathlib import Path

from src.database import INPUT_PATH
from src.processor import process_publication


def import_publications_csv(csv_path):
    """
    Lee publicaciones desde un CSV y las procesa
    individualmente.
    """

    csv_path = Path(csv_path)

    if not csv_path.exists():
        raise FileNotFoundError(
            f"No se encontró el archivo: {csv_path}"
        )

    processed = 0
    detected_links = 0
    inserted_links = 0
    new_invites = []
    direct = set()
    errors = []

    required_columns = {
        "platform",
        "post_url",
        "post_text"
    }

    with open(
        csv_path,
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        reader = csv.DictReader(file)

        if not reader.fieldnames:
            raise ValueError("El CSV está vacío o no tiene encabezados.")

        missing_columns = required_columns - set(reader.fieldnames)

        if missing_columns:
            raise ValueError(
                f"Faltan columnas obligatorias: {missing_columns}"
            )

        for row_number, row in enumerate(reader, start=2):

            try:
                if not row["platform"] or not row["post_url"]:
                    raise ValueError(
                        "La plataforma y la URL son obligatorias."
                    )

                result = process_publication(
                    platform=row["platform"],
                    source_group_name=row.get("source_group_name", ""),
                    post_url=row["post_url"],
                    post_text=row["post_text"] or "",
                    published_at=row.get("published_at") or None
                )

                processed += 1
                detected_links += result["detected_links"]
                inserted_links += result["inserted_links"]
                new_invites.extend(result["new_invites"])
                direct.update(result["direct_links"])

            except Exception as error:
                errors.append({
                    "row": row_number,
                    "error": str(error)
                })

    return {
        "processed": processed,
        "detected_links": detected_links,
        "inserted_links": inserted_links,
        "new_invites": new_invites,
        "direct_links": sorted(direct),
        "errors": errors
    }


if __name__ == "__main__":

    csv_file = INPUT_PATH

    result = import_publications_csv(csv_file)

    print("\nRESULTADO DE LA IMPORTACIÓN")
    print("---------------------------")
    print(f"Publicaciones procesadas: {result['processed']}")
    print(f"Enlaces detectados: {result['detected_links']}")
    print(f"Contactos directos distintos: {len(result['direct_links'])}")
    print(f"Nuevas apariciones guardadas: {result['inserted_links']}")
    print(f"Invitaciones vistas por primera vez: {len(result['new_invites'])}")
    for url in result["new_invites"]:
        print(url)
    print(f"Errores: {len(result['errors'])}")

    for error in result["errors"]:
        print(f"Fila {error['row']}: {error['error']}")
