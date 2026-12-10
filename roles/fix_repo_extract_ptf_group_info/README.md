fix_repo_extract_ptf_group_info
=========
Call ibmi_fix_repo module to get the order information in the download_status table, then call ibmi_fix_repo module again to extract
and update ptf group's information into ptf_group_image_info table in catalog.

Role Variables
--------------

| Variable                                                | Type          | Description                                                                                                                                     |
|---------------------------------------------------------|---------------|-------------------------------------------------------------------------------------------------------------------------------------------------|
| `fix_repo_extract_ptf_group_info_order_id`              | str           | The order ID (EFD transaction ID or SNDPTFORD order ID) to look up in the download_status table.                                               |
| `fix_repo_extract_ptf_group_info_database`              | str           | Path to the SQLite3 repository database. Defaults to `/etc/ibmi_ansible/fix_management/repo.sqlite3` for backward compatibility. Override when using cloud download and without root privilege (e.g. `~/ibmi_ansible/fix_management/repo.sqlite3`). |

Return Variables
--------------

| Variable                                                  | Type    | Description                                                                                    |
|-----------------------------------------------------------|---------|------------------------------------------------------------------------------------------------|
| `fix_repo_extract_ptf_group_info_fix_repo_find_result`    | dict    | ibmi_fix_repo module returned result of added order's information in download_status table.        |
| `fix_repo_extract_ptf_group_info_fix_repo_update_result`  | dict    | ibmi_fix_repo module returned result of updated ptf group's information in ptf_group_image_info table.|

Example Playbook
----------------
```yaml
- name: Example of fix_repo_extract_ptf_group_info role
  hosts: testhost

  tasks:
    - name: Include fix_repo_extract_ptf_group_info role to extract PTF group information and update into catalog
      ansible.builtin.include_role:
        name: fix_repo_extract_ptf_group_info
      vars:
        fix_repo_extract_ptf_group_info_order_id: "2376543543"

    - name: Same role with a Linux control node with non-root database path
        name: fix_repo_extract_ptf_group_info
      vars:
        fix_repo_extract_ptf_group_info_order_id: "H61416647"
        fix_repo_extract_ptf_group_info_database: "~/ibmi_ansible/fix_management/repo.sqlite3"
```

License
-------

Apache-2.0
