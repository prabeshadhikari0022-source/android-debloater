"""Safety guardrails preventing removal of critical Android system packages."""

import re
from typing import Optional, Tuple

PACKAGE_ID_RE = re.compile(r"^[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+$")
HOSTNAME_RE = re.compile(
    r"^(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}$"
)

# Exact packages whose removal can break essential functionality or cause bootloops.
HARD_PROTECTED_PACKAGES = frozenset({
    "android",
    "com.android.bluetooth",
    "com.android.camera",
    "com.android.camera2",
    "com.android.captiveportallogin",
    "com.android.cellbroadcastreceiver",
    "com.android.companiondevicemanager",
    "com.android.contacts",
    "com.android.dialer",
    "com.android.documentsui",
    "com.android.externalstorage",
    "com.android.ims",
    "com.android.inputdevices",
    "com.android.keychain",
    "com.android.launcher",
    "com.android.launcher3",
    "com.android.messaging",
    "com.android.mms",
    "com.android.mms.service",
    "com.android.networkstack",
    "com.android.nfc",
    "com.android.packageinstaller",
    "com.android.permissioncontroller",
    "com.android.phone",
    "com.android.providers.contacts",
    "com.android.providers.downloads",
    "com.android.providers.downloads.ui",
    "com.android.providers.media",
    "com.android.providers.media.module",
    "com.android.providers.settings",
    "com.android.providers.telephony",
    "com.android.server.telecom",
    "com.android.settings",
    "com.android.shell",
    "com.android.stk",
    "com.android.systemui",
    "com.android.vending",
    "com.android.webview",
    "com.android.wifi",
    "com.bbk.launcher2",
    "com.coloros.safecenter",
    "com.google.android.apps.messaging",
    "com.google.android.apps.nexuslauncher",
    "com.google.android.contacts",
    "com.google.android.dialer",
    "com.google.android.documentsui",
    "com.google.android.gms",
    "com.google.android.gsf",
    "com.google.android.inputmethod.latin",
    "com.google.android.networkstack",
    "com.google.android.packageinstaller",
    "com.google.android.permissioncontroller",
    "com.google.android.telecom",
    "com.google.android.webview",
    "com.mediatek.ims",
    "com.miui.home",
    "com.miui.securitycenter",
    "com.oplus.camera",
    "com.oplus.launcher",
    "com.qualcomm.qti.ims",
    "com.samsung.android.dialer",
    "com.samsung.android.incallui",
    "com.samsung.android.lool",
    "com.samsung.android.telecom",
    "com.samsung.knox.securefolder",
    "com.sec.android.app.camera",
    "com.sec.android.app.launcher",
    "com.sec.android.inputmethod",
    "com.xiaomi.finddevice",
    "com.xiaomi.account",
})

HARD_PROTECTED_PREFIXES = (
    "com.android.internal.",
    "com.android.wifi.",
    "com.android.bluetooth.",
    "com.android.networkstack.",
    "com.google.android.modulemetadata",
    "com.google.android.ext.",
    "com.qualcomm.qti.telephony",
)

# Substring guardrails used to catch core subsystems even in external/custom lists.
PROTECTED_TOKENS = (
    "telephony",
    "incall",
    "dialer",
    "telecom",
    "systemui",
    "keyguard",
    "packageinstaller",
    "permissioncontroller",
    "inputmethod",
    "webview",
    "biometric",
    "fingerprint",
    "faceunlock",
    "keystore",
    "securitycenter",
    "finddevice",
)


def validate_package_name(package_id: str) -> str:
    """Validate that a package ID matches Android package naming rules."""
    cleaned = package_id.strip()
    if not PACKAGE_ID_RE.match(cleaned):
        raise ValueError(f"Invalid Android package ID: {package_id!r}")
    return cleaned


def validate_hostname(hostname: str) -> str:
    """Validate a DNS-over-TLS Private DNS hostname."""
    cleaned = hostname.strip()
    if not HOSTNAME_RE.match(cleaned):
        raise ValueError(f"Invalid Private DNS hostname: {hostname!r}")
    return cleaned


def check_protection(package_id: str) -> Tuple[bool, Optional[str]]:
    """Return (is_protected, reason) for an Android package ID."""
    pkg = package_id.strip()
    lower = pkg.lower()

    if lower in HARD_PROTECTED_PACKAGES:
        return True, f"Core protected package ({pkg})"

    for prefix in HARD_PROTECTED_PREFIXES:
        if lower.startswith(prefix):
            return True, f"Protected core prefix ({prefix})"

    tokens = set(lower.replace("_", ".").split("."))
    for keyword in PROTECTED_TOKENS:
        if keyword in tokens or any(keyword in part for part in tokens):
            return True, f"Protected subsystem keyword ({keyword})"

    return False, None
