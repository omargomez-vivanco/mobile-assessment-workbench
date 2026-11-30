import io
import re
import tempfile
import unittest
import zipfile
from html import unescape
from pathlib import Path
from unittest.mock import patch

from reporting import markdown_report
from review import compare, inspect_package

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
CAMERA = "/manifest/uses-permission[@android:name='android.permission.CAMERA']/@android:"


def sample_builds(platform):
    ext = "apk" if platform == "android" else "ipa"
    builds = {}
    for role in ("baseline", "retest"):
        path = SAMPLES / f"{platform}-{role}.{ext}"
        with path.open("rb") as stream:
            builds[role] = inspect_package(stream, path.name, platform)
    return builds


def archive(path, content):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as package:
        package.writestr(path, content)
    return stream


class MetadataTests(unittest.TestCase):
    def test_android_binary_manifest(self):
        builds = sample_builds("android")
        changes = compare(**builds)
        for setting in ("@android:exported", "@android:debuggable",
                        "@android:usesCleartextTraffic"):
            row, = [row for row in changes if row["setting"].endswith(setting)]
            self.assertEqual((row["state"], row["before"], row["after"]),
                             ("Changed", "true", "false"))
        self.assertEqual(
            [(row["setting"], row["state"]) for row in changes if row["setting"].startswith(CAMERA)],
            [(CAMERA + "name", "Removed")],
        )

    def test_removed_permission_keeps_explicit_optional_attribute(self):
        baseline = inspect_package(archive("AndroidManifest.xml", b"""
            <manifest xmlns:android="http://schemas.android.com/apk/res/android">
              <uses-permission android:name="android.permission.CAMERA" android:maxSdkVersion="32"/>
            </manifest>
        """), "baseline.apk", "android")
        retest = sample_builds("android")["retest"]
        rows = {row["setting"]: row for row in compare(baseline, retest)}
        self.assertEqual(rows[CAMERA + "name"]["state"], "Removed")
        self.assertEqual(rows[CAMERA + "maxSdkVersion"], dict(
            setting=CAMERA + "maxSdkVersion", before="32", after="Not declared", state="Removed"))
        self.assertNotIn(CAMERA + "usesPermissionFlags", rows)

    def test_saved_android_demo_with_legacy_omissions(self):
        builds = sample_builds("android")
        baseline = builds["baseline"]
        del baseline["settings_version"]
        baseline["settings"][CAMERA + "maxSdkVersion"] = "Not declared"
        baseline["settings"][CAMERA + "usesPermissionFlags"] = "Not declared"
        self.assertEqual([row["setting"] for row in compare(**builds)
                          if row["setting"].startswith(CAMERA)], [CAMERA + "name"])

    def test_android_text_manifest(self):
        stream = archive("AndroidManifest.xml", b"""
            <manifest xmlns:android="http://schemas.android.com/apk/res/android"
                      package="example.synthetic.review">
              <application android:debuggable="false">
                <receiver android:name=".Demo"><intent-filter /></receiver>
              </application>
            </manifest>
        """)
        build = inspect_package(stream, "baseline.apk", "android")
        self.assertIsNone(build["error"])
        self.assertEqual(build["settings"]["/manifest/application/@android:debuggable"], "false")
        self.assertEqual(build["settings"][
            "/manifest/application/receiver[@android:name='.Demo']/intent-filter (count)"], 1)

    def test_ios_xml_to_binary(self):
        builds = sample_builds("ios")
        changes = {row["setting"]: row for row in compare(**builds)}
        self.assertIsNone(builds["baseline"]["error"])
        self.assertIsNone(builds["retest"]["error"])
        self.assertEqual(changes["/NSMicrophoneUsageDescription"]["state"], "Removed")
        setting = changes["/NSAppTransportSecurity/NSAllowsArbitraryLoads"]
        self.assertIs(setting["before"], True)
        self.assertIs(setting["after"], False)
        self.assertEqual(builds["retest"]["path"], "Payload/Synthetic.app/Info.plist")

    def test_missing_and_malformed_metadata(self):
        baseline = sample_builds("ios")["baseline"]
        for stream in (archive("Payload/Other.app/other", b"misc"),
                       archive("Payload/Other.app/Info.plist", b"invalid")):
            with self.subTest(stream=stream):
                retest = inspect_package(stream, "retest.ipa", "ios")
                self.assertTrue(retest["error"])
                self.assertTrue(all(row["state"] == "Unavailable"
                                    for row in compare(baseline, retest)))

    def test_archive_limits_and_xml_entity_rejection(self):
        stream = archive("AndroidManifest.xml", b"<manifest/>")
        with patch("review.MAX_METADATA", 8):
            with self.assertRaisesRegex(ValueError, "Metadata entry exceeds"):
                inspect_package(stream, "baseline.apk", "android")
        with patch("review.MAX_ARCHIVE", 8):
            with self.assertRaisesRegex(ValueError, "64 MiB"):
                inspect_package(stream, "baseline.apk", "android")
        stream = archive("AndroidManifest.xml",
                         b'<!DOCTYPE manifest [<!ENTITY x "bad">]><manifest>&x;</manifest>')
        self.assertTrue(inspect_package(stream, "baseline.apk", "android")["error"])

    def test_markdown_report_for_each_platform(self):
        for platform in ("android", "ios"):
            with self.subTest(platform=platform):
                builds = sample_builds(platform)
                logs = {}
                for role in builds:
                    path = SAMPLES / f"{platform}-{role}.log"
                    logs[role] = dict(name=path.name, text=path.read_text(encoding="utf-8"))
                report = markdown_report(dict(platform=platform, builds=builds, demo=True,
                                              logs=logs, notes="Reviewed", disposition="Remediated",
                                              remediation="Remove token", retest_status="Passed"))
                self.assertEqual(report.count("FAKE-DEMO-TOKEN-0000"), 1)
                self.assertIn("FAKE-DEMO-TOKEN-0000",
                              report.split("### Baseline excerpt")[1].split("### Retest excerpt")[0])
                self.assertNotIn("FAKE-DEMO-TOKEN-0000", report.split("### Retest excerpt")[1])
                self.assertIn(builds["baseline"]["path"], report)
                self.assertIn("    Reviewed", report)


