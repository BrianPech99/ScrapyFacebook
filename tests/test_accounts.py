import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import facebook_browser as browser


class AccountTests(unittest.TestCase):
    def test_profile_discovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            original = Path(tmp) / "facebook_profile"
            with patch.object(browser, "PROFILE_DIR", original):
                self.assertEqual(browser.profile_dir(), original)
                self.assertEqual(browser.accounts(), [1, 2])
                browser.profile_dir("3").mkdir()
                self.assertEqual(browser.accounts(), [1, 2, 3])
                self.assertFalse(original.exists())

    def test_independent_desktops(self):
        with patch.dict(browser.os.environ, FB_DESKTOPS="2", DISPLAY=":99"):
            self.assertEqual(browser.desktop_options(2)["env"]["DISPLAY"], ":100")
            self.assertEqual(browser.desktop_options(1)["env"]["DISPLAY"], ":99")
            self.assertEqual(browser.os.environ["DISPLAY"], ":99")
            with self.assertRaises(ValueError):
                browser.desktop_options(3)
        with patch.dict(browser.os.environ, FB_DESKTOPS=""):
            self.assertEqual(browser.desktop_options(3), {})

    def test_invalid_profile(self):
        for value in ("", "0", -1, "01", "10000", "../data", "2/3", "a"):
            with self.assertRaises(ValueError):
                browser.profile_dir(value)
