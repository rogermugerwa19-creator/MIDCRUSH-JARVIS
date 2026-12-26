"""Tests that file deletion waits for explicit human confirmation."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import file_controller


class FileDeletionApprovalTests(unittest.TestCase):
    def _patch_paths(self, root):
        return (
            patch.object(file_controller, "_resolve_path", return_value=root),
            patch.object(file_controller, "_is_safe_path", return_value=True),
            patch.object(file_controller, "_get_desktop", return_value=root / "Desktop"),
            patch.object(file_controller, "_get_downloads", return_value=root / "Downloads"),
            patch.object(file_controller, "_get_documents", return_value=root / "Documents"),
            patch.object(file_controller, "_get_pictures", return_value=root / "Pictures"),
            patch.object(file_controller, "_get_music", return_value=root / "Music"),
            patch.object(file_controller, "_get_videos", return_value=root / "Videos"),
        )

    def test_delete_requests_confirmation_and_does_not_delete_immediately(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "notes.txt"
            target.write_text("keep this", encoding="utf-8")
            patches = self._patch_paths(root)
            with (
                *patches,
                patch.object(file_controller.confirm, "pending_title", return_value=""),
                patch.object(file_controller.confirm, "request", return_value="[CONFIRMATION_PENDING]") as request,
                patch.object(file_controller, "delete_file") as delete,
            ):
                result = file_controller.file_controller({
                    "action": "delete", "path": temp, "name": "notes.txt"
                })
            self.assertIn("CONFIRMATION_PENDING", result)
            request.assert_called_once()
            kwargs = request.call_args.kwargs
            self.assertEqual(kwargs["key"], "delete_file")
            self.assertIn(str(target.resolve()), kwargs["detail"])
            self.assertIn("Recycle Bin/Trash", kwargs["detail"])
            self.assertTrue(callable(kwargs["run"]))
            delete.assert_not_called()
            self.assertTrue(target.exists())

    def test_pending_confirmation_blocks_another_delete_request(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "notes.txt"
            target.write_text("keep this", encoding="utf-8")
            with (
                *self._patch_paths(root),
                patch.object(file_controller.confirm, "pending_title", return_value="Send message?"),
                patch.object(file_controller.confirm, "request") as request,
                patch.object(file_controller, "delete_file") as delete,
            ):
                result = file_controller.file_controller({
                    "action": "delete", "path": temp, "name": "notes.txt"
                })
            self.assertIn("already awaiting confirmation", result)
            request.assert_not_called()
            delete.assert_not_called()
            self.assertTrue(target.exists())

    def test_protected_directory_is_refused_before_confirmation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            protected = root / "Documents"
            protected.mkdir()
            with (
                patch.object(file_controller, "_resolve_path", return_value=root),
                patch.object(file_controller, "_is_safe_path", return_value=True),
                patch.object(file_controller, "_get_desktop", return_value=root / "Desktop"),
                patch.object(file_controller, "_get_downloads", return_value=root / "Downloads"),
                patch.object(file_controller, "_get_documents", return_value=protected),
                patch.object(file_controller, "_get_pictures", return_value=root / "Pictures"),
                patch.object(file_controller, "_get_music", return_value=root / "Music"),
                patch.object(file_controller, "_get_videos", return_value=root / "Videos"),
                patch.object(file_controller.confirm, "request") as request,
            ):
                result = file_controller.file_controller({
                    "action": "delete", "path": temp, "name": "Documents"
                })
            self.assertIn("Protected directory", result)
            request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
