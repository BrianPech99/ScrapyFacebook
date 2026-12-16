
import unittest
import tempfile

from pathlib import Path

from src.processor import process_publication
from src.database import count_records, get_all_links


class TestProcessor(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test.db"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_revision_diaria(self):
        from src.database import connect_database, groups_due_today, save_groups
        from src.group_extractor import parse_group
        from src.processor import review_group

        group = parse_group("Grupo", "https://www.facebook.com/groups/123/", "Público · 500 miembros")
        save_groups([group], "prueba", "Cancun", self.db_path)
        row, = groups_due_today(self.db_path)
        a, b = ("https://chat.whatsapp.com/" + code for code in ("ABC", "DEF"))
        posts = [{"post_url": "post1", "post_text": a}]
        self.assertEqual(review_group(row, posts, self.db_path), [a])
        self.assertFalse(groups_due_today(self.db_path))
        with connect_database(self.db_path) as db:
            db.execute("UPDATE facebook_groups SET last_scanned_at=datetime('now','-1 day')")
        row, = groups_due_today(self.db_path)
        posts[0]["post_text"] += " " + b
        posts.append({"post_url": "post2", "post_text": a})
        self.assertEqual(review_group(row, posts, self.db_path), [b])
        self.assertEqual(review_group(row, posts, self.db_path), [])
        self.assertEqual(count_records(self.db_path), (2, 3))

    def test_procesar_publicacion_con_enlaces(self):

        result = process_publication(
            platform="Facebook",
            source_group_name="Grupo de prueba",
            post_url="https://facebook.com/post/1",
            post_text="""
            Únete a nuestro grupo:
            https://chat.whatsapp.com/ABC123

            Otro grupo:
            https://chat.whatsapp.com/XYZ789
            """,
            db_path=self.db_path
        )

        self.assertEqual(result["detected_links"], 2)
        self.assertEqual(result["inserted_links"], 2)

        publications, links = count_records(self.db_path)

        self.assertEqual(publications, 1)
        self.assertEqual(links, 2)

    def test_procesar_publicacion_sin_enlaces(self):

        result = process_publication(
            platform="Facebook",
            source_group_name="Grupo de prueba",
            post_url="https://facebook.com/post/2",
            post_text="Esta publicación no contiene enlaces.",
            db_path=self.db_path
        )

        self.assertEqual(result["detected_links"], 0)

        publications, links = count_records(self.db_path)

        self.assertEqual(publications, 1)
        self.assertEqual(links, 0)

    def test_evitar_enlaces_duplicados(self):

        datos = {
            "platform": "Facebook",
            "source_group_name": "Grupo de prueba",
            "post_url": "https://facebook.com/post/3",
            "post_text": """
            https://chat.whatsapp.com/ABC123
            """,
            "db_path": self.db_path
        }

        process_publication(**datos)
        result = process_publication(**datos)

        publications, links = count_records(self.db_path)

        self.assertEqual(publications, 1)
        self.assertEqual(links, 1)
        self.assertEqual(result["inserted_links"], 0)


if __name__ == "__main__":
    print("Iniciando importador...")
    unittest.main()
