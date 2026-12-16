"""Clasificación local por el nombre confirmado de WhatsApp."""
import re
import unicodedata
from collections import defaultdict

from src.database import DATABASE_PATH, connect_database, initialize_database

# Primero la finalidad del grupo (trabajo o formación), después el tema.
RULES = (
    ("Empleos", r"\b(empleos?|vacantes?|bolsa de trabajo|ofertas de trabajo|contrataciones|reclutamiento)\b"),
    ("Educación", r"\b(diplomados?|cursos?|talleres educativos|clases|universidad|estudiantes|capacitacion|becas|educacion)\b"),
    ("Mascotas y bienestar animal", r"\b(mascotas?|adoptar|adopcion|perros?|gatos?|perritos?|gatitos?|patitas|maltrato animal|rescate animal)\b|🐶|🐱|🐯|🐾"),
    ("Automóviles y motocicletas", r"\b(autos?|automoviles?|motos?|motocicletas?|autopartes|bikers?|rodadas|forros de volantes)\b|🏍|🚗"),
    ("Comida", r"\b(loncheria|comida|recetas|restaurantes?|taqueria|reposteria|cocina|alimentos)\b"),
    ("Comunidad y denuncias", r"\b(denuncias?|monitor ciudadano|vecinos|alerta ciudadana)\b"),
    ("Transporte y maquinaria", r"\b(transporte|maquinaria pesada|fletes)\b"),
    ("Compra y venta", r"\b(compras?|ventas?|reventa|mayoreo|menudeo|tienda|shopping|fashion|ropa|calzado|shoes|pacas|muebleria|bazar|remates?)\b"),
    ("Entretenimiento", r"\b(entretenimiento|cine|videojuegos|memes|conciertos|musica)\b"),
)


def classify_name(name):
    if not name or not name.strip():
        return None, None
    text = unicodedata.normalize("NFKD", name).casefold()
    text = " ".join("".join(c for c in text if not unicodedata.combining(c)).split())
    for category, pattern in RULES:
        match = re.search(pattern, text)
        if match:
            return category, match[0]
    return "Otros", "Sin indicios suficientes"


def reclassify(db_path=DATABASE_PATH):
    initialize_database(db_path)
    with connect_database(db_path) as db:
        rows = db.execute("""SELECT invite_url, group_name FROM whatsapp_invitations
                             WHERE category_reason IS NOT 'Manual'""").fetchall()
        db.executemany("""
            UPDATE whatsapp_invitations SET category=?, category_reason=? WHERE invite_url=?
        """, [(*classify_name(name), url) for url, name in rows])


def menu():
    from src.group_scanner import export_unique
    from src.whatsapp_verifier import records

    while True:
        groups = defaultdict(list)
        for url, row in records().items():
            groups[row.get("category") or "Sin clasificar"].append((url, row))
        print("\nCATEGORÍAS DE WHATSAPP")
        names = sorted(groups)
        for i, category in enumerate(names, 1):
            print(f"{i}. {category} ({len(groups[category])})")
        choice = input("Número para consultar, R para reclasificar o 0 para volver: ").strip().lower()
        if choice in ("", "0", "/volver"):
            return
        if choice == "r":
            reclassify()
            export_unique()
        elif choice.isdecimal() and 1 <= int(choice) <= len(names):
            for url, row in groups[names[int(choice)-1]]:
                print(row.get("group_name") or "Sin nombre", "|", row["verification_status"],
                      "|", row.get("category_reason") or "Pendiente de nombre", "|", url)
        else:
            print("Opción inválida.")
