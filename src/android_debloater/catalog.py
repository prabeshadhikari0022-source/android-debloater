"""Preset catalog, plain-text list, and optional UAD-ng JSON loader."""

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set

from .safety import validate_package_name

TIER_ORDER = {"safe": 1, "recommended": 2, "advanced": 3}
ALWAYS_INCLUDED_PRESETS = ("common", "google", "carriers_partners")

OEM_PRESET_MAP = {
    "samsung": "samsung",
    "xiaomi": "xiaomi",
    "redmi": "xiaomi",
    "poco": "xiaomi",
    "oppo": "oppo_oneplus_realme",
    "oneplus": "oppo_oneplus_realme",
    "realme": "oppo_oneplus_realme",
    "oplus": "oppo_oneplus_realme",
    "vivo": "vivo",
    "iqoo": "vivo",
    "motorola": "motorola",
    "moto": "motorola",
}


@dataclass(frozen=True)
class PackageEntry:
    """Metadata describing a candidate debloat package."""

    id: str
    name: str
    category: str
    tier: str
    does: str
    breaks: str
    source: str


@dataclass(frozen=True)
class PresetCatalog:
    """Loaded metadata and packages for a single preset JSON file."""

    preset: str
    title: str
    oem: List[str]
    description: str
    packages: List[PackageEntry]


def default_presets_dir() -> Path:
    """Locate the bundled `presets/` directory relative to the repository root."""
    return Path(__file__).resolve().parents[2] / "presets"


def tiers_up_to(max_tier: str) -> Set[str]:
    """Return the inclusive set of tiers up to `max_tier`."""
    normalized = max_tier.strip().lower()
    if normalized not in TIER_ORDER:
        raise ValueError(f"Unknown tier {max_tier!r}. Choose from: safe, recommended, advanced")
    cutoff = TIER_ORDER[normalized]
    return {tier for tier, rank in TIER_ORDER.items() if rank <= cutoff}


def load_all_presets(presets_dir: Optional[Path] = None) -> Dict[str, PresetCatalog]:
    """Load all preset JSON files from `presets_dir` keyed by preset ID."""
    root = presets_dir or default_presets_dir()
    if not root.is_dir():
        raise FileNotFoundError(f"Presets directory not found: {root}")

    catalogs: Dict[str, PresetCatalog] = {}
    for path in sorted(root.glob("*.json")):
        with path.open("r", encoding="utf-8") as handle:
            raw = json.load(handle)
        preset_id = raw["preset"]
        entries: List[PackageEntry] = []
        for item in raw.get("packages", []):
            pkg_id = validate_package_name(item["id"])
            tier = item["tier"].strip().lower()
            if tier not in TIER_ORDER:
                raise ValueError(f"Invalid tier {tier!r} in {path.name} for {pkg_id}")
            entries.append(
                PackageEntry(
                    id=pkg_id,
                    name=item["name"],
                    category=item["category"],
                    tier=tier,
                    does=item["does"],
                    breaks=item["breaks"],
                    source=f"preset:{preset_id}",
                )
            )
        catalogs[preset_id] = PresetCatalog(
            preset=preset_id,
            title=raw["title"],
            oem=list(raw.get("oem", [])),
            description=raw.get("description", ""),
            packages=entries,
        )
    return catalogs


def resolve_presets_for_brand(
    brand: str, available_presets: Dict[str, PresetCatalog]
) -> List[str]:
    """Select relevant presets (`auto` mode) given a device `ro.product.brand`."""
    selected: List[str] = [p for p in ALWAYS_INCLUDED_PRESETS if p in available_presets]
    brand_lower = brand.strip().lower()
    oem_preset = OEM_PRESET_MAP.get(brand_lower)
    if oem_preset and oem_preset in available_presets and oem_preset not in selected:
        selected.append(oem_preset)
    return selected


