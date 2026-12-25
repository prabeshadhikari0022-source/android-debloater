"""Unit tests for safety guardrails and preset validation."""

import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from android_debloater.catalog import load_all_presets
from android_debloater.safety import (
    check_protection,
    validate_hostname,
    validate_package_name,
)


class SafetyTests(unittest.TestCase):
    def test_validate_package_name_accepts_valid_ids(self) -> None:
        self.assertEqual(validate_package_name(" com.example.app "), "com.example.app")
        self.assertEqual(validate_package_name("org.lineageos.jelly"), "org.lineageos.jelly")
        self.assertEqual(
            validate_package_name("com.google.android.apps.wellbeing"),
            "com.google.android.apps.wellbeing",
        )

    def test_validate_package_name_rejects_malicious_or_malformed(self) -> None:
        for bad in ("", "android", "com.foo;id", "com.foo && ls", "com..foo", "com.foo/bar"):
            with self.assertRaises(ValueError):
                validate_package_name(bad)

    def test_validate_hostname(self) -> None:
        self.assertEqual(validate_hostname("dns.adguard-dns.com"), "dns.adguard-dns.com")
        for bad in ("", "localhost", "bad host", "dns.com;rm -rf /"):
            with self.assertRaises(ValueError):
                validate_hostname(bad)

    def test_core_packages_are_protected(self) -> None:
        critical = [
            "android",
            "com.android.systemui",
            "com.android.phone",
            "com.android.settings",
            "com.google.android.gms",
            "com.android.vending",
            "com.miui.securitycenter",
            "com.xiaomi.finddevice",
            "com.google.android.webview",
            "com.qualcomm.qti.telephonyservice",
        ]
        for pkg in critical:
            protected, reason = check_protection(pkg)
            self.assertTrue(protected, f"Expected {pkg} to be protected")
            self.assertIsNotNone(reason)

    def test_non_core_bloat_is_not_blocked(self) -> None:
        for pkg in ("com.facebook.services", "com.miui.msa.global", "com.heytap.pictorial"):
            protected, reason = check_protection(pkg)
            self.assertFalse(protected, f"Did not expect {pkg} to be blocked: {reason}")

    def test_all_bundled_presets_are_valid_and_unprotected(self) -> None:
        catalogs = load_all_presets()
        self.assertGreaterEqual(len(catalogs), 8)
        for preset_name, catalog in catalogs.items():
            self.assertGreater(len(catalog.packages), 0, f"Empty preset: {preset_name}")
            for entry in catalog.packages:
                validate_package_name(entry.id)
                protected, reason = check_protection(entry.id)
                self.assertFalse(
                    protected,
                    f"Bundled preset {preset_name} contains protected pkg {entry.id}: {reason}",
                )


if __name__ == "__main__":
    unittest.main()
