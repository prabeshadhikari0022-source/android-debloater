# android-debloater

Safe, reversible, non-root Android debloating toolkit powered by **ADB (Android Debug Bridge)**.

Remove preinstalled OEM bloatware, lockscreen ad engines, carrier installers, and background telemetry daemons—**without unlocking your bootloader, rooting, or tripping warranty checks**—while automatically creating full backups and one-command restore scripts.

---

## Key Features

- **100% Reversible & Non-Root**: Uses `adb shell pm uninstall -k --user 0` (with optional `pm disable-user --user 0` fallback) so system APKs remain intact on `/system` and can be restored anytime with `cmd package install-existing`.
- **Hard-Coded Safety Guardrails**: Blocks accidental removal of telephony, dialer, SMS, Wi-Fi, Bluetooth, SystemUI, launcher, Settings, keyboard, Camera, WebView, and Google Play Services packages.
- **Multi-OEM Curated Presets**: Ready-to-use JSON presets with plain-English **what it does** and **what breaks** explanations for:
  - **Common / Meta / Partner Bloat** (`common`)
  - **Google Ads / Telemetry / Optional Apps** (`google`)
  - **Samsung One UI** (`samsung`)
  - **Xiaomi / Redmi / POCO (MIUI & HyperOS)** (`xiaomi`)
  - **OPPO / OnePlus / Realme (ColorOS, OxygenOS, Realme UI)** (`oppo_oneplus_realme`)
  - **Vivo / iQOO (Funtouch OS & OriginOS)** (`vivo`)
  - **Motorola** (`motorola`)
  - **Carriers & Ad Installers** (`carriers_partners`)
- **Automatic Pre-Flight Backup & Restore Script**: Every `apply` run snapshots all installed packages and writes an executable `restore_<timestamp>.sh` script **before** touching a single package.
- **Before/After Benchmarking**: Measure free RAM, running background apps, package counts, and sensitive AppOps permissions (`location`, `microphone`, `camera`, `contacts`) before and after debloating.
- **Optional External UAD-ng Support**: Cross-reference thousands of community-documented packages by passing `--uad-list path/to/uad_lists.json`.
- **Zero Python Dependencies**: Pure Python 3.9+ standard library CLI, plus standalone **Bash** (`scripts/debloat.sh`) and **Windows PowerShell** (`scripts/debloat.ps1`) scripts.

---

## Safety Tiers Explained

| Tier | Description | Recommendation |
| :--- | :--- | :--- |
| `safe` | Ad daemons, telemetry/crash loggers, lockscreen ad magazines, factory shims, carrier auto-installers. | Safe for virtually every user. |
| `recommended` | Everything in `safe` **plus** duplicate OEM browsers/music/video players/app stores and preinstalled partner apps (Facebook, Netflix, etc.). | Great default if you use Play Store / Google apps. |
| `advanced` | Features some users rely on (Android Auto, Google Search/Assistant, Samsung Pay/Galaxy Store, cloud sync, print spooler). | Review carefully before applying. |

> [!IMPORTANT]
> Core Android packages (calls, SMS, Wi-Fi, Bluetooth, Camera, Keyboard, Launcher, Settings, Play Services, Play Store, WebView) are protected by a hard safety blocklist in `src/android_debloater/safety.py` and will **never** be targeted by default.

---

## 1. Prerequisites & Setup

### Step 1: Install `adb` (Android Platform Tools)

- **macOS (Homebrew)**:
  ```bash
  brew install --cask android-platform-tools
  ```
- **Ubuntu / Debian**:
  ```bash
  sudo apt update && sudo apt install -y android-tools-adb
  ```
- **Arch Linux**:
  ```bash
  sudo pacman -S android-tools
  ```
