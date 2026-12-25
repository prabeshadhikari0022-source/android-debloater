"""Unit tests for plan building, execution fallback, restore generation, and benchmarking."""

from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from android_debloater.catalog import PackageEntry
from android_debloater.planner import (
    build_debloat_plan,
    compare_scans,
    execute_plan,
    render_plan_markdown,
    write_restore_script,
)


class PlannerTests(unittest.TestCase):
    def test_build_plan_respects_installed_disabled_and_protection(self) -> None:
        scan = {
            "device": {"brand": "samsung", "model": "SM-S911B", "android_version": "14"},
            "all_packages": [
                "com.samsung.android.bixby.agent",
                "com.facebook.services",
                "com.android.systemui",
                "com.miui.msa.global",
            ],
            "disabled_packages": ["com.facebook.services"],
        }
        candidates = [
            PackageEntry("com.samsung.android.bixby.agent", "Bixby", "Bloat", "safe", "D", "B", "preset:samsung"),
            PackageEntry("com.facebook.services", "Meta", "Tracker", "safe", "D", "B", "preset:common"),
            PackageEntry("com.android.systemui", "SystemUI", "Core", "safe", "D", "B", "custom"),
            PackageEntry("com.not.installed", "Missing", "Bloat", "safe", "D", "B", "preset:common"),
        ]

        plan = build_debloat_plan(scan, candidates)
        self.assertEqual(plan["summary"]["selected_count"], 1)
        self.assertEqual(plan["summary"]["blocked_protected_count"], 1)
        self.assertEqual(plan["summary"]["already_disabled_count"], 1)
        self.assertEqual(plan["summary"]["not_installed_count"], 1)

        md = render_plan_markdown(plan)
        self.assertIn("com.samsung.android.bixby.agent", md)
        self.assertIn("Blocked by Safety Rules", md)

    def test_execute_plan_fallback_to_disable(self) -> None:
        mock_client = MagicMock()
        mock_client.uninstall_package.side_effect = [
            (True, "Success"),
            (False, "Failure [DELETE_FAILED_INTERNAL_ERROR]"),
        ]
        mock_client.disable_package.return_value = (True, "new state: disabled-user")

        results = execute_plan(
            mock_client,
            ["com.example.one", "com.example.two"],
            disable_only=False,
            fallback_disable=True,
        )
        self.assertEqual(results[0]["status"], "uninstalled")
        self.assertEqual(results[1]["status"], "disabled_fallback")

    def test_write_restore_script_is_executable_and_valid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "restore.sh"
            write_restore_script(["com.example.one", "com.example.two"], out, serial="DEV1")
            content = out.read_text(encoding="utf-8")
            self.assertIn('ADB_CMD=(adb -s "DEV1")', content)
            self.assertIn('install-existing "com.example.one"', content)
            self.assertTrue(bool(out.stat().st_mode & stat.S_IXUSR))

    def test_compare_scans(self) -> None:
        before = {
            "device": {"brand": "xiaomi", "model": "23049PCD8G"},
            "ram": {"available_kb": 2000000, "free_kb": 300000},
            "package_counts": {"total": 300, "enabled": 290, "disabled": 10},
            "running_apps_count": 45,
            "permission_counts": {"location": 20, "microphone": 8, "camera": 10, "contacts": 12},
            "all_packages": ["com.a", "com.b", "com.c"],
            "disabled_packages": [],
        }
        after = {
            "device": {"brand": "xiaomi", "model": "23049PCD8G"},
            "ram": {"available_kb": 2650000, "free_kb": 500000},
            "package_counts": {"total": 280, "enabled": 265, "disabled": 15},
            "running_apps_count": 31,
            "permission_counts": {"location": 15, "microphone": 7, "camera": 9, "contacts": 10},
            "all_packages": ["com.a"],
            "disabled_packages": ["com.a"],
        }
        diff = compare_scans(before, after)
        self.assertEqual(diff["ram"]["available_delta_kb"], 650000)
        self.assertEqual(diff["packages"]["delta_total"], -20)
        self.assertEqual(diff["packages"]["removed_packages"], ["com.b", "com.c"])
        self.assertEqual(diff["packages"]["newly_disabled_packages"], ["com.a"])
        self.assertEqual(diff["running_apps"]["delta"], -14)


if __name__ == "__main__":
    unittest.main()
