"""Local Flask entry point for Mobile Assessment Workbench."""

import hmac
import io
import json
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from flask import (Flask, abort, flash, redirect, render_template, request,
                   send_file, session, url_for)

from reporting import FIELDS, PLATFORMS, ROLES, markdown_report
from review import MAX_ARCHIVE, compare, inspect_package

ROOT = Path(__file__).resolve().parent
LOG_LIMIT = 64 * 1024
TEXT_LIMIT = 8000
DISPOSITIONS = ("Open", "Accepted risk", "Remediated", "Informational")
STATUSES = ("Pending", "Passed", "Failed", "Inconclusive")


def create_app(database=None, *, static_demo=False):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=secrets.token_bytes(32),
        MAX_CONTENT_LENGTH=2 * MAX_ARCHIVE + 1024**2,
        MAX_FORM_MEMORY_SIZE=256 * 1024,
        MAX_FORM_PARTS=12,
        TRUSTED_HOSTS=["localhost", "127.0.0.1"],
        SESSION_COOKIE_SAMESITE="Strict",
        TEMPLATES_AUTO_RELOAD=True,
    )
    database = Path(database) if database is not None else ROOT / "data" / "workbench.sqlite3"
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database)) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS assessments (
            id TEXT PRIMARY KEY, payload TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 0
        )""")
        db.commit()

    def load(key):
        with closing(sqlite3.connect(database)) as db:
            row = db.execute("SELECT payload, revision FROM assessments WHERE id = ?",
                             (key,)).fetchone()
        if row is None:
            abort(404)
        return json.loads(row[0]), row[1]

    def persist(platform, builds, demo=False):
        key = uuid4().hex
        assessment = dict(platform=platform, builds=builds, demo=demo, notes="",
                          disposition="Open", remediation="", retest_status="Pending", logs={})
        if demo:
            assessment.update(
                notes="Synthetic sign-in scenario. The baseline excerpt contains a fake session "
                      "token. The matching retest excerpt has no token line.",
                disposition="Remediated", retest_status="Passed",
                remediation="Remove session-token values from diagnostic logs.")
            for role in ROLES:
                path = ROOT / "samples" / f"{platform}-{role}.log"
                assessment["logs"][role] = dict(name=path.name, text=path.read_text(encoding="utf-8"))
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("INSERT INTO assessments (id, payload) VALUES (?, ?)",
                       (key, json.dumps(assessment)))
        return key

    def demo_builds(platform):
        ext = "apk" if platform == "android" else "ipa"
        builds = {}
        for role in ROLES:
            path = ROOT / "samples" / f"{platform}-{role}.{ext}"
            with path.open("rb") as stream:
                builds[role] = inspect_package(stream, path.name, platform)
        return builds

    def workspace(key, home=False):
        data, revision = load(key)
        rows = compare(**data["builds"])
        findings = []
        if data["demo"]:
            findings.append(dict(title="Session token in logs", state=data["disposition"]))
        for row in rows:
            finding = dict(row)
            setting = row["setting"]
            if "uses-permission" in setting and row["setting"].endswith("/@android:name"):
                finding["title"] = "Permission · " + str(
                    row["before"] if row["state"] == "Removed" else row["after"])
            else:
                finding["title"] = setting.rsplit("/", 1)[-1].removeprefix("@android:")
            findings.append(finding)
        selected = request.args.get("finding", default=0, type=int)
        if not 0 <= selected < len(findings):
            selected = 0
        with closing(sqlite3.connect(database)) as db:
            saved = [(saved_key, json.loads(payload)) for saved_key, payload in db.execute(
                "SELECT id, payload FROM assessments ORDER BY rowid DESC")]
        return render_template(
            "index.html", saved=saved, platforms=PLATFORMS, data=data, key=key, home=home,
            findings=findings, selected=selected, revision=revision, roles=ROLES,
            dispositions=DISPOSITIONS, statuses=STATUSES, static_demo=static_demo)

    @app.context_processor
    def security_token():
        return {"csrf": session.setdefault("csrf", secrets.token_urlsafe(32))}

    @app.before_request
    def protect_post():
        if request.method == "POST":
            token = session.get("csrf")
            supplied = request.form.get("csrf", "")
            if not token or not hmac.compare_digest(token.encode(), supplied.encode()):
                abort(400, "Invalid form token. Reload the dashboard.")

    @app.after_request
    def headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'self'; form-action 'self'; "
            "frame-ancestors 'none'; base-uri 'none'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(413)
    def too_large(error):
        return render_template("error.html", message="The upload exceeds the request limit."), 413

    @app.get("/")
    def index():
        platform = request.args.get("platform", "android")
        if platform not in PLATFORMS:
            abort(404)
        demos = dict(session.get("demos", {}))
        key = demos.get(platform)
        with closing(sqlite3.connect(database)) as db:
            exists = key and db.execute("SELECT 1 FROM assessments WHERE id = ?", (key,)).fetchone()
        if not exists:
            key = persist(platform, demo_builds(platform), demo=True)
            demos[platform] = key
            session["demos"] = demos
        return workspace(key, home=True)

    @app.post("/import")
    def import_builds():
        platform = request.form.get("platform")
        if platform not in PLATFORMS:
            abort(400, "Select Android or iOS.")
        try:
            builds = {}
            for role in ROLES:
                upload = request.files.get(role)
                if not upload or not upload.filename:
                    raise ValueError(f"Select a {role} package.")
                builds[role] = inspect_package(upload.stream, display_name(upload.filename), platform)
            before, after = (builds[role]["identity"] for role in ROLES)
            if before and after and before != after:
                raise ValueError("The application identifiers differ. Select two builds of the same app.")
        except ValueError as exc:
            flash(str(exc))
            return redirect(url_for("index", platform=platform), code=303)
        return redirect(url_for("assessment", key=persist(platform, builds)), code=303)

    @app.post("/demo/<platform>")
    def demo(platform):
        if platform not in PLATFORMS:
            abort(404)
        key = persist(platform, demo_builds(platform), demo=True)
        return redirect(url_for("assessment", key=key), code=303)

    @app.get("/assessment/<key>")
    def assessment(key):
        return workspace(key)

    @app.post("/assessment/<key>")
    def save(key):
        data, revision = load(key)
        dest = url_for("assessment", key=key, finding=request.form.get("finding", type=int))
        if session.get("demos", {}).get(data["platform"]) == key and request.form.get("home"):
            dest = url_for("index", platform=data["platform"], finding=request.form.get("finding", type=int))
        if request.form.get("revision") != str(revision):
            abort(409, "This assessment changed. Reload it before saving.")
        fields = {field: request.form.get(field, "") for field in FIELDS}
        try:
            if any(len(value) > TEXT_LIMIT for value in fields.values()):
                raise ValueError("Notes and remediation are limited to 8,000 characters each.")
            if fields["disposition"] not in DISPOSITIONS or fields["retest_status"] not in STATUSES:
                raise ValueError("Choose a valid disposition and retest status.")
            for role in ROLES:
                upload = request.files.get(role + "_log")
                if upload and upload.filename:
                    content = upload.stream.read(LOG_LIMIT + 1)
                    if len(content) > LOG_LIMIT:
                        raise ValueError("Each log excerpt must be 64 KiB or smaller.")
                    content = content.decode("utf-8-sig")
                    if not content.strip() or "\x00" in content:
                        raise ValueError("Attach a nonempty UTF-8 text excerpt.")
                    data["logs"][role] = dict(name=display_name(upload.filename), text=content)
                elif request.form.get("remove_" + role):
                    data["logs"].pop(role, None)
        except UnicodeError:
            flash("Log excerpts must use UTF-8 text.")
            return redirect(dest, code=303)
        except ValueError as exc:
            flash(str(exc))
            return redirect(dest, code=303)
        data.update(fields)
        with closing(sqlite3.connect(database)) as db, db:
            updated = db.execute("UPDATE assessments SET payload = ?, revision = revision + 1 "
                                 "WHERE id = ? AND revision = ?",
                                 (json.dumps(data), key, revision))
            if updated.rowcount != 1:
                abort(409, "This assessment changed. Reload it before saving.")
        flash("Assessment saved.")
        return redirect(dest, code=303)

    @app.get("/assessment/<key>/report.md")
    def report(key):
        data, _ = load(key)
        contents = markdown_report(data)
        return send_file(io.BytesIO(contents.encode()), mimetype="text/markdown",
                         as_attachment=True, download_name=f"assessment-{key[:8]}.md")

    return app


def display_name(filename):
    return filename.replace("\\", "/").rsplit("/", 1)[-1][-255:]


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=False)
