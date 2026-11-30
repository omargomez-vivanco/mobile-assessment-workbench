"""Render saved evidence as literal Markdown."""

from review import compare

PLATFORMS = {"android": "Android", "ios": "iOS"}
FIELDS = ("notes", "disposition", "remediation", "retest_status")
ROLES = ("baseline", "retest")


def markdown_report(data):
    def block(text):
        # Indent each line so imported text remains literal Markdown.
        return "\n".join("    " + line for line in str(text).splitlines() or [""])

    lines = ["# Mobile Assessment Workbench", "", PLATFORMS[data["platform"]], ""]
    if data["demo"]:
        lines += ["Synthetic demo assessment.", ""]
    for role in ROLES:
        build = data["builds"][role]
        lines += [f"## {role.title()} build", "", block(
            f"File: {build['filename']}\nSHA-256: {build['sha256']}\n"
            f"App identifier: {build['identity'] or 'Unavailable'}\n"
            f"Metadata source: {build['path']}\n"
            f"Metadata status: {build['error'] or 'Available'}"), ""]
    lines += ["## Metadata comparison", "",
              "Declared package metadata only. Retest status is analyst-recorded.", ""]
    rows = compare(**data["builds"])
    if not rows:
        lines += ["No comparable settings were extracted.", ""]
    for row in rows:
        lines += [f"### {row['state']}", "", block(
            f"Setting: {row['setting']}\n"
            f"Baseline ({data['builds']['baseline']['path']}): {row['before']}\n"
            f"Retest ({data['builds']['retest']['path']}): {row['after']}"), ""]
    for field in FIELDS:
        lines += [f"## {field.replace('_', ' ').capitalize()}", "",
                  block(data[field] or "Not recorded"), ""]
    lines += ["## Runtime evidence", ""]
    for role in ROLES:
        log = data["logs"].get(role)
        lines += [f"### {role.title()} excerpt", "",
                  block(f"{log['name']}\n\n{log['text']}") if log else "No excerpt attached.", ""]
    return "\n".join(lines)
