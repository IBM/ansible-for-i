# Integration Tests for ibmi_download_fix_from_cloud_status Module

This directory contains integration tests for the `ibmi_download_fix_from_cloud_status` module.

## Overview

The tests are organized into two main categories:
- **Positive Tests** (`positive_tests.yml`): Verify successful status-check operations (STPCT01–STPCT09)
- **Negative Tests** (`negative_tests.yml`): Verify proper error handling (STNTC01–STNTC04)

Most positive tests are **offline** — they seed the SQLite database and sentinel/XML
files manually and call the module without touching the EFD API.  Only STPCT09 is online.

## Prerequisites

Before running these tests, you need to:

1. **Test Variables**:
   - `test_credentials` is **derived automatically** in `tasks/main.yml` from the IBM i test
     host using `ibmi_facts`; no manual edit or Jenkins parameter is needed:
     - `machine_model`, `machine_type`, `serial_number`: `system_status` fact
       (`MACHINE_MODEL`, `MACHINE_TYPE`, `SERIAL_NUMBER`)
     - `country`: `system_values` fact `QCNTRYID`

2. **sqlite3**: The `sqlite3` command-line tool must be available on the control node
   (used by offline TCs to seed the test databases).

3. **Network Access** (STPCT09 only): The control node must reach IBM's EFD cloud API.

4. **Valid Entitlement** (STPCT09 only): The machine credentials must have entitlement
   for the PTF being tested (`SJ08667` by default).

## Test Coverage

### Positive Tests

| TC | Description | BAT | Type |
|----|-------------|-----|------|
| STPCT01 | No pending records → empty status_list, changed=false | ✓ | Offline |
| STPCT02 | DOWNLOADING→DOWNLOADED *SAVF via transaction_list; Q*.FILE/Q*.MBR symlinks + single_ptf_info | ✓ | Offline |
| STPCT03 | DOWNLOADING→DOWNLOADED *SAVF via DB scan (no transaction_list) | ✓ | Offline |
| STPCT04 | DOWNLOADING→DOWNLOADED *SAVF with co-req (SJ11231+SJ11230) — 2 single_ptf_info rows | ✓ | Offline |
| STPCT05 | PREPARING with unexpired process_time — Pass A skipped, msg contains "not elapsed" | ✓ | Offline |
| STPCT06 | Already-DOWNLOADED row returned as-is, changed=false | ✓ | Offline |
| STPCT07 | Already-FAILED row returned as-is, changed=false | ✓ | Offline |
| STPCT08 | Batch still in progress (no sentinel) — DOWNLOADING, changed=false | ✓ | Offline |
| STPCT09 | Full *IMAGE async lifecycle: PREPARING→DOWNLOADING→DOWNLOADED; .BIN file verified | LONG | **Online** |

### Negative Tests

| TC | Description | BAT |
|----|-------------|-----|
| STNTC01 | Missing required parameter: credentials | ✓ |
| STNTC02 | Incomplete credentials dict (missing serial_number/country) | ✓ |
| STNTC03 | transaction_list with no DB row and no directory — synthesized minimal row, no crash | ✓ |
| STNTC04 | Invalid strict_size value | ✓ |

**LONG** = long-running; requires EFD ISO build + image file download. Excluded from BAT.

## Fake XML Descriptor Format (Offline Tests)

Offline tests create `.dd.xml` files that match the real EFD XML structure so that
`build_savf_ptf_info()` can parse them. The required structure is:

```xml
<?xml version="1.0" encoding="ASCII"?>
<sdd-dd:DeploymentDescriptor
    xmlns:sdd-common="http://docs.oasis-open.org/sdd/ns/common"
    xmlns:sdd-dd="http://docs.oasis-open.org/sdd/ns/deploymentDescriptor"
    schemaVersion="1.0">
  <sdd-dd:InstallableUnit id="ID001" targetResourceRef="ID002">
    <sdd-dd:Identity softwareID="5770SS1">          <!-- → product -->
      <sdd-common:Name>PTFID SAVF</sdd-common:Name> <!-- .split()[0] → ptf_id -->
      <sdd-common:Version>V7R6M0</sdd-common:Version> <!-- → release -->
    </sdd-dd:Identity>
  </sdd-dd:InstallableUnit>
</sdd-dd:DeploymentDescriptor>
```

## Running the Tests

`ansible-test integration` does not accept `-e` extra-vars on the command line.
To select or skip TCs, write `tc_execute` or `tc_skip` into
`tests/integration/integration_config.yml` before the run — `ansible-test` loads
that file automatically and injects its contents into the test playbook.

### Run All Tests
```bash
ansible-test integration ibmi_download_fix_from_cloud_status
```

### Run BAT TCs Only
```yaml
# tests/integration/integration_config.yml
tc_execute:
  - STPCT01
  - STPCT02
  - STPCT03
  - STPCT04
  - STPCT05
  - STPCT06
  - STPCT07
  - STPCT08
  - STNTC01
  - STNTC02
  - STNTC03
  - STNTC04
```
```bash
ansible-test integration ibmi_download_fix_from_cloud_status
```

### Run Specific TCs
```yaml
# tests/integration/integration_config.yml
tc_execute:
  - STPCT02
  - STPCT04
```
```bash
ansible-test integration ibmi_download_fix_from_cloud_status
```

### Skip Specific TCs
```yaml
# tests/integration/integration_config.yml
tc_skip:
  - STPCT09
```
```bash
ansible-test integration ibmi_download_fix_from_cloud_status
```

## Notes

- All tests run on `localhost` (the Ansible control node) using `delegate_to: localhost`
- Each TC defines its own directory variable (e.g. `test_download_dir_stpct02`) and
  database variable (e.g. `test_db_stpct02`) derived from global bases, and cleans up
  after itself
- The `aliases` file marks these tests as `shippable/posix/group4` for CI grouping

## Troubleshooting

If offline tests fail:
1. Verify `sqlite3` is installed on the control node
2. Check that `/tmp` is writable on the control node
3. Review the task output — each TC prints its full result via `debug`

If STPCT09 fails:
1. Verify machine credentials and EFD entitlement for `SJ08667`
2. Check network connectivity to the IBM EFD cloud API
3. Increase `retries` if the EFD ISO build is taking longer than expected
4. Check `_meta/efd_*.log` in the download directory for EFD API response details

## Notes on credentials

The test host must have EFD entitlement for the PTFs under test (STPCT09). The machine
credentials are read from the test host, so the tests must run with the IBM i as `testhost`
(as `ansible-test integration` does in Jenkins). If the host's `QCNTRYID` does not match
the country its entitlement is registered under, STPCT09 entitlement checks will fail.
