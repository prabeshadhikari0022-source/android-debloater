#!/usr/bin/env bash
set -euo pipefail

# Wrapper & pure-Bash debloat helper (compatible with macOS Bash 3.2 and Linux Bash)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

SERIAL=""
PRESET=""
TIER="safe"
LIST_FILE=""
RESTORE_TARGET=""
RESTORE_PKG=""
DO_BACKUP=0
DRY_RUN=0
DISABLE_ONLY=0
YES=0

usage() {
  cat <<'EOF'
Usage: debloat.sh [OPTIONS]

Options:
  -s, --serial SERIAL     Target ADB device serial or IP:PORT
  --backup                Create a full package backup and exit
  --preset NAME           Run Python CLI with preset (e.g. auto, samsung, xiaomi)
  --tier TIER             Safety tier: safe | recommended | advanced (default: safe)
  --list FILE             Pure-Bash mode: debloat packages listed in FILE (1 per line)
  --restore FILE          Run a restore_*.sh script or restore package IDs in FILE
  --restore-pkg PKG       Restore a single package ID immediately
  --disable-only          Use `pm disable-user --user 0` instead of `pm uninstall`
  --dry-run               Preview actions without modifying the device
  -y, --yes               Skip interactive confirmation
  -h, --help              Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -s|--serial)
      SERIAL="${2:-}"
      shift 2
      ;;
    --backup)
      DO_BACKUP=1
      shift
      ;;
    --preset)
      PRESET="${2:-}"
      shift 2
      ;;
    --tier)
      TIER="${2:-safe}"
      shift 2
      ;;
    --list)
      LIST_FILE="${2:-}"
      shift 2
      ;;
    --restore)
      RESTORE_TARGET="${2:-}"
      shift 2
      ;;
    --restore-pkg)
      RESTORE_PKG="${2:-}"
      shift 2
      ;;
    --disable-only)
      DISABLE_ONLY=1
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    -y|--yes)
      YES=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if ! command -v adb >/dev/null 2>&1; then
  echo "Error: adb not found in PATH." >&2
  exit 1
fi

ADB_CMD=(adb)
if [[ -n "$SERIAL" ]]; then
  ADB_CMD+=(-s "$SERIAL")
fi

is_valid_pkg() {
  [[ "$1" =~ ^[A-Za-z0-9_]+(\.[A-Za-z0-9_]+)+$ ]]
}

is_protected_pkg() {
  case "$1" in
    android|com.android.systemui|com.android.settings|com.android.phone|\
    com.android.server.telecom|com.android.providers.telephony|\
    com.android.providers.settings|com.android.packageinstaller|\
    com.google.android.packageinstaller|com.android.permissioncontroller|\
    com.google.android.permissioncontroller|com.android.vending|\
    com.google.android.gms|com.google.android.gsf|com.android.webview|\
    com.google.android.webview|com.android.wifi|com.android.bluetooth|\
    com.miui.securitycenter|com.xiaomi.finddevice|com.miui.home|\
    com.sec.android.app.launcher|com.oplus.launcher|com.bbk.launcher2)
      return 0
      ;;
    *)
      return 1
      ;;
  esac
}

if [[ "$DO_BACKUP" -eq 1 ]]; then
  if [[ -n "$SERIAL" ]]; then
    exec "${SCRIPT_DIR}/backup_and_restore.sh" -s "$SERIAL"
  else
    exec "${SCRIPT_DIR}/backup_and_restore.sh"
  fi
fi

if [[ -n "$RESTORE_PKG" ]]; then
  if ! is_valid_pkg "$RESTORE_PKG"; then
    echo "Error: Invalid package ID: $RESTORE_PKG" >&2
    exit 1
  fi
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[DRY RUN] Would restore: $RESTORE_PKG"
    exit 0
  fi
  echo "[*] Restoring $RESTORE_PKG..."
  "${ADB_CMD[@]}" shell cmd package install-existing "$RESTORE_PKG" || true
  "${ADB_CMD[@]}" shell pm enable "$RESTORE_PKG" || true
  exit 0
fi

