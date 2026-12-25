# Contributing to android-debloater

Contributions that improve safety, package documentation, OEM coverage, or tests are welcome!

## Principles

1. **Safety first**: Never put core Android, telephony, networking, SystemUI, keyboard, launcher, Play Services, or security packages in `safe` or `recommended` presets.
2. **Explain every package**: Every entry in `presets/*.json` must state both what the package **does** and what **breaks** if removed.
3. **Zero external runtime dependencies**: Keep the Python CLI pure Python 3.9+ stdlib so users only need Python and `adb`.
4. **Bash 3.2 compatibility**: Keep shell scripts in `scripts/` compatible with macOS default Bash 3.2 as well as modern Linux Bash.

## Preset Schema

Each file in `presets/*.json` is a JSON object with:

```json
{
  "preset": "example",
  "title": "Human-readable preset title",
  "oem": ["brand1", "brand2"],
  "description": "What this preset targets",
  "packages": [
    {
      "id": "com.example.bloat",
      "name": "Example App",
      "category": "Bloatware | Ads | Trackers/Telemetry | Duplicate Apps | Carrier/Partner",
      "tier": "safe | recommended | advanced",
      "does": "Concise description of what the package does.",
      "breaks": "What stops working or changes when removed/disabled."
    }
  ]
}
```

## Running Tests & Validation

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
bash -n scripts/debloat.sh
bash -n scripts/backup_and_restore.sh
```
