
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
