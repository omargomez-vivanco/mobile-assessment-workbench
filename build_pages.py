"""Generate the GitHub Pages demo from the Flask templates and sample data."""

import hashlib
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from flask import template_rendered

from app import ROOT, create_app
from reporting import PLATFORMS


def page_name(platform="android", finding=0):
    if not finding:
        return "index.html" if platform == "android" else "ios.html"
    return f"{platform}-finding-{finding}.html"

def write_page(path, content):
    path.write_bytes(b"\n".join(line.rstrip() for line in content.splitlines()) + b"\n")



def build(output):
    output.mkdir(parents=True, exist_ok=True)
    (output / ".nojekyll").touch()
    shutil.copyfile(ROOT / "static" / "workbench.css", output / "workbench.css")

    css_version = hashlib.sha256((output / "workbench.css").read_bytes()).hexdigest()[:12]

    with TemporaryDirectory() as temp:
        app = create_app(Path(temp) / "demo.sqlite3", static_demo=True)
        client = app.test_client()

        def static_url(endpoint, **values):
            if endpoint == "index":
                return page_name(**values)
            if endpoint == "static":
                return f'{values["filename"]}?v={css_version}'
            if endpoint == "report":
                return f"{platform}-report.md"
            raise ValueError(f"Unexpected static endpoint {endpoint}")

        app.jinja_env.globals["url_for"] = static_url
        def capture_findings(sender, template, context):
            nonlocal findings_count
            findings_count = len(context["findings"])

        findings_count = 0
        for platform in PLATFORMS:
            with template_rendered.connected_to(capture_findings, app):
                landing = client.get("/", query_string={"platform": platform})
            assert landing.status_code == 200
            with client.session_transaction() as session:
                key = session["demos"][platform]
            report = client.get(f"/assessment/{key}/report.md")
            assert report.status_code == 200
            write_page(output / f"{platform}-report.md", report.data)

            write_page(output / page_name(platform), landing.data)
            for finding in range(1, findings_count):
                response = client.get("/", query_string={"platform": platform, "finding": finding})
                assert response.status_code == 200
                write_page(output / page_name(platform, finding), response.data)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
