"""Debloat planning, backup/restore script generation, execution, and benchmarking."""

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .adb import AdbClient
from .catalog import PackageEntry
from .safety import check_protection, validate_package_name


@dataclass(frozen=True)
class PlannedAction:
    """One package evaluated against the device state and safety rules."""

    id: str
    name: str
    category: str
    tier: str
    does: str
    breaks: str
    source: str
    installed: bool
    already_disabled: bool
    protected: bool
    protection_reason: Optional[str]
    selected: bool


def timestamp_slug() -> str:
    """Return a filesystem-safe UTC timestamp string."""
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def safe_slug(text: str) -> str:
    """Sanitize device model/brand names for filenames."""
    cleaned = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in text.strip())
    return cleaned.strip("_") or "device"


def build_debloat_plan(
    scan_data: Dict[str, object],
    candidates: Sequence[PackageEntry],
    include_disabled: bool = False,
    allow_protected: bool = False,
) -> Dict[str, object]:
    """Match candidate packages against a device scan and safety rules."""
    installed_set = set(scan_data.get("all_packages", []))  # type: ignore[arg-type]
    disabled_set = set(scan_data.get("disabled_packages", []))  # type: ignore[arg-type]

    actions: List[PlannedAction] = []
    seen: set = set()
    for entry in candidates:
        if entry.id in seen:
            continue
        seen.add(entry.id)

        is_installed = entry.id in installed_set
        is_disabled = entry.id in disabled_set
        is_protected, reason = check_protection(entry.id)

        should_select = (
            is_installed
            and (include_disabled or not is_disabled)
            and (allow_protected or not is_protected)
        )
        actions.append(
            PlannedAction(
                id=entry.id,
                name=entry.name,
                category=entry.category,
                tier=entry.tier,
                does=entry.does,
                breaks=entry.breaks,
                source=entry.source,
                installed=is_installed,
                already_disabled=is_disabled,
                protected=is_protected,
                protection_reason=reason,
                selected=should_select,
            )
        )

    selected = [a for a in actions if a.selected]
    blocked = [a for a in actions if a.installed and a.protected and not allow_protected]
    already_disabled = [a for a in actions if a.installed and a.already_disabled]

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "device": scan_data.get("device", {}),
        "summary": {
            "candidates_checked": len(actions),
            "selected_count": len(selected),
            "blocked_protected_count": len(blocked),
            "already_disabled_count": len(already_disabled),
            "not_installed_count": sum(1 for a in actions if not a.installed),
        },
        "actions": [asdict(a) for a in actions],
    }


