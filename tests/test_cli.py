"""End-to-end CLI tests (offline and mocked ADB)."""

import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from android_debloater.cli import main


class CliTests(unittest.TestCase):
    def test_list_presets_and_search(self) -> None:
        buf = io.StringIO()
        with patch("sys.stdout", buf):
            rc = main(["list-presets"])
        self.assertEqual(rc, 0)
        self.assertIn("samsung", buf.getvalue())
        self.assertIn("xiaomi", buf.getvalue())

        buf2 = io.StringIO()
        with patch("sys.stdout", buf2):
            rc2 = main(["list-presets", "--preset", "oppo_oneplus_realme", "--search", "pictorial"])
        self.assertEqual(rc2, 0)
        self.assertIn("com.heytap.pictorial", buf2.getvalue())

    def test_offline_plan_from_scan_and_benchmark(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            before_scan = tmp_path / "before.json"
            after_scan = tmp_path / "after.json"
            plans_dir = tmp_path / "plans"

            before_data = {
                "device": {"brand": "oppo", "model": "CPH2639", "android_version": "14"},
                "ram": {"available_kb": 1800000, "free_kb": 200000},
                "package_counts": {"total": 250, "enabled": 245, "disabled": 5},
                "running_apps_count": 40,
                "permission_counts": {"location": 12, "microphone": 5, "camera": 7, "contacts": 9},
                "all_packages": [
                    "com.heytap.pictorial",
                    "com.oplus.crashbox",
                    "com.facebook.services",
                    "com.android.systemui",
                ],
                "disabled_packages": [],
            }
            after_data = {
                "device": {"brand": "oppo", "model": "CPH2639", "android_version": "14"},
                "ram": {"available_kb": 2300000, "free_kb": 450000},
                "package_counts": {"total": 247, "enabled": 242, "disabled": 5},
                "running_apps_count": 32,
                "permission_counts": {"location": 10, "microphone": 5, "camera": 7, "contacts": 9},
                "all_packages": ["com.android.systemui"],
                "disabled_packages": [],
            }
            before_scan.write_text(json.dumps(before_data), encoding="utf-8")
            after_scan.write_text(json.dumps(after_data), encoding="utf-8")

            buf = io.StringIO()
            with patch("sys.stdout", buf):
                rc = main([
                    "plan",
                    "--from-scan",
                    str(before_scan),
                    "--preset",
                    "auto",
                    "--tier",
                    "safe",
                    "--out-dir",
                    str(plans_dir),
                ])
            self.assertEqual(rc, 0)
            self.assertIn("com.heytap.pictorial", buf.getvalue())
            self.assertEqual(len(list(plans_dir.glob("plan_*.json"))), 1)
            self.assertEqual(len(list(plans_dir.glob("plan_*.md"))), 1)

            bench_out = tmp_path / "bench.json"
            buf_bench = io.StringIO()
            with patch("sys.stdout", buf_bench):
                rc_b = main([
                    "benchmark",
                    "--before",
                    str(before_scan),
                    "--after",
                    str(after_scan),
                    "--out",
                    str(bench_out),
                ])
            self.assertEqual(rc_b, 0)
            self.assertIn("500000", buf_bench.getvalue())
            self.assertTrue(bench_out.is_file())

    def test_apply_yes_and_restore_with_mocked_adb(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            mock_client = MagicMock()
            mock_client.ensure_device.return_value = "MOCKSERIAL"
            mock_client.collect_scan.return_value = {
                "device": {"serial": "MOCKSERIAL", "brand": "xiaomi", "model": "POCO", "android_version": "14"},
                "ram": {"total": "8000000 kB", "available": "3000000 kB", "free": "500000 kB"},
                "storage": "/data 50G",
                "package_counts": {"total": 2, "system": 2, "third_party": 0, "disabled": 0, "enabled": 2},
                "running_apps_count": 1,
                "running_apps": ["com.miui.msa.global"],
                "permission_counts": {"location": 0, "microphone": 0, "camera": 0, "contacts": 0},
                "permissions": {},
                "tweaks": {},
                "all_packages": ["com.miui.msa.global", "com.android.systemui"],
                "system_packages": ["com.miui.msa.global", "com.android.systemui"],
                "third_party_packages": [],
                "disabled_packages": [],
                "enabled_packages": ["com.miui.msa.global", "com.android.systemui"],
                "detailed_packages": ["package:/system/app/MSA.apk=com.miui.msa.global"],
            }
            mock_client.uninstall_package.return_value = (True, "Success")
            mock_client.restore_package.return_value = (True, "installed")

            with patch("android_debloater.cli.AdbClient", return_value=mock_client):
                buf = io.StringIO()
                with patch("sys.stdout", buf):
                    rc = main([
                        "apply",
                        "--preset",
                        "auto",
                        "--tier",
                        "safe",
                        "--yes",
                        "--backup-dir",
                        str(tmp_path / "backups"),
                        "--reports-dir",
                        str(tmp_path / "reports"),
                    ])
                self.assertEqual(rc, 0)
                self.assertIn("[uninstalled] com.miui.msa.global", buf.getvalue())
                mock_client.uninstall_package.assert_called_once_with("com.miui.msa.global", purge_data=False)

                results_file = next((tmp_path / "reports").glob("results_*.json"))
                restore_buf = io.StringIO()
                with patch("sys.stdout", restore_buf):
                    rc_r = main(["restore", "--from-results", str(results_file)])
                self.assertEqual(rc_r, 0)
                mock_client.restore_package.assert_called_once_with("com.miui.msa.global")


if __name__ == "__main__":
    unittest.main()
