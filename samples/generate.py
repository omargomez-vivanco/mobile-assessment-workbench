"""Generate metadata-only packages and fabricated logs for the built-in demo."""

from pathlib import Path
import plistlib
import struct
import zipfile

ROOT = Path(__file__).resolve().parent
NS = "http://schemas.android.com/apk/res/android"
NONE = 0xFFFFFFFF


def chunk(kind, header, body, extra=b""):
    return struct.pack("<HHI", kind, header, 8 + len(extra) + len(body)) + extra + body


def manifest(retest):
    strings = []

    def index(value):
        if value not in strings:
            strings.append(value)
        return strings.index(value)

    def element(name, attributes, children=b""):
        tag = struct.pack("<II", NONE, index(name))
        attrs = b""
        for key, value in attributes.items():
            namespace = NONE if key == "package" else index(NS)
            kind = 0x12 if isinstance(value, bool) else 3
            number = int(value) if kind == 0x12 else index(value)
            attrs += struct.pack("<IIIHBBI", namespace, index(key), NONE, 8, 0, kind, number)
        node = struct.pack("<II", 1, NONE)
        start = tag + struct.pack("<6H", 20, 20, len(attributes), 0, 0, 0) + attrs
        return chunk(0x102, 16, start, node) + children + chunk(0x103, 16, tag, node)

    permissions = element("uses-permission", {"name": "android.permission.INTERNET"})
    if not retest:
        permissions += element("uses-permission", {"name": "android.permission.CAMERA"})
    component = element("activity", {"name": ".ReviewActivity", "exported": not retest})
    app = element("application", {"debuggable": not retest, "usesCleartextTraffic": not retest},
                  component)
    tree = element("manifest", {"package": "example.synthetic.review"},
                   permissions + element("uses-sdk", {"targetSdkVersion": "34"}) + app)
    ns = struct.pack("<II", index("android"), index(NS))
    node = struct.pack("<II", 1, NONE)
    payload = bytearray()
    offsets = []
    for value in strings:
        encoded = value.encode("ascii")
        offsets.append(len(payload))
        payload.extend(bytes([len(value), len(encoded)]) + encoded + b"\0")
    payload.extend(b"\0" * (-len(payload) % 4))
    pool_header = struct.pack("<IIIII", len(offsets), 0, 0x100, 28 + 4 * len(offsets), 0)
    pool = chunk(1, 28, struct.pack(f"<{len(offsets)}I", *offsets) + payload, pool_header)
    return chunk(3, 8, pool + chunk(0x100, 16, ns, node) + tree + chunk(0x101, 16, ns, node))


def create_samples():
    for platform in ("android", "ios"):
        for role in ("baseline", "retest"):
            retest = role == "retest"
            if platform == "android":
                ext, path, payload = "apk", "AndroidManifest.xml", manifest(retest)
            else:
                ext, path = "ipa", "Payload/Synthetic.app/Info.plist"
                plist = {
                    "CFBundleIdentifier": "example.synthetic.review",
                    "NSCameraUsageDescription": "Scan a demo receipt.",
                    "NSAppTransportSecurity": {"NSAllowsArbitraryLoads": not retest},
                }
                if not retest:
                    plist["NSMicrophoneUsageDescription"] = "Record a demo note."
                payload = plistlib.dumps(plist, fmt=plistlib.FMT_BINARY if retest else plistlib.FMT_XML)
            with zipfile.ZipFile(ROOT / f"{platform}-{role}.{ext}", "w", zipfile.ZIP_DEFLATED) as archive:
                archive.writestr(zipfile.ZipInfo(path), payload, compress_type=zipfile.ZIP_DEFLATED)
            log = "12:00:00 INFO scenario=sign-in result=success\n"
            if not retest:
                log += "12:00:00 DEBUG session_token=FAKE-DEMO-TOKEN-0000\n"
            log += "12:00:01 INFO scenario=sign-in complete\n"
            (ROOT / f"{platform}-{role}.log").write_text(log, encoding="utf-8")


if __name__ == "__main__":
    create_samples()
