download_individual_ptfs_cloud
=========

Download a list of individual PTFs from the EFD cloud as save files (`*SAVF`)
using `ibmi_download_fix_from_cloud` (synchronous), and return status.

Each PTF is downloaded to its own subdirectory under
`download_individual_ptfs_cloud_directory` (e.g. `<directory>/SJ11643/`).
When `use_repo_db=true` (default) the module writes `download_status` and
`single_ptf_info` catalog records to the repository database on completion,
so the PTFs are available on the repository server for use such as
with the fix management playbook `sync_apply_individual_ptfs.yml`.

Role Variables
--------------

| Variable                                                    | Type   | Description                                                                                                                                                  |
|-------------------------------------------------------------|--------|--------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `download_individual_ptfs_cloud_to_be_downloaded_list`      | list   | List of PTFs to download. Each entry must contain `ptf_id`.                                                                                                  |
| `download_individual_ptfs_cloud_credentials`                | dict   | EFD machine credentials: `machine_model`, `machine_type`, `serial_number`, `country`.                                                                       |
| `download_individual_ptfs_cloud_directory`                  | path   | Base directory on the download server for downloaded files. Each PTF is placed in a `<ptf_id>` subdirectory.                                                 |
| `download_individual_ptfs_cloud_download_server`            | str    | Host that performs the EFD cloud download. Default: `localhost` (Ansible control node).                                                                      |
| `download_individual_ptfs_cloud_use_repo_db`                | bool   | Write `download_status` and `single_ptf_info` records to the repo DB on completion. Default: `true`.                                                        |
| `download_individual_ptfs_cloud_include_requisites`         | bool   | Include requisite PTFs in the download. Default: `false`.                                                                                                    |
| `download_individual_ptfs_cloud_database`                   | path   | Path to the SQLite3 repository database. Default: `~/ibmi_ansible/fix_management/repo.sqlite3`. Must match the path used in subsequent sync and apply steps. |

Return Variables
--------------

| Variable                                                    | Type   | Description                                                                    |
|-------------------------------------------------------------|--------|--------------------------------------------------------------------------------|
| `download_individual_ptfs_cloud_download_success_list`      | list   | PTFs that were successfully downloaded.                                        |
| `download_individual_ptfs_cloud_download_fail_list`         | list   | PTFs that failed. Each entry contains `ptf_id` and `fail_reason`.             |

Example Playbook
----------------
```yaml
- name: Download individual PTFs from EFD cloud
  hosts: localhost

  vars:
    download_individual_ptfs_cloud_to_be_downloaded_list:
      - {ptf_id: 'SJ11643'}
      - {ptf_id: 'SI73543'}
    download_individual_ptfs_cloud_credentials:
      machine_model: 'HEX'
      machine_type: '9080'
      serial_number: '9999A99'
      country: 'US'
    download_individual_ptfs_cloud_directory: '/home/ansible/ptf_repo'

  tasks:
    - name: Include download_individual_ptfs_cloud role
      ansible.builtin.include_role:
        name: download_individual_ptfs_cloud
```

License
-------

Apache-2.0
