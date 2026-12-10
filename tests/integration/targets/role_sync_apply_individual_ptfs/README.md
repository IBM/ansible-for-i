# Integration Tests for role_sync_apply_individual_ptfs

This directory contains integration tests for the `sync_apply_individual_ptfs` role.

## Overview

The role copies PTF save files (and cover letters) from a **repo server** to an IBM i
**target** with `ibmi_synchronize_files`, then loads and applies them.

The tests are organized into two main categories:
- **Positive Tests** (`positive_tests.yml`): Verify successful operations (PTC01–PTC03)
- **Negative Tests** (`negative_tests.yml`): Verify proper error handling (NTC01–NTC02)

The PTF is downloaded from the IBM EFD cloud with `ibmi_download_fix_from_cloud` onto the
repo server before the positive tests run.

## Test Topology

| Role | Host | Selected by |
|------|------|-------------|
| Target (loads and applies the PTF) | the IBM i `testhost` in the inventory | inventory |
| Repo server (downloads and holds the save file, runs `ibmi_synchronize_files`) | `localhost` (the Linux ansible control node) | `repo_server` (optional, default `localhost`) |

`tasks/main.yml` reads `repo_server` once into the fact `test_repo_server`. That fact is used for
`delegate_to` on the download and for `sync_apply_individual_ptfs_src_host`, so these are the
only places to change for a different repo server.

Only the `localhost` repo server is covered at present.

**TODO:** add a case with a separate IBM i repo server. That needs a second IBM i node: the
repo-server host must be added to the inventory (or with `add_host`), the download task must run
there, and the file path will then be under `/qsys.lib` (cover letter taken from `QAPZCOVER`
instead of the `.MBR` file next to the save file).

## Prerequisites

1. **IBM i Target System**: Defined as `testhost` in the inventory.
   - Accessible via SSH, with Python 3 installed
   - Authority to load and apply PTFs

2. **Repo server (`localhost`)**
   - Internet access to IBM's EFD cloud API
   - `paramiko` installed for the python interpreter used on the repo server
   - SSH key access to the IBM i target as the inventory user. The user must be set with
     `ansible_ssh_user` (as in the Jenkins inventory): `ibmi_synchronize_files` does not read
     `ansible_user`. The private key must be an RSA key in the legacy PEM format.
     `tasks/main.yml` passes `ibmi_ssh_private_key_file` from
     `integration_config.yml` (set by Jenkins from the `ibmi-ssh-key` credential) to every
     `ibmi_synchronize_files` call through `module_defaults`. If it is not set, the module default
     `~/.ssh/id_rsa` is used.

3. **Test variables**
   - `test_ptf_id`: PTF `SJ08667` is a small PTF for 7.6 release (replace if needed). It is the
     same PTF as in `role_sync_apply_individual_ptfs_local`.
   - `test_credentials` is **derived automatically** in `tasks/main.yml` from the IBM i test host
     using `ibmi_facts`; no manual edit or Jenkins parameter is needed. It is only derived when a
     PTC will run:
     - `machine_model`, `machine_type`, `serial_number`: `system_status` fact
       (`MACHINE_MODEL`, `MACHINE_TYPE`, `SERIAL_NUMBER`)
     - `country`: `system_values` fact `QCNTRYID`
   - PTF product and release are automatically extracted from download results

4. **Valid Entitlement**: The test host must have EFD entitlement for the PTF.

5. **Dependencies**: The roles `check_ptf`, `load_ptf` and `load_apply_ptfs` must be available.

## Test Coverage

### Positive Tests

| TC | Description | BAT |
|----|-------------|-----|
| PTC01 | Sync and apply single PTF with delete=false (save file kept on target) | — |
| PTC02 | Apply already loaded PTF (save file copied and loaded first, role under test applies it) | — |
| PTC03 | Sync and apply single PTF with delete=true (save file removed from target) | — |

### Negative Tests

| TC | Description | BAT |
|----|-------------|-----|
| NTC01 | Missing PTF file on the repo server — `sync_fail_list` reports it | — |
| NTC02 | Empty not_loaded_list and already_loaded_list — role handles gracefully | ✓ |

**BAT** = included in the Jenkins Build Acceptance Test run via `bat_execute.yml`.
Only NTC02 is in BAT (no cloud download, no file transfer, no IBM i side-effects).

Each PTC removes the PTF from the target afterwards (and the cover letter or kept save file it
left in `QGPL`), and the downloaded files are removed from the repo server at the end.

## Running the Tests

`ansible-test integration` does not accept `-e` extra-vars on the command line.
To select or skip TCs, write `tc_execute` or `tc_skip` into
`tests/integration/integration_config.yml` before the run.

### Run All Tests
```bash
ansible-test integration role_sync_apply_individual_ptfs
```

### Run BAT TCs Only
```yaml
# tests/integration/integration_config.yml
tc_execute:
  - NTC02
```
```bash
ansible-test integration role_sync_apply_individual_ptfs
```

### Run Specific TCs
```yaml
# tests/integration/integration_config.yml
tc_execute:
  - PTC01
  - PTC03
```

### Skip Specific TCs
```yaml
# tests/integration/integration_config.yml
tc_skip:
  - PTC02
```

### Select the Repo Server and SSH Key
```yaml
# tests/integration/integration_config.yml (both optional)
repo_server: localhost
ibmi_ssh_private_key_file: /path/to/id_rsa
```

## Notes

- The cloud download runs on the repo server through `delegate_to: "{{ test_repo_server }}"`.
- The cloud download is done once, and is reused by all PTCs.
- PTCs are independent of each other; PTC02 copies the save file itself rather than relying on
  PTC01 having kept it.
- The `aliases` file marks these tests as `shippable/posix/group4`, as for
  `role_sync_apply_individual_ptfs_local`.

## Troubleshooting

1. **Transfer failures** (`sync_fail_list`/`sync_coverletter_fail_list` not empty):
   - Check `paramiko` is installed for the repo server's python interpreter
   - Check the SSH key is an RSA key in legacy PEM format and is accepted by the IBM i target
   - For an IBM i 7.6 target the paramiko level may need updating (see the collection README)
2. **PTF download issues**: check internet access and EFD entitlement of the test host.
3. **Load/apply issues**: check the PTF's product is installed and the user has authority.
