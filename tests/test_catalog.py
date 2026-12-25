"""Unit tests for preset catalog, custom list, and UAD-ng loaders."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from android_debloater.catalog import (
    load_all_presets,
    load_custom_package_list,
    load_uad_list,
    resolve_presets_for_brand,
    select_preset_packages,
    tiers_up_to,
)


class CatalogTests(unittest.TestCase):
    def test_tiers_up_to_is_inclusive(self) -> None:
        self.assertEqual(tiers_up_to("safe"), {"safe"})
        self.assertEqual(tiers_up_to("recommended"), {"safe", "recommended"})
        self.assertEqual(tiers_up_to("advanced"), {"safe", "recommended", "advanced"})
        with self.assertRaises(ValueError):
            tiers_up_to("invalid")

    def test_resolve_presets_for_brand(self) -> None:
        catalogs = load_all_presets()
        self.assertEqual(
            resolve_presets_for_brand("OPPO", catalogs),
            ["common", "google", "carriers_partners", "oppo_oneplus_realme"],
        )
        self.assertEqual(
            resolve_presets_for_brand("Redmi", catalogs),
            ["common", "google", "carriers_partners", "xiaomi"],
        )
        self.assertEqual(
            resolve_presets_for_brand("samsung", catalogs),
            ["common", "google", "carriers_partners", "samsung"],
        )

    def test_select_preset_packages_filters_by_tier(self) -> None:
        catalogs = load_all_presets()
        safe_only = select_preset_packages(["google"], "safe", catalogs)
        rec = select_preset_packages(["google"], "recommended", catalogs)
        self.assertGreater(len(rec), len(safe_only))
        self.assertTrue(all(entry.tier == "safe" for entry in safe_only.values()))

    def test_load_custom_package_list_txt_and_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            txt_path = Path(tmp) / "pkgs.txt"
            txt_path.write_text(
                "# comment\npackage:com.example.one\ncom.example.two # inline\n\n",
                encoding="utf-8",
            )
            txt_entries = load_custom_package_list(txt_path)
            self.assertEqual([e.id for e in txt_entries], ["com.example.one", "com.example.two"])

            json_path = Path(tmp) / "pkgs.json"
            json_path.write_text(
                json.dumps({"packages": ["com.example.three", {"id": "com.example.four", "name": "Four"}]}),
                encoding="utf-8",
            )
            json_entries = load_custom_package_list(json_path)
            self.assertEqual([e.id for e in json_entries], ["com.example.three", "com.example.four"])
            self.assertEqual(json_entries[1].name, "Four")

    def test_load_uad_list(self) -> None:
        sample = {
            "com.example.safe": {
                "list": "Oem",
                "description": "Safe to remove.",
                "removal": "Recommended",
            },
            "com.example.adv": {
                "list": "Oem",
                "description": "Advanced item.",
                "removal": "Advanced",
            },
            "com.example.unsafe": {
                "list": "Aosp",
                "description": "Do not remove.",
                "removal": "Unsafe",
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            uad_path = Path(tmp) / "uad_lists.json"
            uad_path.write_text(json.dumps(sample), encoding="utf-8")

            safe_map = load_uad_list(uad_path, max_tier="safe")
            self.assertIn("com.example.safe", safe_map)
            self.assertNotIn("com.example.adv", safe_map)
            self.assertNotIn("com.example.unsafe", safe_map)

            rec_map = load_uad_list(uad_path, max_tier="recommended")
            self.assertIn("com.example.adv", rec_map)
            self.assertNotIn("com.example.unsafe", rec_map)


if __name__ == "__main__":
    unittest.main()
