# Mobile Assessment Workbench

iOS

Synthetic demo assessment.

## Baseline build

    File: ios-baseline.ipa
    SHA-256: ef3f2619ee7312298f67d72751eb9f9af30eda8fac7712511dac6147ad84a518
    App identifier: example.synthetic.review
    Metadata source: Payload/Synthetic.app/Info.plist
    Metadata status: Available

## Retest build

    File: ios-retest.ipa
    SHA-256: 91f873dd8c4462ad3713767708d4fd7ec1f7199c5ab97e54aeff09b323f1f2e2
    App identifier: example.synthetic.review
    Metadata source: Payload/Synthetic.app/Info.plist
    Metadata status: Available

## Metadata comparison

Declared package metadata only. Retest status is analyst-recorded.

### Changed

    Setting: /NSAppTransportSecurity/NSAllowsArbitraryLoads
    Baseline (Payload/Synthetic.app/Info.plist): True
    Retest (Payload/Synthetic.app/Info.plist): False

### Removed

    Setting: /NSMicrophoneUsageDescription
    Baseline (Payload/Synthetic.app/Info.plist): Record a demo note.
    Retest (Payload/Synthetic.app/Info.plist): Not declared

### Unchanged

    Setting: /NSAppTransportSecurity
    Baseline (Payload/Synthetic.app/Info.plist): Declared (dictionary)
    Retest (Payload/Synthetic.app/Info.plist): Declared (dictionary)

### Unchanged

    Setting: /NSAppTransportSecurity/NSAllowsArbitraryLoadsForMedia
    Baseline (Payload/Synthetic.app/Info.plist): Not declared
    Retest (Payload/Synthetic.app/Info.plist): Not declared

### Unchanged

    Setting: /NSAppTransportSecurity/NSAllowsArbitraryLoadsInWebContent
    Baseline (Payload/Synthetic.app/Info.plist): Not declared
    Retest (Payload/Synthetic.app/Info.plist): Not declared

### Unchanged

    Setting: /NSAppTransportSecurity/NSAllowsLocalNetworking
    Baseline (Payload/Synthetic.app/Info.plist): Not declared
    Retest (Payload/Synthetic.app/Info.plist): Not declared

### Unchanged

    Setting: /NSAppTransportSecurity/NSExceptionDomains
    Baseline (Payload/Synthetic.app/Info.plist): Not declared
    Retest (Payload/Synthetic.app/Info.plist): Not declared

### Unchanged

    Setting: /NSCameraUsageDescription
    Baseline (Payload/Synthetic.app/Info.plist): Scan a demo receipt.
    Retest (Payload/Synthetic.app/Info.plist): Scan a demo receipt.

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

    ios-baseline.log

    12:00:00 INFO scenario=sign-in result=success
    12:00:00 DEBUG session_token=FAKE-DEMO-TOKEN-0000
    12:00:01 INFO scenario=sign-in complete

### Retest excerpt

    ios-retest.log

    12:00:00 INFO scenario=sign-in result=success
    12:00:01 INFO scenario=sign-in complete
