# Integration Tests for ibmi_download_fix_from_cloud Module

This directory contains integration tests for the `ibmi_download_fix_from_cloud` module.

## Overview

The tests are organized into two main categories:
- **Positive Tests** (`positive_tests.yml`): Verify successful operations (PTC01–PTC12)
- **Negative Tests** (`negative_tests.yml`): Verify proper error handling (NTC01–NTC11)

## Prerequisites

Before running these tests, you need to:

1. **Update Test Variables**: Replace placeholder values with actual test data:
   - `test_ptf_id`: `SJ08667` is a small PTF for 7.6 release (replace if needed)
   - `test_group_ptf_id`: `SF99960` is used for *IMAGE PTF group tests (PTC11, PTC12)
   - `test_credentials` is **derived automatically** in `tasks/main.yml` from the IBM i test
     host using `ibmi_facts`; no manual edit or Jenkins parameter is needed:
     - `machine_model`, `machine_type`, `serial_number`: `system_status` fact
       (`MACHINE_MODEL`, `MACHINE_TYPE`, `SERIAL_NUMBER`)
     - `country`: `system_values` fact `QCNTRYID`

2. **Network Access**: Ensure the control node has internet access to IBM's Electronic Fix
   Delivery (EFD) cloud API.

3. **Valid Entitlement**: The machine credentials must have valid entitlement for the PTFs
   being tested.

4. **sqlite3**: The `sqlite3` command-line tool must be available on the control node for
   the DB-verification steps in PTC07, PTC08, PTC11.

## Test Coverage

### Positive Tests

| TC | Description | BAT |
|----|-------------|-----|
| PTC01 | Preview operation (no download) | ✓ |
| PTC02 | Validate operation (entitlement check, no download) | ✓ |
| PTC03 | Sync *SAVF download without requisites | ✓ |
| PTC04 | Sync *SAVF download with requisites | — |
| PTC05 | Download to existing directory (clean_directory=false) | — |
| PTC06 | Download with clean_directory=true | — |
| PTC07 | Async *SAVF (wait=false) — polls status until DOWNLOADED | — |
| PTC08 | Sync *SAVF with use_repo_db=true — DB records verified | ✓ |
| PTC09 | Async *IMAGE individual PTF (wait=false) — polls until DOWNLOADED | LONG |
| PTC10 | Sync *IMAGE individual PTF (wait=true) — .BIN file verified | LONG |
| PTC11 | Async *IMAGE PTF group SF99960 (wait=false) — polls until DOWNLOADED | LONG |
| PTC12 | Sync *IMAGE PTF group SF99960 (wait=true) — .BIN(s) + readme + group_level | LONG |

### Negative Tests

| TC | Description | BAT |
|----|-------------|-----|
| NTC01 | Invalid credentials (entitlement fails) | — |
| NTC02 | Missing required parameter: ptf_id | ✓ |
| NTC03 | Missing required parameter: credentials | ✓ |
| NTC04 | Missing required parameter: directory | ✓ |
| NTC05 | Invalid operation value | ✓ |
| NTC06 | Invalid directory path (permission denied) | — |
| NTC07 | Incomplete credentials dict | — |
| NTC08 | Empty PTF ID | — |
| NTC09 | Invalid boolean value for include_requisites | — |
| NTC10 | wait=false with use_repo_db=false rejected | ✓ |
| NTC11 | delivery_format=*IMAGE with operation=preview rejected | ✓ |

**LONG** = long-running tests requiring EFD ISO build + image file download; excluded from BAT.
Run in overnight CI or manually.

## *IMAGE .BIN Volume Count

A PTF group download typically produces one `.BIN` image volume, but may produce more
than one for large groups. Tests assert `>= 1` `.BIN` entry in `download_list`.

## Running the Tests

`ansible-test integration` does not accept `-e` extra-vars on the command line.
To select or skip TCs, write `tc_execute` or `tc_skip` into
`tests/integration/integration_config.yml` before the run — `ansible-test` loads
that file automatically and injects its contents into the test playbook.

### Run All Tests
```bash
ansible-test integration ibmi_download_fix_from_cloud
```

### Run BAT TCs Only
```yaml
# tests/integration/integration_config.yml
tc_execute:
  - PTC01
  - PTC02
  - PTC03
  - PTC08
  - NTC02
  - NTC03
  - NTC04
  - NTC05
  - NTC10
  - NTC11
```
```bash
ansible-test integration ibmi_download_fix_from_cloud
```

### Run Specific TCs
```yaml
# tests/integration/integration_config.yml
tc_execute:
  - PTC07
  - PTC08
```
```bash
ansible-test integration ibmi_download_fix_from_cloud
```

### Skip Specific TCs
```yaml
# tests/integration/integration_config.yml
tc_skip:
  - PTC11
  - PTC12
```
```bash
ansible-test integration ibmi_download_fix_from_cloud
```

## Async Test Behaviour (PTC07, PTC09, PTC11)

These tests start a background download with `wait=false`, assert the immediate return
status, then poll `ibmi_download_fix_from_cloud_status` in their `always:` block until
the download reaches `DOWNLOADED` or `FAILED` before cleaning up the directory.
This ensures no background processes are left writing to directories that have been removed.

## Notes

- All tests run on `localhost` (the Ansible control node) using `delegate_to: localhost`
- Each TC sets its own directory variable (e.g. `test_download_dir_ptc07`) derived from
  the global `test_download_dir` base, and cleans up after itself
- The `aliases` file marks these tests as `shippable/posix/group4` for CI grouping

## Troubleshooting

If tests fail:
1. Verify your machine credentials are correct and have valid entitlement
2. Check network connectivity to IBM's EFD cloud API
3. Ensure the PTF ID exists and is available for download
4. Review the test output for specific error messages
5. Check that you have sufficient disk space for PTF downloads
6. For async tests (PTC07, PTC09, PTC11), check the `_meta/efd_*.log` file in the
   download directory for EFD API response details

## Notes on credentials

The test host must have EFD entitlement for the PTFs under test. The machine credentials
are read from the test host, so the tests must run with the IBM i as `testhost`
(as `ansible-test integration` does in Jenkins). If the host's `QCNTRYID` does not match
the country its entitlement is registered under, entitlement checks will fail.
