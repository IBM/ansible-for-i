# Integration Tests for role_sync_apply_individual_ptfs_local

This directory contains integration tests for the `sync_apply_individual_ptfs_local` role.

## Overview

The tests are organized into two main categories:
- **Positive Tests** (`positive_tests.yml`): Verify successful operations
- **Negative Tests** (`negative_tests.yml`): Verify proper error handling

## Prerequisites

Before running these tests, you need to:

1. **IBM i Target System**: A running IBM i system configured in your Ansible inventory
   - The system must be accessible via SSH
   - Python 3 must be installed on the IBM i system
   - Proper user permissions for PTF operations

2. **Test Variables**:
   - `test_ptf_id`: PTF `SJ08667` is a small PTF for 7.6 release (replace if needed)
   - `test_credentials` (used for the initial cloud download) is **derived automatically** in
     `tasks/main.yml` from the IBM i test host using `ibmi_facts`; no manual edit or Jenkins
     parameter is needed. It is only derived when a TC that downloads a PTF will run:
     - `machine_model`, `machine_type`, `serial_number`: `system_status` fact
       (`MACHINE_MODEL`, `MACHINE_TYPE`, `SERIAL_NUMBER`)
     - `country`: `system_values` fact `QCNTRYID`
   - PTF product and release are automatically extracted from download results

3. **Network Access**: Control node needs internet access to download PTFs from IBM's cloud

4. **Dependencies**: The following roles must be available:
   - `check_ptf`: Used to verify PTF status
   - `load_ptf`: Used to load PTFs
   - `load_apply_ptfs`: Used by the role under test

## Test Coverage

### Positive Tests

| TC | Description | BAT |
|----|-------------|-----|
| PTC01 | Sync and apply single PTF with delete=false | — |
| PTC02 | Apply already loaded PTF (load_ptf role first, then role under test) | — |
| PTC03 | Sync and apply single PTF with delete=true | — |
| PTC04 | Permanent apply with delayed option (skipped by default — cannot be removed) | — |
| PTC05 | Immediate temporary apply (*TEMP + *IMMDLY) | — |

### Negative Tests

| TC | Description | BAT |
|----|-------------|-----|
| NTC01 | Missing PTF files — sync_fail_list must be non-empty | — |
| NTC02 | Empty not_loaded_list and already_loaded_list — role handles gracefully | ✓ |

**BAT** = included in the Jenkins Build Acceptance Test run via `bat_execute.yml`.
Only NTC02 is in BAT (no IBM i side-effects). All other TCs require a live IBM i system.

## Running the Tests

Run these tests with `ansible-test integration`, which sets up the collection
environment, loads `tests/integration/integration_config.yml`, and injects its
variables into the test playbook.

`ansible-test integration` does not accept `-e` extra-vars on the command line.
To select or skip TCs, write `tc_execute` or `tc_skip` into
`tests/integration/integration_config.yml` before the run.

### Run All Tests
```bash
ansible-test integration role_sync_apply_individual_ptfs_local
```

### Run BAT TCs Only
```yaml
# tests/integration/integration_config.yml
tc_execute:
  - NTC02
```
```bash
ansible-test integration role_sync_apply_individual_ptfs_local
```

### Run Specific TCs
```yaml
# tests/integration/integration_config.yml
tc_execute:
  - PTC01
  - PTC03
```
```bash
ansible-test integration role_sync_apply_individual_ptfs_local
```

### Skip Specific TCs
```yaml
# tests/integration/integration_config.yml
tc_skip:
  - PTC04
  - PTC05
```
```bash
ansible-test integration role_sync_apply_individual_ptfs_local
```

## Expected Results

### Positive Tests
All tests should pass when:
- The IBM i test host has EFD entitlement for the PTF (credentials are derived from the host)
- The IBM i target system is accessible
- Proper permissions are configured
- Dependencies (check_ptf, load_ptf, load_apply_ptfs roles) are available

### Negative Tests
All tests should properly handle errors and:
- Return appropriate error messages
- Define all expected return variables
- Not cause the playbook to crash unexpectedly

## Role Return Variables

The role returns the following variables (all should be defined after execution):

- `sync_apply_individual_ptfs_local_load_success_list`: List of successfully loaded PTFs
- `sync_apply_individual_ptfs_local_load_fail_list`: List of PTFs that failed to load
- `sync_apply_individual_ptfs_local_load_fail_dict`: Dictionary of load failures with details
- `sync_apply_individual_ptfs_local_apply_fail_with_requisite_list`: List of PTFs that failed due to requisites
- `sync_apply_individual_ptfs_local_apply_fail_dict`: Dictionary of apply failures with details
- `sync_apply_individual_ptfs_local_requisite_list`: List of requisite PTFs identified
- `sync_apply_individual_ptfs_local_apply_success_list`: List of successfully applied PTFs
- `sync_apply_individual_ptfs_local_apply_fail_list`: List of PTFs that failed to apply

## Key Features

- **Real PTF Download**: Uses `ibmi_download_fix_from_cloud` module to download actual PTF files
- **Automatic PTF Details**: Product and release information extracted from download results
- **Proper Cleanup**: Each test case removes the PTF after testing for reusability
- **Test Ordering**: TC01 uses delete=false to preserve files for TC02's already-loaded test

## Notes

- PTF files are downloaded once at the beginning and reused across test cases
- Each test case removes the PTF after completion to allow the same PTF to be used again
- The `aliases` file marks these tests as `unsupported` for automated CI/CD runs
- Tests run against an actual IBM i system (not localhost)

## Integration with ibmi_download_fix_from_cloud

This role is typically used in conjunction with the `ibmi_download_fix_from_cloud` module:

1. Use `ibmi_download_fix_from_cloud` to download PTFs to the control node
2. Use `check_ptf` role to determine which PTFs need to be loaded/applied
3. Use `sync_apply_individual_ptfs_local` role to transfer and apply the PTFs

See the example playbook at `usecases/fix_management/download_cloud_apply_individual_ptfs_local.yml` for the complete workflow.

## Troubleshooting

If tests fail:

1. **Connection Issues**:
   - Verify SSH connectivity to the IBM i system
   - Check that Python 3 is installed and accessible
   - Verify user permissions

2. **PTF Download Issues**:
   - Ensure control node has internet access
   - Verify the test host has EFD entitlement (credentials are derived from it by `ibmi_facts`)
   - Check entitlement for the PTF

3. **PTF Issues**:
   - Verify PTF ID is valid for your system
   - Check that products are installed on the target system
   - Ensure PTF is compatible with system release

4. **Role Dependencies**:
   - Verify `check_ptf` role is available
   - Verify `load_ptf` role is available
   - Verify `load_apply_ptfs` role is available
   - Check role paths in ansible.cfg

5. **Permission Issues**:
   - Ensure user has authority to load/apply PTFs
   - Check library permissions (default is QGPL)
   - Verify file system permissions on target

## TODO Items

The following need to be confirmed before running tests:
- [ ] `test_ptf_id`: PTF `SJ08667` is a small PTF for 7.6 release (replace if needed)
- [ ] Configure IBM i target system in inventory
- [ ] Ensure dependent roles (check_ptf, load_ptf, load_apply_ptfs) are available

## Example Test Execution

```bash
ansible-test integration role_sync_apply_individual_ptfs_local
