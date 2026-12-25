#!/usr/bin/env bash
set -euo pipefail

# Pure Bash backup and restore script generator (Bash 3.2+ / macOS & Linux compatible)

SERIAL=""
OUT_DIR="backups"

usage() {
  cat <<'EOF'
Usage: backup_and_restore.sh [-s SERIAL] [-o OUT_DIR]

Exports a full package backup (`pm list packages -f -u`) and creates an
executable restore script for disabled/uninstalled user-0 packages.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -s|--serial)
      SERIAL="${2:-}"
      shift 2
      ;;
    -o|--out-dir)
      OUT_DIR="${2:-backups}"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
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

STATE="$("${ADB_CMD[@]}" get-state 2>/dev/null || true)"
if [[ "$STATE" != "device" ]]; then
  echo "Error: No ready ADB device found (state='$STATE'). Check 'adb devices'." >&2
  exit 1
fi

mkdir -p "$OUT_DIR"
STAMP="$(date -u +%Y%m%d_%H%M%S)"
BACKUP_FILE="${OUT_DIR}/packages_backup_${STAMP}.txt"
DISABLED_FILE="${OUT_DIR}/disabled_packages_${STAMP}.txt"
RESTORE_SCRIPT="${OUT_DIR}/restore_snapshot_${STAMP}.sh"

echo "[*] Saving full package list (-f -u) to ${BACKUP_FILE}..."
"${ADB_CMD[@]}" shell pm list packages -f -u | tr -d '\r' > "$BACKUP_FILE"

echo "[*] Saving currently disabled packages (-d) to ${DISABLED_FILE}..."
"${ADB_CMD[@]}" shell pm list packages -d | tr -d '\r' | sed 's/^package://' > "$DISABLED_FILE"

{
  echo "#!/usr/bin/env bash"
  echo "set -euo pipefail"
  echo ""
  echo "# Restore script generated on ${STAMP} UTC"
  if [[ -n "$SERIAL" ]]; then
    echo "ADB_CMD=(adb -s \"${SERIAL}\")"
  else
    echo "ADB_CMD=(adb)"
  fi
  echo ""
  echo 'if [[ $# -gt 0 ]]; then'
  echo '  for pkg in "$@"; do'
  echo '    echo "[*] Restoring $pkg..."'
  echo '    "${ADB_CMD[@]}" shell cmd package install-existing "$pkg" || true'
  echo '    "${ADB_CMD[@]}" shell pm enable "$pkg" || true'
  echo '  done'
  echo '  exit 0'
  echo 'fi'
  echo ""
  echo 'echo "[*] Re-enabling disabled packages from snapshot..."'
  while IFS= read -r pkg; do
    [[ -z "$pkg" ]] && continue
    echo "\"\${ADB_CMD[@]}\" shell pm enable \"${pkg}\" || true"
  done < "$DISABLED_FILE"
  echo 'echo "[+] Done. Pass package IDs as arguments to restore uninstalled packages too."'
} > "$RESTORE_SCRIPT"

chmod +x "$RESTORE_SCRIPT"

TOTAL_COUNT="$(wc -l < "$BACKUP_FILE" | tr -d ' ')"
DISABLED_COUNT="$(wc -l < "$DISABLED_FILE" | tr -d ' ')"
echo "[+] Backup complete: ${TOTAL_COUNT} package records, ${DISABLED_COUNT} disabled packages."
echo "[+] Restore script: ${RESTORE_SCRIPT}"
