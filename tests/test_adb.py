"""Unit tests for the ADB wrapper using mocked subprocess outputs."""

from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from android_debloater.adb import AdbClient, AdbError


def _cp(stdout: str = "", stderr: str = "", returncode: int = 0) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(args=["adb"], returncode=returncode, stdout=stdout, stderr=stderr)


class AdbClientTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = AdbClient(adb_path="/usr/bin/adb")

    def test_ensure_device_handles_states(self) -> None:
        with patch("subprocess.run", return_value=_cp("List of devices attached\nABC123\tdevice model:Pixel\n")):
            self.assertEqual(self.client.ensure_device(), "ABC123")

        unauth_client = AdbClient(adb_path="/usr/bin/adb")
        with patch("subprocess.run", return_value=_cp("List of devices attached\nABC123\tunauthorized\n")):
            with self.assertRaises(AdbError) as ctx:
                unauth_client.ensure_device()
            self.assertIn("unauthorized", str(ctx.exception))

        multi_client = AdbClient(adb_path="/usr/bin/adb")
        with patch(
            "subprocess.run",
            return_value=_cp("List of devices attached\nDEV1\tdevice\nDEV2\tdevice\n"),
        ):
            with self.assertRaises(AdbError) as ctx:
                multi_client.ensure_device()
            self.assertIn("--serial", str(ctx.exception))

    def test_uninstall_disable_and_restore(self) -> None:
        client = AdbClient(serial="DEV1", adb_path="/usr/bin/adb")

        with patch("subprocess.run", return_value=_cp("Success\n")) as mock_run:
            ok, out = client.uninstall_package("com.example.bloat")
            self.assertTrue(ok)
            self.assertEqual(out, "Success")
            cmd = mock_run.call_args[0][0]
            self.assertEqual(
                cmd,
                ["/usr/bin/adb", "-s", "DEV1", "shell", "pm", "uninstall", "-k", "--user", "0", "com.example.bloat"],
            )

        with patch("subprocess.run", return_value=_cp("Package com.example.bloat new state: disabled-user\n")):
            ok, _ = client.disable_package("com.example.bloat")
            self.assertTrue(ok)

        with patch("subprocess.run", return_value=_cp("Package com.example.bloat installed for user: 0\n")):
            ok, _ = client.restore_package("com.example.bloat")
            self.assertTrue(ok)

    def test_injection_rejected_before_running_adb(self) -> None:
        client = AdbClient(serial="DEV1", adb_path="/usr/bin/adb")
        with patch("subprocess.run") as mock_run:
            with self.assertRaises(ValueError):
                client.uninstall_package("com.example.bloat; reboot")
            with self.assertRaises(ValueError):
                client.set_private_dns("bad host; id")
            mock_run.assert_not_called()

    def test_get_ram_and_running_apps(self) -> None:
        client = AdbClient(serial="DEV1", adb_path="/usr/bin/adb")
        meminfo = "MemTotal:        8000000 kB\nMemFree:          500000 kB\nMemAvailable:    3200000 kB\n"
        dumpsys = "Total RAM: 8,000,000K\nFree RAM: 3,200,000K\n"

        with patch("subprocess.run", side_effect=[_cp(meminfo), _cp(dumpsys)]):
            ram = client.get_ram_stats()
            self.assertEqual(ram["available_kb"], 3200000)
            self.assertIn("Total RAM:", ram["dumpsys_summary"])

        ps_out = "USER PID NAME\nu0_a1 123 com.example.bloat:service\nu0_a2 456 com.other.app\n"
        with patch("subprocess.run", return_value=_cp(ps_out)):
            running = client.get_running_apps({"com.example.bloat"})
            self.assertEqual(running, ["com.example.bloat"])


if __name__ == "__main__":
    unittest.main()