- **Windows (winget)**:
  ```powershell
  winget install Google.PlatformTools
  ```
  Or download the official ZIP from [Android SDK Platform Tools](https://developer.android.com/tools/releases/platform-tools) and add it to your `PATH`.

Verify installation:
```bash
adb version
```

### Step 2: Enable USB Debugging on Your Phone

1. Open **Settings → About phone** (or **About device → Version**).
2. Tap **Build number** (or **MIUI/HyperOS version** on Xiaomi) **7 times** until you see *"You are now a developer!"*.
3. Open **Settings → System → Developer options** (or **Additional settings → Developer options**).
4. Enable **USB debugging**.
5. **Brand-specific extra toggles** (required on some phones; see [OEM Notes](docs/OEM_NOTES.md)):
   - **Xiaomi / Redmi / POCO**: Also enable **USB debugging (Security settings)** (requires temporary SIM + Mi Account sign-in on MIUI/HyperOS).
   - **OPPO / Realme / OnePlus**: Enable **Disable permission monitoring** at the bottom of Developer options if `pm uninstall` or `settings put` fails with `SecurityException`.
6. Plug your phone in via USB (use **File Transfer / MTP** mode if prompted) and tap **Allow** on the *"Allow USB debugging?"* prompt (check *Always allow from this computer*).

### Step 3: Verify Connection

```bash
python3 -m android_debloater doctor
```

Or directly via `adb`:
```bash
adb devices
```
You should see `<SERIAL>    device` (not `unauthorized` or `offline`).

---

## 2. Quickstart (Python CLI)

Clone the repository and run directly with Python 3.9+ (no `pip install` needed), or install in editable mode:

```bash
git clone https://github.com/prabeshadhikari0022-source/android-debloater.git
cd android-debloater

# Option A: Run directly with PYTHONPATH
PYTHONPATH=src python3 -m android_debloater --help

# Option B: Install CLI entrypoint locally
pip install -e .
android-debloater --help
```

### Typical Safe Workflow

```bash
# 1. Check ADB and connected device
PYTHONPATH=src python3 -m android_debloater doctor

# 2. Take a full BEFORE snapshot (RAM, packages, permissions, backup list)
PYTHONPATH=src python3 -m android_debloater scan

# 3. Preview what would be removed on your device (auto-detects OEM + safe tier)
PYTHONPATH=src python3 -m android_debloater plan --preset auto --tier safe

# 4. Dry-run first (prints exact adb commands without changing anything)
PYTHONPATH=src python3 -m android_debloater apply --preset auto --tier safe --dry-run

# 5. Apply safe debloat (creates automatic backup + restore script first, asks confirmation)
PYTHONPATH=src python3 -m android_debloater apply --preset auto --tier safe

# 6. Optional: Speed up UI animations (0.5x) and enable AdGuard Private DNS
PYTHONPATH=src python3 -m android_debloater tweak --animations 0.5 --private-dns dns.adguard-dns.com

# 7. Compare BEFORE scan against your live device
PYTHONPATH=src python3 -m android_debloater benchmark --before backups/scan_<device>_<timestamp>.json --live
```

---

## 3. Standalone Shell & PowerShell Scripts (No Python Required for Basic Usage)

### macOS / Linux (`scripts/debloat.sh`)

```bash
chmod +x scripts/*.sh

# Pure bash backup + auto-generated restore script
./scripts/backup_and_restore.sh

# Dry-run safe preset (uses Python CLI under the hood or --list packages.txt in pure bash)
./scripts/debloat.sh --preset auto --tier safe --dry-run

# Apply from a custom plain-text list (1 package ID per line) in pure bash
./scripts/debloat.sh --list my_packages.txt --dry-run
./scripts/debloat.sh --list my_packages.txt

# Restore a single package
./scripts/debloat.sh --restore-pkg com.heytap.pictorial
```

### Windows PowerShell (`scripts/debloat.ps1`)

```powershell
# Backup installed packages
.\scripts\debloat.ps1 -Action backup

# Dry-run safe preset
.\scripts\debloat.ps1 -Action debloat -Preset auto -Tier safe -DryRun

# Apply safe debloat
.\scripts\debloat.ps1 -Action debloat -Preset auto -Tier safe

# Restore a single package
.\scripts\debloat.ps1 -Action restore -Package com.miui.msa.global
```

---

## 4. Essential Raw ADB Commands Cheatsheet

For full command explanations, see [docs/COMMANDS.md](docs/COMMANDS.md).

```bash
# List connected devices
adb devices -l

# Export full backup of all packages (including APK paths and uninstalled-for-user-0)
adb shell pm list packages -f -u > backup_packages.txt

# Search for a package by keyword
adb shell pm list packages | grep -i facebook

# Uninstall a system/bloatware package for user 0 (keeps app data, 100% reversible)
adb shell pm uninstall -k --user 0 <package.name>

# Disable a stubborn package when uninstall fails
adb shell pm disable-user --user 0 <package.name>

# Restore an uninstalled system package for user 0
adb shell cmd package install-existing <package.name>

# Re-enable a disabled package
adb shell pm enable <package.name>

# Speed up UI animations (default is 1.0)
adb shell settings put global window_animation_scale 0.5
adb shell settings put global transition_animation_scale 0.5
adb shell settings put global animator_duration_scale 0.5

# Enable DNS-over-TLS ad blocking (Android 9+)
adb shell settings put global private_dns_mode hostname
adb shell settings put global private_dns_specifier dns.adguard-dns.com
```

---

## 5. Restoring Apps & Recovering From Mistakes

Every `apply` run creates a restore script in `backups/restore_<timestamp>.sh` and a JSON results file in `reports/results_<timestamp>.json`.

Restore everything from a run:
```bash
PYTHONPATH=src python3 -m android_debloater restore --from-results reports/results_<timestamp>.json
# or run the generated shell script directly:
bash backups/restore_<timestamp>.sh
```

Restore a single package manually:
```bash
PYTHONPATH=src python3 -m android_debloater restore --packages com.example.package
```

For recovery steps if a device fails to boot properly, read [docs/SAFETY_AND_RECOVERY.md](docs/SAFETY_AND_RECOVERY.md).

---

## 6. Project Structure

```text
android-debloater/
├── .github/workflows/ci.yml    # Automated tests & script validation
├── docs/
│   ├── COMMANDS.md             # Full ADB command reference
│   ├── OEM_NOTES.md            # Samsung, Xiaomi, OPPO/OnePlus/Realme, Vivo notes
│   └── SAFETY_AND_RECOVERY.md  # Non-root mechanics & recovery steps
├── presets/                    # Curated JSON package catalogs by OEM
│   ├── common.json
│   ├── google.json
│   ├── samsung.json
│   ├── xiaomi.json
│   ├── oppo_oneplus_realme.json
│   ├── vivo.json
│   ├── motorola.json
│   └── carriers_partners.json
├── scripts/
│   ├── backup_and_restore.sh   # Pure Bash backup & restore generator
│   ├── debloat.sh              # macOS/Linux CLI wrapper & text-list runner
│   └── debloat.ps1             # Windows PowerShell helper
├── src/android_debloater/      # Pure Python stdlib toolkit
│   ├── adb.py                  # Validated ADB client & device metrics
│   ├── catalog.py              # Preset & external UAD-ng list loader
│   ├── cli.py                  # Subcommand CLI (doctor, scan, plan, apply, ...)
│   ├── planner.py              # Package matching, plan output & restore generator
│   └── safety.py               # Hard-coded core Android protection rules
└── tests/                      # Unit tests (mocked ADB, offline CI-ready)
```

---

## Contributing & License

- Contributions welcome! Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a PR.
- Released under the [MIT License](LICENSE).
