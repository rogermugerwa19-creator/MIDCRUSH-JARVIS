"""Source-contract tests for the native connected-app workflow HUD section."""
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def source_class(path: str, name: str):
    tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
    return next(node for node in tree.body
                if isinstance(node, ast.ClassDef) and node.name == name)


def source_method(cls, name: str) -> str:
    node = next(node for node in cls.body
                if isinstance(node, ast.FunctionDef) and node.name == name)
    return ast.unparse(node)


class ConnectedWorkflowUiTests(unittest.TestCase):
    def test_workspace_has_separate_connected_workflow_section(self):
        workspace = source_class("gui/overlays.py", "WorkspaceOverlay")
        init = source_method(workspace, "__init__")
        self.assertIn("CONNECTED APP WORKFLOWS", init)
        self.assertIn("self._workflow_box", init)
        self.assertIn("self._refresh_connected_workflows", init)
        self.assertIn("self._workflow_timer", init)

    def test_workflow_rows_show_state_progress_and_report_control(self):
        workspace = source_class("gui/overlays.py", "WorkspaceOverlay")
        refresh = source_method(workspace, "_refresh_connected_workflows")
        self.assertIn("QProgressBar()", refresh)
        self.assertIn("current_step", refresh)
        self.assertIn("step_count", refresh)
        self.assertIn("needs_review", refresh)
        self.assertIn("latest_result", refresh)
        self.assertIn("setToolTip", refresh)
        self.assertIn("VIEW", refresh)
        self.assertIn("_view_workflow_report", refresh)

    def test_workflow_controls_call_pause_resume_cancel_off_the_ui_thread(self):
        workspace = source_class("gui/overlays.py", "WorkspaceOverlay")
        control = source_method(workspace, "_control_connected_workflow")
        self.assertIn("control_job", control)
        self.assertIn("pause", control)
        self.assertIn("resume", control)
        self.assertIn("cancel", control)
        self.assertIn("threading.Thread", control)

    def test_workflow_report_uses_the_window_content_callback(self):
        workspace = source_class("gui/overlays.py", "WorkspaceOverlay")
        report = source_method(workspace, "_view_workflow_report")
        self.assertIn("_on_workflow_report", report)
        self.assertIn("report", report)

        window = source_class("gui/window.py", "MainWindow")
        open_workspace = source_method(window, "_open_workspace")
        self.assertIn("_content_sig.emit", open_workspace)
        self.assertIn("on_workflow_report", open_workspace)

    def test_research_workspace_controls_remain_separate(self):
        workspace = source_class("gui/overlays.py", "WorkspaceOverlay")
        refresh = source_method(workspace, "_refresh_background_tasks")
        control = source_method(workspace, "_control_workspace_task")
        self.assertIn("core.tasks", refresh)
        self.assertIn("workspace_tasks", refresh)
        self.assertIn("control_workspace_task", control)
        method_names = {
            node.name for node in workspace.body
            if isinstance(node, ast.FunctionDef)
        }
        self.assertIn("_refresh_background_tasks", method_names)
        self.assertIn("_refresh_connected_workflows", method_names)
        self.assertNotEqual("_refresh_background_tasks", "_refresh_connected_workflows")


if __name__ == "__main__":
    unittest.main(verbosity=2)
