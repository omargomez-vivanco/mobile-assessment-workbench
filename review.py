"""Bounded archive inspection and comparison of declared metadata."""

import hashlib
import plistlib
import re
import struct
import zipfile
import zlib
from xml.etree import ElementTree
from xml.parsers import expat

import axml

MAX_ARCHIVE = 64 * 1024**2
MAX_EXPANDED = 512 * 1024**2
MAX_METADATA = 2 * 1024**2
MAX_MEMBERS = 15000
MAX_SETTINGS = 4000
ANDROID = "{http://schemas.android.com/apk/res/android}"
IPA_PLIST = re.compile(r"Payload/[^/]+\.app/Info\.plist")
MISSING = "Not declared"
UNAVAILABLE = "Unavailable"
COMPONENTS = {"activity", "activity-alias", "service", "receiver", "provider"}
OPTIONAL_PERMISSION_ATTRIBUTES = ("maxSdkVersion", "usesPermissionFlags")


def inspect_package(stream, filename, platform):
    stream.seek(0, 2)
    size = stream.tell()
    stream.seek(0)
    if not 0 < size <= MAX_ARCHIVE:
        raise ValueError("Each package must be nonempty and at most 64 MiB.")
    extension = {"android": ".apk", "ios": ".ipa"}[platform]
    if not filename.lower().endswith(extension):
        raise ValueError(f"Both builds must use the {extension} extension.")
    wanted = "AndroidManifest.xml" if platform == "android" else "Payload/*.app/Info.plist"
    result = dict(filename=filename, sha256=hashlib.file_digest(stream, "sha256").hexdigest(),
                  path=wanted, error=None, identity=None, settings={})
    stream.seek(0)
    try:
        with zipfile.ZipFile(stream) as archive:
            members = archive.infolist()
            if len(members) > MAX_MEMBERS or sum(m.file_size for m in members) > MAX_EXPANDED:
                raise ValueError("Archive exceeds 15,000 members or 512 MiB expanded.")
            matches = [m for m in members if
                       (m.filename == wanted if platform == "android"
                        else IPA_PLIST.fullmatch(m.filename))]
            if len(matches) != 1:
                result["error"] = ("Metadata file missing." if not matches else
                                   "Multiple matching metadata entries. Source is ambiguous.")
                return result
            entry, = matches
            result["path"] = entry.filename
            if entry.file_size > MAX_METADATA or entry.compress_size > MAX_METADATA + 65536:
                raise ValueError("Metadata entry exceeds 2 MiB.")
            if entry.flag_bits & 1 or entry.compress_type not in (
                    zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                result["error"] = "Metadata is encrypted or uses unsupported compression."
                return result
            with archive.open(entry) as source:
                data = source.read(MAX_METADATA + 1)
            if len(data) > MAX_METADATA:
                raise ValueError("Metadata entry exceeds 2 MiB.")
    except (zipfile.BadZipFile, EOFError, zlib.error) as exc:
        raise ValueError("Invalid or damaged ZIP package.") from exc

    try:
        identity, settings = android_settings(data) if platform == "android" else ios_settings(data)
        if sum(len(key) + len(str(value)) for key, value in settings.items()) > MAX_METADATA:
            raise ValueError("Evidence size exceeded")
        result.update(identity=identity, settings=settings, settings_version=2)
    except (ValueError, TypeError, OverflowError, IndexError, KeyError, RecursionError,
            struct.error, SyntaxError, expat.ExpatError, plistlib.InvalidFileException,
            ElementTree.ParseError):
        result["error"] = "Metadata could not be parsed or exceeded parser limits."
    return result


def validate_xml(data, allow_plist_doctype=False):
    parser = expat.ParserCreate()
    depth = 0

    def reject(*args):
        raise ValueError("XML declarations or entities are unsupported")

    def doctype(name, system_id, public_id, internal_subset):
        if not allow_plist_doctype or name != "plist" or internal_subset:
            reject()

    def start(*args):
        nonlocal depth
        depth += 1
        if depth > 128:
            raise ValueError("XML depth exceeded")

    def end(*args):
        nonlocal depth
        depth -= 1

    parser.StartDoctypeDeclHandler = doctype
    parser.EntityDeclHandler = reject
    parser.ExternalEntityRefHandler = reject
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.Parse(data, True)


def android_settings(data):
    if data.startswith(b"\x03\x00"):
        root = axml.parse(data)
    else:
        validate_xml(data)
        root = ElementTree.fromstring(data)
    if root.tag != "manifest":
        raise ValueError("Expected manifest")
    settings = {}
    for node in root:
        if node.tag in {"uses-permission", "uses-permission-sdk-23", "uses-permission-sdk-m"}:
            name = node.get(ANDROID + "name", UNAVAILABLE)
            selector = f"/manifest/{node.tag}[@android:name={name!r}]"
            add_setting(settings, selector + "/@android:name", name)
            for attr in OPTIONAL_PERMISSION_ATTRIBUTES:
                value = node.get(ANDROID + attr)
                if value is not None:
                    add_setting(settings, selector + "/@android:" + attr, value)
    sdk = root.find("uses-sdk")
    settings["/manifest/uses-sdk/@android:targetSdkVersion"] = (
        sdk.get(ANDROID + "targetSdkVersion", MISSING) if sdk is not None else MISSING)
    apps = root.findall("application")
    if len(apps) > 1:
        raise ValueError("Ambiguous application")
    app = apps[0] if apps else None
    for attr in ("debuggable", "usesCleartextTraffic", "networkSecurityConfig"):
        settings[f"/manifest/application/@android:{attr}"] = (
            app.get(ANDROID + attr, MISSING) if app is not None else MISSING)
    if app is not None:
        for node in app:
            if node.tag in COMPONENTS:
                name = node.get(ANDROID + "name", UNAVAILABLE)
                selector = f"/manifest/application/{node.tag}[@android:name={name!r}]"
                add_setting(settings, selector + "/@android:exported",
                            node.get(ANDROID + "exported", MISSING))
                add_setting(settings, selector + "/intent-filter (count)",
                            len(node.findall("intent-filter")))
    return root.get("package"), settings


def add_setting(settings, key, value):
    if key in settings or len(settings) >= MAX_SETTINGS:
        raise ValueError("Ambiguous setting or evidence limit exceeded")
    settings[key] = value


def ios_settings(data):
    if data.startswith(b"bplist00"):
        if len(data) < 40 or int.from_bytes(data[-24:-16], "big") > 12000:
            raise ValueError("Binary plist object limit exceeded")
    else:
        validate_xml(data, allow_plist_doctype=True)
    plist = plistlib.loads(data)
    if not isinstance(plist, dict):
        raise ValueError("Expected plist dictionary")
    settings = {}
    ats = plist.get("NSAppTransportSecurity", MISSING)
    settings["/NSAppTransportSecurity"] = (
        "Declared (dictionary)" if isinstance(ats, dict) else
        MISSING if "NSAppTransportSecurity" not in plist else "Unavailable (expected dictionary)")

    def visit(value, path, depth):
        if len(settings) >= MAX_SETTINGS or depth > 24 or len(path) > 8192:
            raise ValueError("Plist evidence limit exceeded")
        if isinstance(value, (dict, list)):
            settings[path] = f"Declared ({'dictionary' if isinstance(value, dict) else 'array'})"
            entries = value.items() if isinstance(value, dict) else enumerate(value)
            for key, child in entries:
                escaped = str(key).replace("~", "~0").replace("/", "~1")
                visit(child, f"{path}/{escaped}", depth + 1)
        else:
            settings[path] = (value if type(value) in (bool, int, str) else
                              "Unavailable (unsupported value)")

    for key, value in plist.items():
        if re.fullmatch(r"NS\w*UsageDescription(?:~[\w-]+)?", key):
            add_setting(settings, f"/{key}",
                        value if isinstance(value, str) else "Unavailable (expected text)")
        elif key == "NSLocationTemporaryUsageDescriptionDictionary":
            if isinstance(value, dict):
                visit(value, f"/{key}", 0)
            else:
                add_setting(settings, f"/{key}", "Unavailable (expected dictionary)")

    if isinstance(ats, dict):
        visit(ats, "/NSAppTransportSecurity", 0)
        for key in ("NSAllowsArbitraryLoads", "NSAllowsArbitraryLoadsForMedia",
                    "NSAllowsArbitraryLoadsInWebContent", "NSAllowsLocalNetworking",
                    "NSExceptionDomains"):
            settings.setdefault(f"/NSAppTransportSecurity/{key}", MISSING)
    identity = plist.get("CFBundleIdentifier")
    return identity if isinstance(identity, str) else None, settings


def comparable_settings(build):
    settings = build["settings"]
    if build.get("settings_version") == 2:
        return settings
    # Older snapshots serialized omitted permission attributes as a text placeholder.
    return {
        key: value for key, value in settings.items()
        if not (key.startswith("/manifest/uses-permission")
                and key.rsplit("/@android:", 1)[-1] in OPTIONAL_PERMISSION_ATTRIBUTES
                and value == MISSING)
    }


def compare(baseline, retest):
    before, after = comparable_settings(baseline), comparable_settings(retest)
    rows = []
    for setting in sorted(before.keys() | after.keys()):
        old = before.get(setting, UNAVAILABLE if baseline["error"] else MISSING)
        new = after.get(setting, UNAVAILABLE if retest["error"] else MISSING)
        if baseline["error"] or retest["error"]:
            state = "Unavailable"
        elif setting not in before:
            state = "Added"
        elif setting not in after:
            state = "Removed"
        elif type(old) is not type(new) or old != new:
            state = "Changed"
        else:
            state = "Unchanged"
        rows.append(dict(setting=setting, before=old, after=new, state=state))
    return sorted(rows, key=lambda row: row["state"] == "Unchanged")
