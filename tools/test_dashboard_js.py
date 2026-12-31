"""Syntax-check the paired dashboard's inline JavaScript with Node.js."""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "dashboard" / "static" / "app.html"
SCRIPT_RE = re.compile(r"<script(?:\s[^>]*)?>(.*?)</script\s*>", re.IGNORECASE | re.DOTALL)


class DashboardJavaScriptTests(unittest.TestCase):
    def test_inline_scripts_parse_with_node(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "Node.js is required for browser JavaScript syntax validation.")
        source = APP.read_text(encoding="utf-8")
        scripts = [script for script in SCRIPT_RE.findall(source) if script.strip()]
        self.assertTrue(scripts, "No inline dashboard scripts were found.")

        with tempfile.TemporaryDirectory() as directory:
            for index, script in enumerate(scripts, 1):
                path = Path(directory) / f"dashboard-{index}.js"
                path.write_text(script, encoding="utf-8")
                result = subprocess.run(
                    [node, "--check", str(path)],
                    check=False,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(
                    result.returncode,
                    0,
                    msg=(f"Dashboard inline script {index} failed node --check:\n"
                         f"{result.stdout}\n{result.stderr}"),
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