class DashboardTests(unittest.TestCase):
    def setUp(self):
        try:
            from app import create_app
        except ModuleNotFoundError as exc:
            if exc.name != "flask":
                raise
            self.skipTest("Flask is unavailable. Install requirements.txt to run dashboard tests.")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        app = create_app(Path(folder.name) / "test.sqlite3")
        app.testing = True
        self.client = app.test_client()
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.token = re.search(rb'name="csrf" value="([^"]+)"', page.data)[1].decode()

    def test_home_opens_android_demo_and_ios_tab_exports(self):
        for path in ("/", "/?platform=ios"):
            with self.subTest(path=path):
                page = self.client.get(path)
                self.assertEqual(page.status_code, 200)
                for label in (b"Build comparison", b"Findings", b"Synthetic demo",
                              b"Baseline log", b"Retest log", b"Analyst note"):
                    self.assertIn(label, page.data)
                self.assertEqual(page.data.count(b"FAKE-DEMO-TOKEN-0000"), 1)
                report_url = re.search(rb'href="([^"]+/report\.md)"', page.data)[1].decode()
                report = self.client.get(report_url)
                self.assertEqual(report.status_code, 200)
                self.assertIn("attachment", report.headers["Content-Disposition"])
                self.assertEqual(report.data.count(b"FAKE-DEMO-TOKEN-0000"), 1)
                self.assertIn(report_url.encode(), self.client.get(path).data)
                if path == "/":
                    dashboard = unescape(page.data.decode())
                    self.assertIn(CAMERA + "name", dashboard)
                    self.assertIn(b"### Removed\n\n    Setting: " + (CAMERA + "name").encode(),
                                  report.data)
                    for attribute in ("maxSdkVersion", "usesPermissionFlags"):
                        self.assertNotIn(CAMERA + attribute, dashboard)
                        self.assertNotIn((CAMERA + attribute).encode(), report.data)

    def test_import_attach_save_export_for_both_platforms(self):
        for platform, ext in (("android", "apk"), ("ios", "ipa")):
            with self.subTest(platform=platform):
                uploads = {}
                for role in ("baseline", "retest"):
                    path = SAMPLES / f"{platform}-{role}.{ext}"
                    uploads[role] = (io.BytesIO(path.read_bytes()), path.name)
                imported = self.client.post("/import", data=dict(csrf=self.token, platform=platform,
                                                                  **uploads))
                self.assertEqual(imported.status_code, 303)
                detail = self.client.get(imported.location)
                self.assertIn(b"Metadata comparison", detail.data)
                self.assertIn(b"Changed", detail.data)
                log = SAMPLES / f"{platform}-baseline.log"
                saved = self.client.post(imported.location, data=dict(
                    csrf=self.token, revision="0", disposition="Remediated", retest_status="Passed",
                    notes="Evidence reviewed", remediation="Remove token",
                    baseline_log=(io.BytesIO(log.read_bytes()), log.name)))
                self.assertEqual(saved.status_code, 303)
                report = self.client.get(imported.location + "/report.md")
                self.assertEqual(report.status_code, 200)
                self.assertIn("attachment", report.headers["Content-Disposition"])
                self.assertIn(b"Evidence reviewed", report.data)
                self.assertIn(b"FAKE-DEMO-TOKEN-0000", report.data)

    def test_demo_loads_both_platforms_and_exports_paired_evidence(self):
        for platform in ("android", "ios"):
            with self.subTest(platform=platform):
                response = self.client.post(f"/demo/{platform}", data=dict(csrf=self.token))
                self.assertEqual(response.status_code, 303)
                detail = self.client.get(response.location)
                self.assertIn(b"Synthetic demo", detail.data)
                report = self.client.get(response.location + "/report.md")
                self.assertEqual(report.status_code, 200)
                self.assertEqual(report.data.count(b"FAKE-DEMO-TOKEN-0000"), 1)
                self.assertIn(f"{platform}-retest.log".encode(), report.data)
