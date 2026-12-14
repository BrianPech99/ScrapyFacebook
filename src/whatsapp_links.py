
import re


# Patrón para identificar enlaces de invitación
# de grupos de WhatsApp.
WHATSAPP_GROUP_PATTERN = re.compile(
    r"https?://chat\.whatsapp\.com/[A-Za-z0-9]+",
    re.IGNORECASE
)


def extract_whatsapp_group_links(text):
    """
    Busca enlaces de invitación de grupos de WhatsApp
    dentro de un texto.

    Devuelve una lista de enlaces únicos.
    """

    if not isinstance(text, str) or not text:
        return []

    links = WHATSAPP_GROUP_PATTERN.findall(text)

    # Eliminar duplicados conservando el orden
    unique_links = list(dict.fromkeys(links))

    return unique_links


if __name__ == "__main__":

    texto_prueba = """
    Hola, únete a nuestro grupo:
    https://chat.whatsapp.com/AbCd123456

    También tenemos otro grupo:
    https://chat.whatsapp.com/XyZ987654

    Este enlace se repite:
    https://chat.whatsapp.com/AbCd123456
    """

    resultados = extract_whatsapp_group_links(texto_prueba)

    print("ENLACES ENCONTRADOS:")
    for enlace in resultados:
        print(enlace)

    print(f"\nTotal de enlaces únicos: {len(resultados)}")
