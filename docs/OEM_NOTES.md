# OEM-Specific Notes & Quirks

Different Android manufacturers add custom security gates, package protections, and ad frameworks. Read the section for your phone before debloating.

---

## Xiaomi / Redmi / POCO (MIUI & HyperOS)

1. **Extra Developer Toggle Required**:
   If `adb shell pm uninstall` fails with `INSTALL_FAILED_USER_RESTRICTED` or `SecurityException`, enable **USB debugging (Security settings)** in **Developer options** (just below standard USB debugging).
   - On many MIUI/HyperOS builds, toggling this requires temporarily inserting a SIM card and signing into a Mi Account.
2. **Do NOT Remove Xiaomi Find Device / Mi Account if Used**:
   Removing `com.xiaomi.finddevice` or `com.miui.securitycenter` can cause a bootloop on MIUI/HyperOS! Both are protected by `android-debloater`'s safety guardrails.
3. **Turning Off Ads in Stock Apps**:
   In addition to removing `com.miui.msa.global` and `com.miui.analytics`, disable *"Recommendations"* in File Manager, Security, Downloads, and Music settings if you keep those apps.

---

## OPPO / Realme / OnePlus (ColorOS, Realme UI, OxygenOS)

1. **`SecurityException` on `settings put` or `pm disable-user`**:
   Open **Developer options** and enable **Disable permission monitoring** (near the bottom).
2. **Protected System Apps**:
   Recent ColorOS / Realme UI / OxygenOS versions protect certain OEM components against `pm uninstall --user 0` (`Failure [DELETE_FAILED_INTERNAL_ERROR]`). `android-debloater` automatically falls back to `pm disable-user --user 0` unless `--no-fallback-disable` is set.
3. **On-Device Restore UI**:
   ColorOS includes **Settings → Apps → Recover system apps** (`com.oplus.apprecover`). Keep that package installed if you want on-device GUI recovery without a PC.

---

## Samsung (One UI)

1. **Galaxy Store Updates**:
   Keep `com.sec.android.app.samsungapps` (marked `advanced`) if you rely on Good Lock modules or updates to Samsung Camera/Gallery/Notes.
2. **Samsung Account & Knox**:
   `android-debloater` protects Knox, Secure Folder (`com.samsung.knox.securefolder`), Samsung Account, and Continuity core packages by default.
3. **Game Optimizing Service (`com.samsung.android.game.gos`)**:
   On newer One UI updates, GOS may be protected or automatically re-enabled after OS updates; you can re-run your saved plan after major One UI updates.

---

## Vivo / iQOO (Funtouch OS & OriginOS)

1. **Vivo System Protection**:
   Vivo strictly locks core packages like `com.iqoo.secure` (iManager) on some regions—do not remove `iqoo.secure` unless you know your firmware allows it (it is kept in `advanced` for this reason).
2. **Default Launcher Protection**:
   Never remove the stock Vivo launcher (`com.bbk.launcher2`) unless another launcher is already installed and set as default; `android-debloater` blocks launcher removal by default.

---

## Google Pixel / Stock Android

1. **Minimal Bloat**:
   Pixels ship very clean, so focus primarily on `safe` ad/telemetry packages (`com.google.android.adservices.api`, `com.google.android.feedback`, `com.google.android.federatedcompute`) and any optional Google media apps you don't use.
2. **WebView Note**:
   Before removing `com.android.chrome`, confirm `com.google.android.webview` is installed and enabled (`adb shell pm list packages webview`).
