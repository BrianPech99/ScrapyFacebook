import unittest
from unittest.mock import patch

from src import main


@patch("builtins.print")
@patch("src.main.initialize_database")
class MenuTests(unittest.TestCase):
    def run_menu(self, *answers):
        with patch("builtins.input", side_effect=answers):
            main.main()

    def test_select_account(self, *_):
        with patch("src.main.check_facebook_session") as review, patch("src.main.active_account", 1):
            self.run_menu("12", "3", "0", "1", "9")
            review.assert_called_once_with(3)

    def test_discovery_and_cancel(self, *_):
        with patch("src.main.search_public_groups") as search:
            self.run_menu("x", "1", "Rentas", "/volver", "1", "Motos", "Cancún", "0", "5", "9")
            search.assert_called_once_with("Motos", "Cancún", 5, account=1)

    def test_standard_deep_and_custom(self, *_):
        with patch("src.main.groups_due_today", return_value=[1, 2]), patch(
            "src.main.group_scanner.main", return_value=0
        ) as scan:
            defaults = [""] * 7
            self.run_menu("2", "", *defaults, "3", "1", *defaults, "4", *defaults, "9")
            standard, deep, custom = [call.args[0] for call in scan.call_args_list]
            self.assertEqual(standard[:3], ["--groups", "2", "--all-invites"])
            self.assertNotIn("--deep", standard)
            self.assertIn("--deep", deep)
            self.assertIn("--interactive", custom)

    def test_no_pending_or_cancel(self, *_):
        with patch("src.main.groups_due_today", return_value=[]), patch(
            "src.main.group_scanner.main"
        ) as scan:
            self.run_menu("2", "3", "4", "/volver", "9")
            scan.assert_not_called()

    def test_export_and_recovery(self, *_):
        with patch("src.main.export_groups", side_effect=PermissionError), patch(
            "src.main.group_scanner.export_unique"
        ) as export:
            self.run_menu("7", "1", "7", "3", "9")
            export.assert_called_once()