if [[ -n "$RESTORE_TARGET" ]]; then
  if [[ ! -f "$RESTORE_TARGET" ]]; then
    echo "Error: File not found: $RESTORE_TARGET" >&2
    exit 1
  fi
  if [[ "$RESTORE_TARGET" == *.sh ]]; then
    if [[ "$DRY_RUN" -eq 1 ]]; then
      echo "[DRY RUN] Would execute restore script: $RESTORE_TARGET"
      exit 0
    fi
    exec bash "$RESTORE_TARGET"
  fi
  while IFS= read -r line; do
    pkg="${line%%#*}"
    pkg="$(printf '%s' "$pkg" | tr -d ' \t\r')"
    [[ -z "$pkg" ]] && continue
    is_valid_pkg "$pkg" || { echo "Skipping invalid ID: $pkg" >&2; continue; }
    if [[ "$DRY_RUN" -eq 1 ]]; then
      echo "[DRY RUN] Would restore: $pkg"
    else
      echo "[*] Restoring $pkg..."
      "${ADB_CMD[@]}" shell cmd package install-existing "$pkg" || true
      "${ADB_CMD[@]}" shell pm enable "$pkg" || true
    fi
  done < "$RESTORE_TARGET"
  exit 0
fi

if [[ -n "$PRESET" ]]; then
  if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 is required for --preset mode. Use --list FILE for pure Bash mode." >&2
    exit 1
  fi
  PY_ARGS=(-m android_debloater apply --preset "$PRESET" --tier "$TIER")
  [[ -n "$SERIAL" ]] && PY_ARGS+=(-s "$SERIAL")
  [[ "$DRY_RUN" -eq 1 ]] && PY_ARGS+=(--dry-run)
  [[ "$DISABLE_ONLY" -eq 1 ]] && PY_ARGS+=(--disable-only)
  [[ "$YES" -eq 1 ]] && PY_ARGS+=(--yes)
  PYTHONPATH="${REPO_ROOT}/src" exec python3 "${PY_ARGS[@]}"
fi

if [[ -n "$LIST_FILE" ]]; then
  if [[ ! -f "$LIST_FILE" ]]; then
    echo "Error: List file not found: $LIST_FILE" >&2
    exit 1
  fi

  PACKAGES=()
  while IFS= read -r raw_line; do
    pkg="${raw_line%%#*}"
    pkg="$(printf '%s' "$pkg" | tr -d ' \t\r')"
    pkg="${pkg#package:}"
    [[ -z "$pkg" ]] && continue
    if ! is_valid_pkg "$pkg"; then
      echo "[WARN] Skipping invalid package ID: $pkg" >&2
      continue
    fi
    if is_protected_pkg "$pkg"; then
      echo "[SKIP protected] $pkg"
      continue
    fi
    PACKAGES+=("$pkg")
  done < "$LIST_FILE"

  if [[ "${#PACKAGES[@]}" -eq 0 ]]; then
    echo "No eligible packages found in $LIST_FILE."
    exit 0
  fi

  echo "Target packages (${#PACKAGES[@]}):"
  for p in "${PACKAGES[@]}"; do
    echo "  - $p"
  done

  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[DRY RUN] No changes made."
    exit 0
  fi

  if [[ "$YES" -ne 1 ]]; then
    printf "Proceed? A full backup will be created first [y/N]: "
    read -r reply
    case "$reply" in
      y|Y|yes|YES) ;;
      *) echo "Aborted."; exit 1 ;;
    esac
  fi

  if [[ -n "$SERIAL" ]]; then
    "${SCRIPT_DIR}/backup_and_restore.sh" -s "$SERIAL"
  else
    "${SCRIPT_DIR}/backup_and_restore.sh"
  fi

  for p in "${PACKAGES[@]}"; do
    if [[ "$DISABLE_ONLY" -eq 1 ]]; then
      echo "[*] Disabling $p..."
      "${ADB_CMD[@]}" shell pm disable-user --user 0 "$p" || true
    else
      echo "[*] Uninstalling $p for user 0..."
      OUT="$("${ADB_CMD[@]}" shell pm uninstall -k --user 0 "$p" 2>&1 || true)"
      if printf '%s' "$OUT" | grep -q "Success"; then
        echo "  [uninstalled] $p"
      else
        echo "  [fallback disable] $p ($OUT)"
        "${ADB_CMD[@]}" shell pm disable-user --user 0 "$p" || true
      fi
    fi
  done
  exit 0
fi

usage
exit 1
