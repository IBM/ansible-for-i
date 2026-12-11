# Integration Tests for role_sync_apply_ptf_group

This directory contains integration tests for the `sync_apply_ptf_group` role.

## Overview

The role copies the image files (`.BIN` volumes and `.TXT` order information) of a PTF group from a
**repo server** to an IBM i **target** with `ibmi_synchronize_files`, then applies the group with
`ibmi_fix_imgclg` (image catalog).

The tests are organized into two main categories:
- **Positive Tests** (`positive_tests.yml`): PTC01
- **Negative Tests** (`negative_tests.yml`): NTC01–NTC02

PTC01 downloads a PTF group virtual image from the IBM EFD cloud with
`ibmi_download_fix_from_cloud` (`delivery_format='*IMAGE'`, `wait=true`) onto the repo server, and
then runs the role. Because the download and the apply of a PTF group are long running, there is
only one positive TC and it is not part of BAT.

## Test Topology

| Role | Host | Selected by |
|------|------|-------------|
| Target (receives and applies the group) | the IBM i `testhost` in the inventory | inventory |
| Repo server (downloads and holds the images, runs `ibmi_synchronize_files`) | `localhost` (the Linux ansible control node) | `repo_server` (optional, default `localhost`) |

`tasks/main.yml` reads `repo_server` once into the fact `test_repo_server`. That fact is used for
`delegate_to` on the download and for `sync_apply_ptf_group_src_host`.

Only the `localhost` repo server is covered at present.

**TODO:** add a case with a separate IBM i repo server. That needs a second IBM i node.

## Prerequisites

1. **IBM i Target System**: Defined as `testhost` in the inventory.
   - Accessible via SSH, with Python 3 installed
   - Authority to apply PTFs (PTC01), and to work with image catalogs

2. **Repo server (`localhost`)**
   - Internet access to IBM's EFD cloud API and enough free space in `/tmp` for the group images
   - `paramiko` installed for the python interpreter used on the repo server
   - SSH key access to the IBM i target as the inventory user. The user must be set with
     `ansible_ssh_user` (as in the Jenkins inventory): `ibmi_synchronize_files` does not read
     `ansible_user`. The private key must be an RSA key in the legacy PEM format.
     `tasks/main.yml` passes `ibmi_ssh_private_key_file` from `integration_config.yml`
     (set by Jenkins from the `ibmi-ssh-key` credential) to every `ibmi_synchronize_files`
     call through `module_defaults`. If it is not set, the module default `~/.ssh/id_rsa` is used.

3. **Test variables** (all set automatically in `tasks/main.yml`, only when PTC01 will run)
   - `test_credentials` is **derived** from the IBM i test host using `ibmi_facts`; no manual edit or
     Jenkins parameter is needed:
     - `machine_model`, `machine_type`, `serial_number`: `system_status` fact
       (`MACHINE_MODEL`, `MACHINE_TYPE`, `SERIAL_NUMBER`)
     - `country`: `system_values` fact `QCNTRYID`
   - `test_ptf_group` is chosen from the IBM i release (`system_info` fact `OS_VERSION`/`OS_RELEASE`)
     with the map `test_ptf_groups` (7.2: SF99714, 7.3: SF99723, 7.4: SF99663, 7.5: SF99953,
     7.6: SF99962). Update the map for a new release.

4. **Valid Entitlement**: The test host must have EFD entitlement for the PTF group.

5. **Dependencies**: The role `check_file` must be available.

## Test Coverage

### Positive Tests

| TC | Description | BAT |
|----|-------------|-----|
| PTC01 | Download a PTF group image from the cloud, sync and apply with delete=true. `file_path` has a trailing slash. The staging directory is removed from the target | — |

### Negative Tests

| TC | Description | BAT |
|----|-------------|-----|
| NTC01 | `file_path` does not exist on the repo server — role reports "No files were successfully transferred", sets `sync_apply_fail`, and does not apply | ✓ |
| NTC02 | `file_path` with a trailing slash and no `.BIN`/`.TXT` files — staging directory is `<dest>/<directory name>` (trailing slash stripped), role sets `sync_apply_fail`, and does not apply | ✓ |

**BAT** = included in the Jenkins Build Acceptance Test run via `bat_execute.yml`.
Only the negative TCs are in BAT: they need no cloud download and no entitlement, and they apply
nothing on the IBM i.

PTC01 applies the PTFs of a PTF group. The test cannot undo this: the target is left with the
group applied (or pending at the next IPL). The staging directory on the target and the downloaded
files on the repo server are removed afterwards.

## Running the Tests

`ansible-test integration` does not accept `-e` extra-vars on the command line.
To select or skip TCs, write `tc_execute` or `tc_skip` into
`tests/integration/integration_config.yml` before the run.

### Run All Tests
```bash
ansible-test integration role_sync_apply_ptf_group
```

### Run BAT TCs Only
```yaml
# tests/integration/integration_config.yml
tc_execute:
  - NTC01
  - NTC02
```
```bash
ansible-test integration role_sync_apply_ptf_group
```

### Skip the Long Running PTC01
```yaml
# tests/integration/integration_config.yml
tc_skip:
  - PTC01
```

### Select the Repo Server and SSH Key
```yaml
# tests/integration/integration_config.yml (both optional)
repo_server: localhost
ibmi_ssh_private_key_file: /path/to/id_rsa
```

## Notes

- The cloud download runs on the repo server through `delegate_to: "{{ test_repo_server }}"`.
- The `aliases` file marks these tests as `shippable/posix/group4`, as for
  `role_sync_apply_individual_ptfs`.
- The previous version of this target (`runme.sh`, `runme.yml`, `neg_case.yml`) used the SNDPTFORD-based
  `fix_repo_*` roles and a hardcoded repo host. It was replaced because the role is now tested with
  the PTF group downloaded by `ibmi_download_fix_from_cloud`.

## Troubleshooting

1. **Transfer failures** (`sync_apply_ptf_group_sync_result.fail_list` not empty):
   - Check `paramiko` is installed for the repo server's python interpreter
   - Check the SSH key is an RSA key in legacy PEM format and is accepted by the IBM i target
2. **PTF group download issues**: check internet access, free space, and EFD entitlement of the test host.
3. **Apply issues**: check the user has authority and no previous `QIMGCLG` image catalog is left over.
