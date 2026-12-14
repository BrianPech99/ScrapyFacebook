
import unittest
import tempfile

from pathlib import Path

from src.database import (
    initialize_database,
    save_publication,
    get_all_links,
    count_records
)


class TestDatabase(unittest.TestCase):

    def setUp(self):

        self.temp_dir = tempfile.TemporaryDirectory()

        self.db_path = (
            Path(self.temp_dir.name) / "test_database.db"
        )

        initialize_database(self.db_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_guardar_publicacion_y_enlace(self):

        publication_id, inserted = save_publication(
            platform="Facebook",
            source_group_name="Grupo de prueba",
            post_url="https://example.com/publicacion/1",
            post_text="Publicación de prueba",
            links=[
                "https://chat.whatsapp.com/TEST123"
            ],
            db_path=self.db_path
        )

        self.assertGreater(publication_id, 0)
        self.assertEqual(inserted, 1)

    def test_evitar_publicaciones_duplicadas(self):

        datos = {
            "platform": "Facebook",
            "source_group_name": "Grupo de prueba",
            "post_url": "https://example.com/publicacion/1",
            "post_text": "Publicación de prueba",
            "links": [
                "https://chat.whatsapp.com/TEST123"
            ],
            "db_path": self.db_path
        }

        save_publication(**datos)
        save_publication(**datos)

        publications, links = count_records(self.db_path)

        self.assertEqual(publications, 1)
        self.assertEqual(links, 1)

    def test_recuperar_enlaces(self):

        save_publication(
            platform="Facebook",
            source_group_name="Grupo de prueba",
            post_url="https://example.com/publicacion/2",
            post_text="Otra publicación de prueba",
            links=[
                "https://chat.whatsapp.com/TEST456"
            ],
            db_path=self.db_path
        )

        results = get_all_links(self.db_path)

        self.assertEqual(len(results), 1)
        self.assertEqual(
            results[0]["invite_url"],
            "https://chat.whatsapp.com/TEST456"
        )


if __name__ == "__main__":
    unittest.main()
