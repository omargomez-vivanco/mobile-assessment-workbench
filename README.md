# Mobile Assessment Workbench

A standalone local Flask dashboard for comparing two builds of the same Android or iOS app. It saves extracted evidence, analyst review fields, and attached excerpts to `data/workbench.sqlite3`. Its packages, dependencies, and assessment data live in this folder.

## Windows PowerShell setup

Use Python 3.11 or later. Run these commands from PowerShell. If your Python install exposes `python` instead of the Windows `py` launcher, use `python -m venv .venv` on the second line.

```powershell
Set-Location 'C:\Users\puent\Downloads\mobile-assessment-workbench'
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Open [http://127.0.0.1:5000/](http://127.0.0.1:5000/). Stop the server with Ctrl+C. Dependency installation may require internet access. The running dashboard uses loopback and local files.

## Review a build pair

1. Choose **Android** for two APKs or **iOS** for two IPAs. Select the older build as **Baseline** and the follow-up build as **Retest**.
2. Review the comparison. Each row gives the setting path and both values. The source file for each value is in its column header and the report.
3. Record analyst notes, disposition, remediation, and retest status. Attach a UTF-8 log excerpt to either build, then select **Save review and evidence**.
4. Select **Download saved Markdown report**. It includes build names, SHA-256 hashes, metadata provenance and changes, review fields, and excerpts.

Android evidence comes from the root `AndroidManifest.xml` in text or compiled binary format. It covers permission declarations, explicit component export flags and intent-filter counts, target SDK, debuggable status, cleartext traffic, and the network security config reference. iOS evidence comes from the unique top-level app's `Payload/<name>.app/Info.plist` in XML or binary format. It covers declared privacy usage descriptions and ATS keys, including nested exception domains.

**Not declared** means the relevant declaration was omitted from readable metadata. **Unavailable** covers missing, ambiguous, or unreadable metadata. Resource references remain unresolved. Findings describe package declarations and excerpts. Effective platform defaults, resource files such as Android network security configs, localized iOS strings, signing, and runtime behavior are outside the static review.

## Try the samples

Choose **Android demo** or **iOS demo** on the dashboard. Both demos load a matching synthetic sign-in scenario. The baseline excerpt contains `FAKE-DEMO-TOKEN-0000` and the retest excerpt omits the token. The prefilled analyst review shows how to record the result and export both excerpts.

To exercise the import and attachment forms manually, use the baseline/retest APKs or IPAs and matching `.log` files in `samples/`. The metadata-only archives are synthetic fixtures for review. Recreate them with `.\.venv\Scripts\python.exe samples\generate.py`.

## Limits and tests

The dashboard reads only the selected metadata member and computes a package hash. It does not extract archive paths or execute package contents. Limits are 64 MiB per package, 512 MiB total declared expanded size, 15,000 members, 2 MiB per metadata entry, and 64 KiB per attached excerpt. Assessment data and excerpts are stored as local plaintext.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The suite exercises compiled Android manifests, both iOS plist formats, unavailable metadata, archive limits, both demo and import flows, and Markdown reports.

The binary Android reader follows the [Android Open Source Project resource format](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/libs/androidfw/include/androidfw/ResourceTypes.h).
