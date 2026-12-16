from io import BytesIO
from unittest import TestCase
from unittest.mock import patch

from PIL import Image
from src.image_reader import ImageReader, whatsapp_numbers


def sample(color):
    stream = BytesIO()
    Image.new("RGB", (120, 120), color).save(stream, "PNG")
    return stream.getvalue()


class ImageTests(TestCase):
    def test_whatsapp_numbers(self):
        for label in ("WhatsApp: (998) 123-4567", "998 123 45 67 WhatsApp",
                      "iLLAMAOWHATSAPP!\n9981234567", "WhatsApp al: 9981234567",
                      "WHATS APP\n+52 998 123 4567", "Whatsapp:529981234567"):
            self.assertEqual(whatsapp_numbers(label), ["https://wa.me/529981234567"])
        self.assertEqual(whatsapp_numbers("WhatsApp +1 202 555 0101"), ["https://wa.me/12025550101"])
        for label in ("Teléfono 9981234567", "WhatsApp: 123", "WhatsApp: 998123456789012345",
                      "WhatsApp\nPrecio de contado\n9981234567"):
            self.assertEqual(whatsapp_numbers(label), [])

    @patch("src.image_reader.ocr_text", return_value="WhatsApp: 998 123 4567")
    def test_phone_from_image(self, ocr):
        reader = ImageReader(qr=False, ocr=True)
        self.assertEqual(reader.read(sample("blue")), {"https://wa.me/529981234567":"OCR"})

    @patch("src.image_reader.ocr_text")
    @patch("src.image_reader.qr_text", return_value="https://wa.me/12025550101")
    def test_default_cache_and_budget(self, qr, ocr):
        reader = ImageReader(limit=1)
        first = sample("white")
        self.assertEqual(reader.read(first), {"https://wa.me/12025550101":"QR"})
        self.assertEqual(reader.read(sample("black")), {})
        self.assertEqual(reader.read(first), {"https://wa.me/12025550101":"QR"})
        qr.assert_called_once()
        ocr.assert_not_called()

    @patch("src.image_reader.ocr_text", return_value="chat.whatsapp.com/TestAbC")
    @patch("src.image_reader.qr_text")
    def test_ocr_only(self, qr, ocr):
        reader = ImageReader(qr=False, ocr=True)
        self.assertEqual(reader.read(sample("red")), {"https://chat.whatsapp.com/TestAbC":"OCR"})
        qr.assert_not_called()
        ocr.assert_called_once()

    def test_disabled(self):
        self.assertFalse(ImageReader(limit=0).enabled)
        self.assertFalse(ImageReader(qr=False).enabled)
        self.assertEqual(ImageReader(limit=0).read(b""), {})