def render_plan_markdown(plan: Dict[str, object]) -> str:
    """Format a human-readable Markdown summary of a debloat plan."""
    device = plan.get("device", {})
    summary = plan.get("summary", {})
    actions = plan.get("actions", [])
    selected = [a for a in actions if a.get("selected")]  # type: ignore[union-attr]
    blocked = [
        a for a in actions if a.get("installed") and a.get("protected")  # type: ignore[union-attr]
    ]

    lines: List[str] = [
        "# Android Debloat Plan",
        "",
        f"- **Generated (UTC)**: `{plan.get('generated_at')}`",
        f"- **Device**: `{device.get('brand', '')} {device.get('model', '')}` "
        f"(Android `{device.get('android_version', '')}`)",
        f"- **Selected for removal/disable**: `{summary.get('selected_count', 0)}`",
        f"- **Blocked by safety guardrails**: `{summary.get('blocked_protected_count', 0)}`",
        f"- **Already disabled**: `{summary.get('already_disabled_count', 0)}`",
        "",
        "## Selected Packages",
        "",
    ]

    if not selected:
        lines.append("_No matching active packages found on this device._")
    else:
        lines.append("| Package | Name | Category | Tier | What It Does | Potential Impact |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for item in selected:
            lines.append(
                f"| `{item['id']}` | {item['name']} | {item['category']} | "
                f"`{item['tier']}` | {item['does']} | {item['breaks']} |"
            )

    if blocked:
        lines.extend(["", "## Blocked by Safety Rules", ""])
        for item in blocked:
            lines.append(f"- `{item['id']}` — {item.get('protection_reason')}")

    lines.append("")
    return "\n".join(lines)


def write_scan_artifacts(scan_data: Dict[str, object], out_dir: Path) -> Tuple[Path, Path]:
    """Write scan JSON and raw package list backup to `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    device = scan_data.get("device", {})
    slug = safe_slug(f"{device.get('brand', 'android')}_{device.get('model', 'device')}")
    stamp = timestamp_slug()

    scan_path = out_dir / f"scan_{slug}_{stamp}.json"
    pkg_backup_path = out_dir / f"packages_{slug}_{stamp}.txt"

    scan_path.write_text(json.dumps(scan_data, indent=2) + "\n", encoding="utf-8")
    detailed = scan_data.get("detailed_packages") or [
        f"package:{pkg}" for pkg in scan_data.get("all_packages", [])  # type: ignore[union-attr]
    ]
    pkg_backup_path.write_text("\n".join(detailed) + "\n", encoding="utf-8")
    return scan_path, pkg_backup_path


def write_restore_script(
    packages: Iterable[str],
    out_path: Path,
    serial: Optional[str] = None,
) -> Path:
    """Create an executable bash script that restores every listed package."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    validated = [validate_package_name(pkg) for pkg in packages]
    adb_prefix = f'adb -s "{serial}"' if serial else "adb"

    lines = [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        "",
        "# Auto-generated restore script by android-debloater",
        f'ADB_CMD=({adb_prefix})',
        "",
        'echo "[*] Restoring packages for user 0..."',
    ]
    for pkg in validated:
        lines.append(f'echo "  -> {pkg}"')
        lines.append(f'"${{ADB_CMD[@]}}" shell cmd package install-existing "{pkg}" || true')
        lines.append(f'"${{ADB_CMD[@]}}" shell pm enable "{pkg}" || true')
    lines.append('echo "[+] Restore pass complete."')
    lines.append("")

    out_path.write_text("\n".join(lines), encoding="utf-8")
    out_path.chmod(0o755)
    return out_path


def execute_plan(
    client: AdbClient,
    packages: Sequence[str],
    disable_only: bool = False,
    fallback_disable: bool = True,
    purge_data: bool = False,
    dry_run: bool = False,
) -> List[Dict[str, str]]:
    """Apply uninstall/disable actions for each validated package."""
    results: List[Dict[str, str]] = []
    for raw_pkg in packages:
        pkg = validate_package_name(raw_pkg)
        if dry_run:
            action = "disable-user" if disable_only else "uninstall"
            results.append(
                {"id": pkg, "status": "dry_run", "method": action, "output": "Not executed"}
            )
            continue

        if disable_only:
            ok, out = client.disable_package(pkg)
            results.append(
                {
                    "id": pkg,
                    "status": "disabled" if ok else "failed",
                    "method": "pm disable-user",
                    "output": out,
                }
            )
            continue

        ok, out = client.uninstall_package(pkg, purge_data=purge_data)
        if ok:
            results.append(
                {
                    "id": pkg,
                    "status": "uninstalled",
                    "method": "pm uninstall",
                    "output": out,
                }
            )
            continue

        if fallback_disable:
            ok_dis, out_dis = client.disable_package(pkg)
            if ok_dis:
                results.append(
                    {
                        "id": pkg,
                        "status": "disabled_fallback",
                        "method": "pm disable-user",
                        "output": out_dis,
                    }
                )
                continue
            results.append(
                {
                    "id": pkg,
                    "status": "failed",
                    "method": "pm uninstall + disable-user",
                    "output": f"uninstall: {out} | disable: {out_dis}",
                }
            )
        else:
            results.append(
                {"id": pkg, "status": "failed", "method": "pm uninstall", "output": out}
            )
    return results


def compare_scans(before: Dict[str, object], after: Dict[str, object]) -> Dict[str, object]:
    """Compute RAM, running app, package, and permission deltas between two scans."""
    before_pkgs = before.get("package_counts", {})
    after_pkgs = after.get("package_counts", {})
    before_ram = before.get("ram", {})
    after_ram = after.get("ram", {})
    before_perms = before.get("permission_counts", {})
    after_perms = after.get("permission_counts", {})

    def _delta(a: Optional[int], b: Optional[int]) -> Optional[int]:
        if isinstance(a, int) and isinstance(b, int):
            return b - a
        return None

    before_all = set(before.get("all_packages", []))  # type: ignore[arg-type]
    after_all = set(after.get("all_packages", []))  # type: ignore[arg-type]
    removed_pkgs = sorted(before_all - after_all)

    before_dis = set(before.get("disabled_packages", []))  # type: ignore[arg-type]
    after_dis = set(after.get("disabled_packages", []))  # type: ignore[arg-type]
    newly_disabled = sorted(after_dis - before_dis)

    return {
        "device": after.get("device") or before.get("device") or {},
        "ram": {
            "before_available_kb": before_ram.get("available_kb"),
            "after_available_kb": after_ram.get("available_kb"),
            "available_delta_kb": _delta(
                before_ram.get("available_kb"), after_ram.get("available_kb")
            ),
            "before_free_kb": before_ram.get("free_kb"),
            "after_free_kb": after_ram.get("free_kb"),
        },
        "packages": {
            "before_total": before_pkgs.get("total", 0),
            "after_total": after_pkgs.get("total", 0),
            "delta_total": _delta(before_pkgs.get("total"), after_pkgs.get("total")),
            "before_enabled": before_pkgs.get("enabled", 0),
            "after_enabled": after_pkgs.get("enabled", 0),
            "before_disabled": before_pkgs.get("disabled", 0),
            "after_disabled": after_pkgs.get("disabled", 0),
            "removed_count": len(removed_pkgs),
            "newly_disabled_count": len(newly_disabled),
            "removed_packages": removed_pkgs,
            "newly_disabled_packages": newly_disabled,
        },
        "running_apps": {
            "before": before.get("running_apps_count", 0),
            "after": after.get("running_apps_count", 0),
            "delta": _delta(
                before.get("running_apps_count"), after.get("running_apps_count")
            ),
        },
        "permissions": {
            k: {
                "before": before_perms.get(k, 0),
                "after": after_perms.get(k, 0),
                "delta": _delta(before_perms.get(k), after_perms.get(k)),
            }
            for k in ("location", "microphone", "camera", "contacts")
        },
    }
