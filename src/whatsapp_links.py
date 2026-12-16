
import re
from urllib.parse import parse_qs, unquote, urlsplit


DIRECT_URL = re.compile(
    r"(?<![\w./@=:-])(?:https?://)?(?:wa\.me/|(?:api|web)\.whatsapp\.com/send/?\?)[^\s<>\"']+",
    re.I
)


def extract_direct_links(text):
    """Un enlace canónico por número. No guarda el mensaje prellenado."""
    if not isinstance(text, str):
        return []
    found = {}
    for raw in DIRECT_URL.findall(text):
        raw = raw.rstrip(".,;:!?)]}…")
        url = urlsplit(raw if "://" in raw else "https://" + raw)
        if url.hostname == "wa.me":
            token = re.fullmatch(r"/message/([A-Za-z0-9]{14})/?", url.path)
            if token:
                found["https://wa.me/message/" + token[1]] = None
                continue
            number = unquote(url.path[1:].removesuffix("/"))
        else:
            number = parse_qs(url.query).get("phone", [""])[0].strip()
        if re.fullmatch(r"\+?[1-9][0-9]{6,14}", number):
            found["https://wa.me/" + number.lstrip("+")] = None
    return list(found)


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

    links = ["https://chat.whatsapp.com/" + url.rsplit("/", 1)[1]
             for url in WHATSAPP_GROUP_PATTERN.findall(text)]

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