def select_preset_packages(
    preset_names: Sequence[str],
    max_tier: str,
    catalogs: Dict[str, PresetCatalog],
    brand_hint: str = "",
) -> Dict[str, PackageEntry]:
    """Merge selected presets up to `max_tier` into an ordered package map."""
    allowed_tiers = tiers_up_to(max_tier)
    resolved_names: List[str] = []
    for name in preset_names:
        for part in name.split(","):
            cleaned = part.strip().lower()
            if not cleaned:
                continue
            if cleaned == "auto":
                for auto_name in resolve_presets_for_brand(brand_hint, catalogs):
                    if auto_name not in resolved_names:
                        resolved_names.append(auto_name)
            elif cleaned == "all":
                for p_name in sorted(catalogs.keys()):
                    if p_name not in resolved_names:
                        resolved_names.append(p_name)
            else:
                if cleaned not in catalogs:
                    available = ", ".join(sorted(catalogs.keys()))
                    raise ValueError(f"Unknown preset {cleaned!r}. Available: {available}")
                if cleaned not in resolved_names:
                    resolved_names.append(cleaned)

    merged: Dict[str, PackageEntry] = {}
    for preset_name in resolved_names:
        for entry in catalogs[preset_name].packages:
            if entry.tier in allowed_tiers:
                merged[entry.id] = entry
    return merged


def load_custom_package_list(path: Path) -> List[PackageEntry]:
    """Load package IDs from a plain-text file (1 ID per line) or JSON list."""
    if not path.is_file():
        raise FileNotFoundError(f"Package list file not found: {path}")

    raw_text = path.read_text(encoding="utf-8").strip()
    if path.suffix.lower() == ".json":
        data = json.loads(raw_text)
        items = data.get("packages", data) if isinstance(data, dict) else data
        entries: List[PackageEntry] = []
        for item in items:
            if isinstance(item, str):
                pkg_id = validate_package_name(item)
                entries.append(
                    PackageEntry(
                        id=pkg_id,
                        name=pkg_id,
                        category="Custom",
                        tier="recommended",
                        does="User-provided package.",
                        breaks="Check package before removal.",
                        source=f"list:{path.name}",
                    )
                )
            elif isinstance(item, dict) and "id" in item:
                pkg_id = validate_package_name(item["id"])
                entries.append(
                    PackageEntry(
                        id=pkg_id,
                        name=item.get("name", pkg_id),
                        category=item.get("category", "Custom"),
                        tier=item.get("tier", "recommended").lower(),
                        does=item.get("does", "User-provided package."),
                        breaks=item.get("breaks", "Review before removing."),
                        source=f"list:{path.name}",
                    )
                )
        return entries

    entries = []
    for line in raw_text.splitlines():
        stripped = line.split("#", 1)[0].strip()
        if not stripped:
            continue
        if stripped.startswith("package:"):
            stripped = stripped[len("package:"):].strip()
        pkg_id = validate_package_name(stripped)
        entries.append(
            PackageEntry(
                id=pkg_id,
                name=pkg_id,
                category="Custom",
                tier="recommended",
                does="User-provided package.",
                breaks="Review before removing.",
                source=f"list:{path.name}",
            )
        )
    return entries


def load_uad_list(path: Path, max_tier: str = "safe") -> Dict[str, PackageEntry]:
    """Load an external Universal Android Debloater (`uad_lists.json`) file."""
    if not path.is_file():
        raise FileNotFoundError(f"UAD list file not found: {path}")

    with path.open("r", encoding="utf-8") as handle:
        raw = json.load(handle)

    uad_tier_map = {
        "recommended": "safe",
        "advanced": "recommended",
        "expert": "advanced",
    }
    allowed_tiers = tiers_up_to(max_tier)
    entries: Dict[str, PackageEntry] = {}

    for pkg_id, meta in raw.items():
        if not isinstance(meta, dict):
            continue
        removal = str(meta.get("removal", "")).strip().lower()
        mapped_tier = uad_tier_map.get(removal)
        if not mapped_tier or mapped_tier not in allowed_tiers:
            continue
        try:
            validated_id = validate_package_name(pkg_id)
        except ValueError:
            continue
        desc = str(meta.get("description", "")).strip() or "Community-documented package."
        category = str(meta.get("list", "UAD")).strip() or "UAD"
        entries[validated_id] = PackageEntry(
            id=validated_id,
            name=validated_id,
            category=category,
            tier=mapped_tier,
            does=desc.splitlines()[0],
            breaks=desc,
            source=f"uad:{path.name}",
        )
    return entries


def entries_from_package_ids(package_ids: Iterable[str]) -> List[PackageEntry]:
    """Create `PackageEntry` records for explicit CLI `--packages` arguments."""
    result: List[PackageEntry] = []
    for raw_id in package_ids:
        pkg_id = validate_package_name(raw_id)
        result.append(
            PackageEntry(
                id=pkg_id,
                name=pkg_id,
                category="Explicit",
                tier="recommended",
                does="Explicitly specified by user.",
                breaks="Review before removing.",
                source="cli:explicit",
            )
        )
    return result
