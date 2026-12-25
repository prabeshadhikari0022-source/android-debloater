# ADB Android Debloat Command Reference

This guide lists every useful `adb` command for inspecting, backing up, debloating, restoring, and tuning an Android device without root.

---

## 1. Connection & Wireless Debugging

### USB Connection
```bash
adb devices -l
adb get-state
```

### Wireless ADB (Android 11+ — No Cable Needed After Pairing)
1. Enable **Wireless debugging** in **Developer options**.
2. Tap **Pair device with pairing code** to view the IP, port, and 6-digit pairing code:
   ```bash
   adb pair <PHONE_IP>:<PAIR_PORT>
   # Enter the 6-digit code when prompted
   adb connect <PHONE_IP>:<CONNECT_PORT>
   ```

### Legacy TCP/IP Wireless ADB (Android 10 and earlier, or with USB first)
```bash
adb tcpip 5555
adb connect <PHONE_IP>:5555
```

Target a specific device when multiple are connected:
```bash
adb -s <SERIAL_OR_IP:PORT> shell <command>
```

---

## 2. Device Info & Diagnostics

```bash
# Brand, model, codename, Android version, build ID
adb shell getprop ro.product.brand
adb shell getprop ro.product.model
adb shell getprop ro.product.device
adb shell getprop ro.build.version.release
adb shell getprop ro.build.version.sdk

# RAM & memory breakdown
adb shell cat /proc/meminfo | head -n 10
adb shell dumpsys meminfo | grep -E "Total RAM|Free RAM|Used RAM|ZRAM"

# Storage usage
adb shell df -h /data /storage/emulated

# Currently running app processes
adb shell ps -A -o USER,PID,NAME
```

---

## 3. Package Inspection & Backup

```bash
# List all installed packages (for user 0)
adb shell pm list packages

# List only system apps
adb shell pm list packages -s

# List only user-installed / third-party apps
adb shell pm list packages -3

# List disabled packages
adb shell pm list packages -d

# List enabled packages
adb shell pm list packages -e

# Full backup including APK paths (-f) and uninstalled-for-user-0 (-u)
adb shell pm list packages -f -u > backup_installed_packages.txt

# Find APK path for a specific package
adb shell pm path com.example.app

# Inspect package version, permissions, and flags
adb shell dumpsys package com.example.app | head -n 60
```

---

## 4. Debloating (Uninstall / Disable) & Restoring

### Uninstall for User 0 (Recommended)
Removes the package from the active user profile while keeping the read-only APK in `/system` or `/product` untouched:
```bash
# Keep app cache/data (-k)
adb shell pm uninstall -k --user 0 <package.name>

# Also purge app cache/data (omit -k)
adb shell pm uninstall --user 0 <package.name>
```

### Disable for User 0 (For Protected System Apps)
If `pm uninstall` returns `DELETE_FAILED_INTERNAL_ERROR` or `Failure [-1000]`, disable it instead:
```bash
adb shell pm disable-user --user 0 <package.name>
```

### Restore / Re-enable
```bash
# Restore a system package uninstalled for user 0 (Android 9+)
adb shell cmd package install-existing <package.name>

# Re-enable a disabled package
adb shell pm enable <package.name>
```

---

## 5. Privacy & Permission Controls (`appops`)

```bash
# See which apps currently have Location, Microphone, Camera, or Contacts allowed
adb shell cmd appops query-op --user 0 FINE_LOCATION allow
adb shell cmd appops query-op --user 0 COARSE_LOCATION allow
adb shell cmd appops query-op --user 0 RECORD_AUDIO allow
adb shell cmd appops query-op --user 0 CAMERA allow
adb shell cmd appops query-op --user 0 READ_CONTACTS allow

# Restrict background run / wake-lock for a noisy app
adb shell cmd appops set <package.name> RUN_IN_BACKGROUND ignore
adb shell cmd appops set <package.name> RUN_ANY_IN_BACKGROUND ignore

# Restore background permission to default
adb shell cmd appops set <package.name> RUN_ANY_IN_BACKGROUND allow
```

---

## 6. UI Speed & Private DNS Tweaks

```bash
# Read current animation scales
adb shell settings get global window_animation_scale
adb shell settings get global transition_animation_scale
adb shell settings get global animator_duration_scale

# Set snappy 0.5x animations (use 1.0 to reset)
adb shell settings put global window_animation_scale 0.5
adb shell settings put global transition_animation_scale 0.5
adb shell settings put global animator_duration_scale 0.5

# Enable Private DNS (DNS-over-TLS ad/tracker blocking on Android 9+)
adb shell settings put global private_dns_mode hostname
adb shell settings put global private_dns_specifier dns.adguard-dns.com

# Reset Private DNS to Automatic
adb shell settings put global private_dns_mode opportunistic
```

---

## 7. Force-Stop & Cache Cleanup

```bash
# Force-stop an app
adb shell am force-stop <package.name>

# Clear all data and cache for a specific app (caution: resets logins!)
adb shell pm clear <package.name>

# Trim system app caches (request Android to free X bytes, e.g. 2GB)
adb shell pm trim-caches 2G
```
