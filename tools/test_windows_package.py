"""Contract tests for the Windows portable PyInstaller build.

These tests run on the ordinary Python CI worker and do not need PyInstaller.
"""
from __future__ import annotations

import ast
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class WindowsPackageContractTests(unittest.TestCase):
    def test_spec_uses_legacy_onedir_layout_and_bundles_runtime_directories(self):
        spec_path = ROOT / "MIDCRUSH-JARVIS.spec"
        self.assertTrue(spec_path.is_file(), "missing PyInstaller spec")
        source = spec_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(spec_path))

        self.assertIn('contents_directory="."', source)
        self.assertIn('name="MIDCRUSH-JARVIS"', source)
        self.assertIn("exclude_binaries=True", source)
        self.assertIn("console=False", source)
        self.assertIn('collect_all("playwright")', source)
        self.assertIn('hookspath=[str(ROOT / "hooks")]', source)

        for path in (
            "actions", "plugins", "dashboard", "agents", "locales", "models",
            "core/prompt.txt", "core/face_model.obj", "config/jarvis.ico", "LICENSE",
        ):
            self.assertIn(path, source, f"spec does not bundle {path}")
        self.assertTrue(any(
            isinstance(node, ast.Call) and getattr(node.func, "id", "") == "Analysis"
            for node in ast.walk(tree)
        ))
        self.assertTrue(any(
            isinstance(node, ast.Call) and getattr(node.func, "id", "") == "COLLECT"
            for node in ast.walk(tree)
        ))

    def test_playwright_is_collected_as_filesystem_source_for_its_relative_driver(self):
        hook_path = ROOT / "hooks" / "hook-playwright.py"
        self.assertTrue(hook_path.is_file(), "missing Playwright filesystem hook")
        hook_source = hook_path.read_text(encoding="utf-8")
        self.assertIn('module_collection_mode = "py"', hook_source)

    def test_spec_does_not_bundle_runtime_user_state_or_credentials(self):
        spec_path = ROOT / "MIDCRUSH-JARVIS.spec"
        source = spec_path.read_text(encoding="utf-8").lower()
        for forbidden in (
            "api_keys.json", "memory/workflows", "memory\\workflows",
            "oauth_tokens", "token.json", "config.json",
        ):
            self.assertNotIn(forbidden, source)

    def test_package_smoke_finds_missing_required_paths(self):
        from core.package_smoke import APP_FILES, RESOURCE_FILES, check_bundle

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            app_dir = root / "app"
            resource_dir = root / "resources"
            for relative in APP_FILES:
                path = app_dir / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("# fixture\n", encoding="utf-8")
            for relative in RESOURCE_FILES:
                path = resource_dir / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("fixture\n", encoding="utf-8")

            self.assertEqual(check_bundle(app_dir, resource_dir), [])

            missing = APP_FILES[0]
            (app_dir / missing).unlink()
            errors = check_bundle(app_dir, resource_dir)
            self.assertTrue(any(missing in error for error in errors), errors)

    def test_main_handles_package_smoke_before_ui_audio_and_gemini_startup(self):
        source = (ROOT / "main.py").read_text(encoding="utf-8")
        smoke = source.index("--package-smoke-test")
        for startup_import in (
            "import sounddevice as sd",
            "from ui import JarvisUI",
            "from google import genai",
        ):
            self.assertLess(smoke, source.index(startup_import), startup_import)
        self.assertIn("run_package_smoke_test", source)

    def test_smoke_contract_checks_real_runtime_imports_and_dynamic_discovery(self):
        from core import package_smoke

        self.assertIn("numpy", package_smoke.REQUIRED_IMPORTS)
        self.assertIn("sounddevice", package_smoke.REQUIRED_IMPORTS)
        self.assertIn("google.genai", package_smoke.REQUIRED_IMPORTS)
        self.assertIn("PyQt6", package_smoke.REQUIRED_IMPORTS)
        self.assertIn("ui", package_smoke.REQUIRED_IMPORTS)
        self.assertIn("cv2", package_smoke.REQUIRED_IMPORTS)
        source = Path(package_smoke.__file__).read_text(encoding="utf-8")
        self.assertIn("discover_actions", source)
        self.assertIn("discover_plugins", source)
        self.assertIn("compute_driver_executable", source)
        self.assertIn("Playwright Node executable missing", source)
        self.assertIn("Playwright CLI script missing", source)
        self.assertIn('"web_search"', source)
        self.assertIn('"gmail_control"', source)
        self.assertIn('"calendar_control"', source)

    def test_windows_workflow_builds_smokes_and_uploads_portable_artifact(self):
        workflow = ROOT / ".github" / "workflows" / "windows-package.yml"
        self.assertTrue(workflow.is_file(), "missing Windows packaging workflow")
        source = workflow.read_text(encoding="utf-8").lower()
        for token in (
            "windows-latest", "pyinstaller", "midcrush-jarvis.spec",
            "--package-smoke-test", "compress-archive", "actions/upload-artifact@v4",
            "midcrush-jarvis-windows-x64.zip",
        ):
            self.assertIn(token, source, token)


if __name__ == "__main__":
    unittest.main(verbosity=2)
