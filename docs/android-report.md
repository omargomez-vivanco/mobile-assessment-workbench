# Mobile Assessment Workbench

Android

Synthetic demo assessment.

## Baseline build

    File: android-baseline.apk
    SHA-256: 273d6f14f3fbaad3330d391b583e271afeb634029a7459c0ed93993b2952f9c9
    App identifier: example.synthetic.review
    Metadata source: AndroidManifest.xml
    Metadata status: Available

## Retest build

    File: android-retest.apk
    SHA-256: de616332e448cd7a91f110b31564550ac163cdad0331220b308e85a070618fbb
    App identifier: example.synthetic.review
    Metadata source: AndroidManifest.xml
    Metadata status: Available

## Metadata comparison

Declared package metadata only. Retest status is analyst-recorded.

### Changed

    Setting: /manifest/application/@android:debuggable
    Baseline (AndroidManifest.xml): true
    Retest (AndroidManifest.xml): false

### Changed

    Setting: /manifest/application/@android:usesCleartextTraffic
    Baseline (AndroidManifest.xml): true
    Retest (AndroidManifest.xml): false

### Changed

    Setting: /manifest/application/activity[@android:name='.ReviewActivity']/@android:exported
    Baseline (AndroidManifest.xml): true
    Retest (AndroidManifest.xml): false

### Removed

    Setting: /manifest/uses-permission[@android:name='android.permission.CAMERA']/@android:name
    Baseline (AndroidManifest.xml): android.permission.CAMERA
    Retest (AndroidManifest.xml): Not declared

### Unchanged

    Setting: /manifest/application/@android:networkSecurityConfig
    Baseline (AndroidManifest.xml): Not declared
    Retest (AndroidManifest.xml): Not declared

### Unchanged

    Setting: /manifest/application/activity[@android:name='.ReviewActivity']/intent-filter (count)
    Baseline (AndroidManifest.xml): 0
    Retest (AndroidManifest.xml): 0

### Unchanged

    Setting: /manifest/uses-permission[@android:name='android.permission.INTERNET']/@android:name
    Baseline (AndroidManifest.xml): android.permission.INTERNET
    Retest (AndroidManifest.xml): android.permission.INTERNET

### Unchanged

    Setting: /manifest/uses-sdk/@android:targetSdkVersion
    Baseline (AndroidManifest.xml): 34
    Retest (AndroidManifest.xml): 34

## Notes

    Synthetic sign-in scenario. The baseline excerpt contains a fake session token. The matching retest excerpt has no token line.

## Disposition

    Remediated

## Remediation

    Remove session-token values from diagnostic logs.

## Retest status

    Passed

## Runtime evidence

### Baseline excerpt

    android-baseline.log

    12:00:00 INFO scenario=sign-in result=success
    12:00:00 DEBUG session_token=FAKE-DEMO-TOKEN-0000
    12:00:01 INFO scenario=sign-in complete

### Retest excerpt

    android-retest.log

    12:00:00 INFO scenario=sign-in result=success
    12:00:01 INFO scenario=sign-in complete
