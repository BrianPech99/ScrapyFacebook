
import unittest

from src.whatsapp_links import extract_whatsapp_group_links


class TestWhatsAppLinks(unittest.TestCase):

    def test_detectar_un_enlace(self):

        texto = """
        Únete a nuestro grupo:
        https://chat.whatsapp.com/AbCd123456
        """

        resultado = extract_whatsapp_group_links(texto)

        self.assertEqual(
            resultado,
            ["https://chat.whatsapp.com/AbCd123456"]
        )

    def test_detectar_varios_enlaces(self):

        texto = """
        Grupo 1: https://chat.whatsapp.com/AbCd123456
        Grupo 2: https://chat.whatsapp.com/XyZ987654
        """

        resultado = extract_whatsapp_group_links(texto)

        self.assertEqual(len(resultado), 2)

    def test_eliminar_duplicados(self):

        texto = """
        https://chat.whatsapp.com/AbCd123456
        https://chat.whatsapp.com/AbCd123456
        """

        resultado = extract_whatsapp_group_links(texto)

        self.assertEqual(len(resultado), 1)

    def test_texto_sin_enlaces(self):

        texto = "Esta publicación no contiene invitaciones."

        resultado = extract_whatsapp_group_links(texto)

        self.assertEqual(resultado, [])

    def test_texto_vacio(self):

        resultado = extract_whatsapp_group_links("")

        self.assertEqual(resultado, [])


if __name__ == "__main__":
    unittest.main()
