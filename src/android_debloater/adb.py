"""Safe ADB (Android Debug Bridge) wrapper and device diagnostics collector."""

from dataclasses import dataclass
import shutil
import subprocess
from typing import Dict, List, Optional, Sequence, Set, Tuple

from .safety import validate_hostname, validate_package_name


class AdbError(RuntimeError):
    """Raised when ADB is missing, unreachable, or returns an unexpected error."""


@dataclass(frozen=True)
class ConnectedDevice:
    """Represents one row from `adb devices -l`."""

    serial: str
    state: str
    details: str = ""


class AdbClient:
    """Thin, validated wrapper around the `adb` CLI binary."""

    def __init__(self, serial: Optional[str] = None, adb_path: Optional[str] = None) -> None:
        self.adb_path = adb_path or shutil.which("adb")
        if not self.adb_path:
            raise AdbError(
                "ADB binary not found in PATH. Install Android Platform Tools first "
                "(macOS: `brew install --cask android-platform-tools`, "
                "Ubuntu/Debian: `sudo apt install android-tools-adb`, "
                "Windows: `winget install Google.PlatformTools`)."
            )
        self.serial = serial

    def _run(self, args: Sequence[str], check: bool = False) -> Tuple[int, str, str]:
        cmd: List[str] = [self.adb_path]
        if self.serial:
            cmd.extend(["-s", self.serial])
        cmd.extend(args)
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        stdout = proc.stdout.strip()
        stderr = proc.stderr.strip()
        if check and proc.returncode != 0:
            detail = stderr or stdout or f"exit code {proc.returncode}"
            raise AdbError(f"ADB command failed ({' '.join(cmd)}): {detail}")
        return proc.returncode, stdout, stderr

    def version(self) -> str:
        """Return installed ADB version string."""
        proc = subprocess.run(
            [self.adb_path, "version"], capture_output=True, text=True, check=False
        )
        if proc.returncode != 0:
            raise AdbError(proc.stderr.strip() or "Failed to query adb version")
        return proc.stdout.strip().splitlines()[0]

    def list_devices(self) -> List[ConnectedDevice]:
        """List all devices reported by `adb devices -l`."""
        proc = subprocess.run(
            [self.adb_path, "devices", "-l"], capture_output=True, text=True, check=False
        )
        if proc.returncode != 0:
            raise AdbError(proc.stderr.strip() or "Failed to run `adb devices -l`")

        devices: List[ConnectedDevice] = []
        for line in proc.stdout.splitlines()[1:]:
            stripped = line.strip()
            if not stripped:
                continue
            parts = stripped.split(None, 2)
            if len(parts) < 2:
                continue
            serial, state = parts[0], parts[1]
            details = parts[2] if len(parts) > 2 else ""
            devices.append(ConnectedDevice(serial=serial, state=state, details=details))
        return devices

    def ensure_device(self) -> str:
        """Resolve and verify an authorized connected device serial."""
        devices = self.list_devices()
        if self.serial:
            matching = [d for d in devices if d.serial == self.serial]
            if not matching:
                raise AdbError(
                    f"Target device {self.serial!r} not found. Connected: "
                    f"{[d.serial for d in devices] or 'none'}"
                )
            if matching[0].state != "device":
                raise AdbError(
                    f"Target device {self.serial!r} is in state {matching[0].state!r}. "
                    "Accept the USB debugging prompt on your phone screen."
                )
            return self.serial

        ready = [d for d in devices if d.state == "device"]
        if not ready:
            unauthorized = [d for d in devices if d.state == "unauthorized"]
            if unauthorized:
                raise AdbError(
                    f"Device {unauthorized[0].serial} is unauthorized. "
                    "Unlock your phone and tap Allow on the 'Allow USB debugging?' dialog."
                )
            offline = [d for d in devices if d.state == "offline"]
            if offline:
                raise AdbError(
                    f"Device {offline[0].serial} is offline. Reconnect USB or restart ADB "
                    "(`adb kill-server && adb start-server`)."
                )
            raise AdbError(
                "No Android devices detected. Enable USB Debugging in Developer Options "
                "and connect your device via USB or `adb connect`."
            )
        if len(ready) > 1:
            serials = ", ".join(d.serial for d in ready)
            raise AdbError(
                f"Multiple authorized devices connected ({serials}). "
                "Pass `--serial <SERIAL>` to target one device."
            )
        self.serial = ready[0].serial
        return self.serial

    def shell(self, *args: str, check: bool = False) -> str:
        """Execute an `adb shell` command and return stdout."""
        _, stdout, _ = self._run(["shell", *args], check=check)
        return stdout

    def get_prop(self, prop: str) -> str:
        """Read an Android system property via `getprop`."""
        return self.shell("getprop", prop).strip()

    def get_device_profile(self) -> Dict[str, str]:
        """Collect brand, model, codename, Android release, SDK, and SoC metadata."""
        serial = self.ensure_device()
        market_name = (
            self.get_prop("ro.product.marketname")
            or self.get_prop("ro.vendor.oplus.market.name")
            or self.get_prop("ro.config.marketing_name")
        )
        return {
            "serial": serial,
            "brand": self.get_prop("ro.product.brand"),
            "manufacturer": self.get_prop("ro.product.manufacturer"),
            "model": self.get_prop("ro.product.model"),
            "market_name": market_name,
            "codename": self.get_prop("ro.product.device"),
            "android_version": self.get_prop("ro.build.version.release"),
            "sdk": self.get_prop("ro.build.version.sdk"),
            "build_id": self.get_prop("ro.build.display.id"),
            "soc": self.get_prop("ro.soc.model") or self.get_prop("ro.hardware"),
        }

    def list_packages(self, flag: Optional[str] = None) -> List[str]:
        """Return package IDs from `pm list packages [flag]`."""
        cmd = ["pm", "list", "packages"]
        if flag:
            cmd.append(flag)
        output = self.shell(*cmd)
        packages: List[str] = []
        for line in output.splitlines():
            line = line.strip()
            if line.startswith("package:"):
                packages.append(line[len("package:"):].strip())
        return sorted(set(packages))

    def list_detailed_packages(self) -> List[str]:
        """Return raw lines from `pm list packages -f -u` for full backup records."""
        output = self.shell("pm", "list", "packages", "-f", "-u")
        return [line.strip() for line in output.splitlines() if line.strip()]

    def get_ram_stats(self) -> Dict[str, object]:
        """Read `/proc/meminfo` and `dumpsys meminfo` memory summary."""
        meminfo_raw = self.shell("cat", "/proc/meminfo")
        mem_kb: Dict[str, int] = {}
        mem_text: Dict[str, str] = {}
        for line in meminfo_raw.splitlines():
            if ":" not in line:
                continue
            key, val = line.split(":", 1)
            key = key.strip()
            val = val.strip()
            mem_text[key] = val
            parts = val.split()
            if parts and parts[0].isdigit():
                mem_kb[key] = int(parts[0])

        dumpsys_raw = self.shell("dumpsys", "meminfo")
        summary_lines = [
            line.strip()
            for line in dumpsys_raw.splitlines()
            if any(tag in line for tag in ("Total RAM:", "Free RAM:", "Used RAM:", "ZRAM:"))
        ]
        return {
            "total": mem_text.get("MemTotal", "N/A"),
            "free": mem_text.get("MemFree", "N/A"),
            "available": mem_text.get("MemAvailable", "N/A"),
            "cached": mem_text.get("Cached", "N/A"),
            "total_kb": mem_kb.get("MemTotal"),
            "free_kb": mem_kb.get("MemFree"),
            "available_kb": mem_kb.get("MemAvailable"),
            "cached_kb": mem_kb.get("Cached"),
            "dumpsys_summary": "\n".join(summary_lines),
        }

    def get_storage_stats(self) -> str:
        """Read `df -h` storage usage for user data partitions."""
        return self.shell("df", "-h", "/data", "/storage/emulated")

    def get_running_apps(self, installed_packages: Set[str]) -> List[str]:
        """Identify currently running package processes on the device."""
        ps_out = self.shell("ps", "-A", "-o", "USER,PID,NAME")
        if not ps_out:
            ps_out = self.shell("ps", "-ef")
        running: Set[str] = set()
        for line in ps_out.splitlines():
            parts = line.split()
            if len(parts) < 3:
                continue
            proc_name = parts[-1]
            base_pkg = proc_name.split(":", 1)[0]
            if base_pkg in installed_packages:
                running.add(base_pkg)
        return sorted(running)

    def get_permission_grants(self, installed_packages: Set[str]) -> Dict[str, List[str]]:
        """Query AppOps for apps holding sensitive location/mic/camera/contacts grants."""
        op_groups = {
            "location": (
                "FINE_LOCATION",
                "COARSE_LOCATION",
                "MONITOR_LOCATION",
                "MONITOR_HIGH_POWER_LOCATION",
            ),
            "microphone": ("RECORD_AUDIO",),
            "camera": ("CAMERA",),
            "contacts": ("READ_CONTACTS", "WRITE_CONTACTS"),
        }
        grants: Dict[str, Set[str]] = {group: set() for group in op_groups}
        for group, ops in op_groups.items():
            for op in ops:
                out = self.shell("cmd", "appops", "query-op", "--user", "0", op, "allow")
                for line in out.splitlines():
                    pkg = line.strip()
                    if pkg in installed_packages:
                        grants[group].add(pkg)
        return {group: sorted(pkgs) for group, pkgs in grants.items()}

    def get_system_tweaks(self) -> Dict[str, str]:
        """Read animation scales and Private DNS settings."""
        return {
            "window_animation_scale": self.shell(
                "settings", "get", "global", "window_animation_scale"
            ),
            "transition_animation_scale": self.shell(
                "settings", "get", "global", "transition_animation_scale"
            ),
            "animator_duration_scale": self.shell(
                "settings", "get", "global", "animator_duration_scale"
            ),
            "private_dns_mode": self.shell(
                "settings", "get", "global", "private_dns_mode"
            ),
            "private_dns_specifier": self.shell(
                "settings", "get", "global", "private_dns_specifier"
            ),
        }

    def collect_scan(self) -> Dict[str, object]:
        """Collect a complete baseline/after snapshot of the connected device."""
        profile = self.get_device_profile()
        all_pkgs = self.list_packages()
        sys_pkgs = self.list_packages("-s")
        third_pkgs = self.list_packages("-3")
        disabled_pkgs = self.list_packages("-d")
        enabled_pkgs = self.list_packages("-e")
        detailed_pkgs = self.list_detailed_packages()
        pkg_set = set(all_pkgs)

        running = self.get_running_apps(pkg_set)
        permissions = self.get_permission_grants(pkg_set)

        return {
            "device": profile,
            "ram": self.get_ram_stats(),
            "storage": self.get_storage_stats(),
            "package_counts": {
                "total": len(all_pkgs),
                "system": len(sys_pkgs),
                "third_party": len(third_pkgs),
                "disabled": len(disabled_pkgs),
                "enabled": len(enabled_pkgs),
            },
            "running_apps_count": len(running),
            "running_apps": running,
            "permission_counts": {k: len(v) for k, v in permissions.items()},
            "permissions": permissions,
            "tweaks": self.get_system_tweaks(),
            "all_packages": all_pkgs,
            "system_packages": sys_pkgs,
            "third_party_packages": third_pkgs,
            "disabled_packages": disabled_pkgs,
            "enabled_packages": enabled_pkgs,
            "detailed_packages": detailed_pkgs,
        }

    def uninstall_package(self, package_id: str, purge_data: bool = False) -> Tuple[bool, str]:
        """Uninstall a package for user 0 (`pm uninstall [-k] --user 0`)."""
        pkg = validate_package_name(package_id)
        cmd = ["pm", "uninstall"]
        if not purge_data:
            cmd.append("-k")
        cmd.extend(["--user", "0", pkg])
        out = self.shell(*cmd)
        return ("Success" in out), out

    def disable_package(self, package_id: str) -> Tuple[bool, str]:
        """Disable a package for user 0 (`pm disable-user --user 0`)."""
        pkg = validate_package_name(package_id)
        out = self.shell("pm", "disable-user", "--user", "0", pkg)
        lower = out.lower()
        ok = ("disabled" in lower) or ("new state" in lower)
        return ok, out

    def restore_package(self, package_id: str) -> Tuple[bool, str]:
        """Restore an uninstalled or disabled package for user 0."""
        pkg = validate_package_name(package_id)
        install_out = self.shell("cmd", "package", "install-existing", pkg)
        enable_out = self.shell("pm", "enable", pkg)
        combined = f"install-existing: {install_out} | enable: {enable_out}".strip()
        lower = combined.lower()
        ok = (
            "installed for user" in lower
            or "success" in lower
            or "new state: enabled" in lower
            or "enabled" in enable_out.lower()
        )
        return ok, combined

    def set_animation_scales(self, scale: float) -> Dict[str, str]:
        """Set global window, transition, and animator duration scales."""
        if scale < 0 or scale > 10:
            raise ValueError("Animation scale must be between 0.0 and 10.0")
        value = f"{scale:g}"
        for key in (
            "window_animation_scale",
            "transition_animation_scale",
            "animator_duration_scale",
        ):
            self.shell("settings", "put", "global", key, value, check=True)
        return self.get_system_tweaks()

    def set_private_dns(self, hostname: str) -> Dict[str, str]:
        """Enable Android Private DNS (DNS-over-TLS) with the specified hostname."""
        host = validate_hostname(hostname)
        self.shell("settings", "put", "global", "private_dns_mode", "hostname", check=True)
        self.shell("settings", "put", "global", "private_dns_specifier", host, check=True)
        return self.get_system_tweaks()

    def reset_private_dns(self) -> Dict[str, str]:
        """Reset Private DNS back to automatic (`opportunistic`)."""
        self.shell("settings", "put", "global", "private_dns_mode", "opportunistic", check=True)
        return self.get_system_tweaks()
