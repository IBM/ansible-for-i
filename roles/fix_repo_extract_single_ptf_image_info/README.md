fix_repo_extract_single_ptf_image_info
=========

Extract individual PTF information from a cloud virtual image download (`ibmi_download_fix_from_cloud` with `delivery_format='*IMAGE'` for an
individual PTF) and write it into the `single_ptf_info` table in the catalog.

The role calls the `ibmi_fix_repo` module to look up the order in the `download_status` table and get the download directory. It then reads
the `.TXT` readme in that directory on the control node (localhost) and parses every `ORDERED` line of the "Single PTFs Ordered:" table, for
example:

```
SJ11230   ORDERED   <<< Shipped >>>   5770SS1    V7R6M0
```

Each line gives a `ptf_id`, `product` and `release`. Every line produces one `single_ptf_info` record, so the primary PTF and all
requisite PTFs included in the image are catalogued. All records share the same `file_path`, which is the `.BIN` image volume found in the
download directory. `ibmi_fix_repo` computes the checksum from that file. Re-running the role for the same order is idempotent.

The role fails if the download directory has no `.TXT` readme or no `.BIN` volume, if the readme has no `ORDERED` lines, or if none of the lines
can be parsed. If no `download_status` record is found for the order, the role only logs a message.

This role is for `*IMAGE` downloads only. `*SAVF` downloads populate `single_ptf_info` internally in `ibmi_download_fix_from_cloud_status`.

Role Variables
--------------

| Variable                                          | Type | Description                                                                                                                                                                                                                                                          |
|---------------------------------------------------|------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `fix_repo_extract_single_ptf_image_info_order_id` | str  | Required. The order ID (EFD transaction ID) to look up in the `download_status` table.                                                                                                                                                                               |
| `fix_repo_extract_single_ptf_image_info_database` | str  | Path to the SQLite3 repository database. The default is `$HOME/ibmi_ansible/fix_management/repo.sqlite3`, the path used by the cloud download modules. The path must be fully expanded (no `~`) because `ibmi_fix_repo` does not expand it. |

Return Variables
--------------

| Variable                                                  | Type | Description                                                                                                  |
|-----------------------------------------------------------|------|--------------------------------------------------------------------------------------------------------------|
| `fix_repo_extract_single_ptf_image_info_find_result`      | dict | `ibmi_fix_repo` result of the `download_status` lookup for the order.                                         |
| `fix_repo_extract_single_ptf_image_info_ptf_params`       | list | The parsed list of `ptf_id`, `product`, `release` and `file_path` entries written to the catalog.             |
| `fix_repo_extract_single_ptf_image_info_add_result`       | dict | `ibmi_fix_repo` result of adding the records to the `single_ptf_info` table.                                  |

Example Playbook
----------------
```yaml
- name: Example of fix_repo_extract_single_ptf_image_info role
  hosts: localhost
  gather_facts: false

  tasks:
    - name: Include fix_repo_extract_single_ptf_image_info role to catalog the PTFs in a downloaded image
      ansible.builtin.include_role:
        name: fix_repo_extract_single_ptf_image_info
      vars:
        fix_repo_extract_single_ptf_image_info_order_id: "H61416647"

    - name: Same role with a non-default database path
      ansible.builtin.include_role:
        name: fix_repo_extract_single_ptf_image_info
      vars:
        fix_repo_extract_single_ptf_image_info_order_id: "H61416647"
        fix_repo_extract_single_ptf_image_info_database: "/home/user/ibmi_ansible/fix_management/repo.sqlite3"
```

License
-------

Apache-2.0
