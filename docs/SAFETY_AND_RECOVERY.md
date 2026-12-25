# Safety & Recovery Guide

## How Non-Root Debloating Works

Without root, Android protects `/system`, `/product`, `/system_ext`, and `/vendor` as read-only partitions. When you run:

```bash
adb shell pm uninstall -k --user 0 <package.name>
```

Android does **not** erase the APK from the system partition. Instead, it removes the package record for your active user profile (`user 0`), freeing RAM, stopping background services, hiding the app icon, and preventing it from launching—while keeping it recoverable via ADB or factory reset.

> [!NOTE]
> Because the APK lives on the read-only system partition, uninstalling system bloatware for user 0 primarily saves **RAM, battery, CPU wakeups, and mobile data**, and cleans up your app drawer. Only *updates* to system apps or preloaded user-partition apps free `/data` storage.

---

## What You Should NEVER Remove

Removing critical system packages can break features or cause a **bootloop** (phone stuck on boot animation). Always keep:

- **Telephony / Cellular / IMS**: `com.android.phone`, `com.android.providers.telephony`, `com.android.mms.service`, `com.qualcomm.qti.ims`, `com.mediatek.ims`
- **Connectivity**: Wi-Fi (`com.android.wifi.*`), Bluetooth (`com.android.bluetooth*`), NFC, CarrierConfig
- **Core UI & Input**: `com.android.systemui`, `com.android.settings`, `com.android.keyguard`, your default launcher, and your active keyboard (e.g. `com.google.android.inputmethod.latin`)
- **System Frameworks**: `android`, `com.android.providers.settings`, `com.android.permissioncontroller`, `com.android.packageinstaller`, `com.google.android.webview`
- **Google Play Core** (if you use Play Store apps): `com.google.android.gms`, `com.android.vending`, `com.google.android.gsf`
- **OEM Security Centers**: Xiaomi Security (`com.miui.securitycenter`), Find Device (`com.xiaomi.finddevice`), Samsung Knox core

`android-debloater` enforces a built-in protection list in `src/android_debloater/safety.py` to prevent accidental removal of these packages.

---

## Recovery Methods

### Case 1: Phone Boots Normally, Something Stopped Working
Check your generated restore script (`backups/restore_<timestamp>.sh`) or run:

```bash
# Reinstall an uninstalled system package
adb shell cmd package install-existing <package.name>

# Re-enable a disabled package
adb shell pm enable <package.name>
```

Or restore everything from your last run:
```bash
PYTHONPATH=src python3 -m android_debloater restore --from-results reports/results_<timestamp>.json
```

### Case 2: Removed Launcher or Keyboard by Mistake
- **No Keyboard**: Connect via ADB and install/enable a keyboard or run `adb shell cmd package install-existing com.google.android.inputmethod.latin`.
- **No Launcher**: Open Settings via notification shade or launch Play Store via ADB:
  ```bash
  adb shell am start -a android.settings.SETTINGS
  ```
  Then restore your stock launcher with `cmd package install-existing <launcher.package>`.

### Case 3: Bootloop After Removing a Critical Package
1. **Try ADB during bootloop**: Many devices expose ADB briefly during the boot animation! Run a loop on your PC while the phone boots:
   ```bash
   # macOS / Linux
   while true; do adb shell cmd package install-existing <broken.package> 2>/dev/null && break; sleep 1; done
   ```
2. **Try Safe Mode**: Hold **Volume Down** during boot (varies by brand) to see if Android enters Safe Mode with ADB enabled.
3. **Last Resort — Factory Reset via Recovery Mode**:
   Power off the phone completely, boot into OEM Recovery (typically **Power + Volume Up** or **Power + Volume Down**), and select **Wipe data / Factory reset**. Because user-0 removals do not touch `/system`, a factory reset restores every removed system app cleanly. *(Back up personal files before debloating!)*
