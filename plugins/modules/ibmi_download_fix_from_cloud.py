#!/usr/bin/python
# -*- coding: utf-8 -*-

# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# Author, Rob Gjertsen <gjertsen@us.ibm.com>

from __future__ import absolute_import, division, print_function

__metaclass__ = type

ANSIBLE_METADATA = {'metadata_version': '1.1',
                    'status': ['preview'],
                    'supported_by': 'community'}

DOCUMENTATION = r'''
---
module: ibmi_download_fix_from_cloud
short_description: Download fix using the cloud API to Electronic Fix Delivery (EFD).
version_added: '3.4.0'
description:
    - The C(ibmi_download_fix_from_cloud) module downloads fixes using a cloud API to Electronic Fix Delivery (EFD).
      This allows fixes to be downloaded to a Linux server for those environments where it is not possible to download
      to an IBM i server, e.g., due to network restrictions. Users can continue to use module ibmi_download_fix
      (based on the SNDPTFORD CL command) for downloading fixes to an IBM i server.
    - Individual PTFs can be downloaded as save files (C(delivery_format='*SAVF')), and also as image files
      (C(delivery_format='*IMAGE')).
    - PTF groups, TRs, and cumulative packages can be downloaded as virtual images (C(delivery_format='*IMAGE')).
    - The downloaded save files and cover letters will have sym links created in the download directory to follow
      naming protocols for these files on the IBM i server in the QGPL library. The PTF file link is "Q<ptf_id>.FILE"
      and the cover letter file link is "Q<pfd_id>.MBR".
    - Image format downloads will include a .TXT file with the order information and one or more .BIN ISO image files.
options:
  ptf_id:
    description:
      - Specify the identifier of the PTF information being ordered.
    type: str
    required: true
  credentials:
    description:
      - Machine credentials used to validate entitlement for the requested fix.
      - Includes fields for 'machine_model', 'machine_type', 'serial_number', and 'country'. This information can be determined
        from the ibmi_facts module output.
    type: dict
    required: True
  operation:
    description:
      - The various operations include
      - Download the fix (includes validating fix entitlement based on the provided credentials).
      - Validate machine entitlement for the fix based on credentials provided. No download occurs.
      - Preview the fix. Useful for viewing the pre/co-requisite fixes. No download occurs. Only applies
        to C(delivery_format='*SAVF').
    choices: ['download', 'validate', 'preview']
    type: str
    default: 'download'
    required: False
  directory:
    description:
      - Directory to download the fix files to. The directory is created if it does not already exist.
        The full or absolute directory path must be specified.
    type: str
    required: True # if the download operation is specified
  clean_directory:
    description:
      - Clean out contents of specified directory prior to download.
    type: bool
    default: False
    required: False
  include_requisites:
    description:
      - Specifies if requisite PTFs should be included with the ordered PTFs.
      - Applies only to individual PTFs (non-SF-prefixed IDs such as C(SJ08024), C(SI73543)).
      - With C(delivery_format='*SAVF'), requisite save files are included in the
        download alongside the primary PTF save file.
      - With C(delivery_format='*IMAGE'), requisite PTFs are bundled in the virtual
        image alongside the primary PTF.
    type: bool
    default: False
    required: False
  time_out:
    description:
      - The max time that the module waits for the download to complete.
      - The unit can be 's', 'm', 'h', 'd' and 'w'.
      - Future parameter to enforce.
        Currently we only enforce the recommended 2 minute timeout for cloud API handshake and
        do not time out for the PTF image download, but we plan to incorporate an enforced time out
        that factors in the image download time in a future release.
    type: str
    default: '15m'
    required: False
  delivery_format:
    description:
      - Specifies the delivery format for the downloaded fix.
      - C('*SAVF') downloads individual PTFs as save files. This is the default and matches the
        behaviour of C(ibmi_download_fix).
      - C('*IMAGE') downloads PTF groups, cumulative packages, or individual PTFs with requisites
        as virtual image (C(.BIN)) volumes. The C(sync_apply_ptf_group) role can be used to apply.
    choices: ['*SAVF', '*IMAGE']
    type: str
    default: '*SAVF'
    required: False
  wait:
    description:
      - Controls whether the module blocks until the download is complete.
      - For C(delivery_format='*SAVF') this parameter defaults to C(true) (synchronous).
        Applies to individual PTFs and also to group PTF IDs (though save-file download of group
        PTFs is not the recommended path — use C(delivery_format='*IMAGE') for groups).
        When C(false), the module completes the full EFD handshake synchronously to obtain
        download URLs, immediately launches a background file transfer subprocess, writes a
        C(DOWNLOADING) record to the repository database, and returns without waiting for
        the transfer to finish. C(use_repo_db=true) is required for this path and is
        enforced automatically when not set. Use C(ibmi_download_fix_from_cloud_status) to
        check for completion.
      - For C(delivery_format='*IMAGE') this parameter defaults to C(false).
        Applies to individual PTFs (with or without C(include_requisites)) and to PTF groups,
        cumulative packages, and Technology Refreshes (SF-prefixed IDs).
        When C(false), the module sends the ISO order to EFD (steps 1-3) and returns
        immediately with C(download_status='PREPARING') and the C(efd_transaction_id) needed
        to check progress later via C(ibmi_download_fix_from_cloud_status). The ISO is built
        by EFD asynchronously; C(ibmi_download_fix_from_cloud_status) polls for readiness and
        then starts the file transfer in the background.
        When C(true), the module blocks until all image volumes are downloaded (synchronous).
    type: bool
    required: False
  use_repo_db:
    description:
      - Whether to record download results in the SQLite repository database.
      - For any async path (C(wait=false), either delivery format), this defaults to C(true)
        because the database is required to track the download through its in-progress states
        (C(PREPARING) for C(*IMAGE) async; C(DOWNLOADING) for C(*SAVF) async) until
        C(ibmi_download_fix_from_cloud_status) transitions it to C(DOWNLOADED).
        Setting C(use_repo_db=false) together with C(wait=false) is rejected with an error.
      - For synchronous paths (C(wait=true), either delivery format) this defaults to C(false)
        but can be explicitly set to C(true). When C(true) for a completed synchronous
        download, a C(download_status) record with C(download_status='DOWNLOADED') is written
        to the database, plus a C(single_ptf_info) record for each downloaded PTF (including
        requisites), or, for a PTF group C(*IMAGE) download, a C(ptf_group_image_info) record
        (group level, PTF list, image file names and checksums). This is the recommended
        setting when building a fix repository for use in repo-server workflows.
      - For an asynchronous C(*SAVF) download, C(ibmi_download_fix_from_cloud_status) writes the
        C(single_ptf_info) records on completion. For an asynchronous C(*IMAGE) download only the
        C(download_status) record is tracked; the calling playbook adds the catalog record on
        completion, with role C(fix_repo_extract_ptf_group_info) for a PTF group or role
        C(fix_repo_extract_single_ptf_image_info) for an individual PTF.
      - Requires SQLite3 on the host running the module.
    type: bool
    required: False
  database:
    description:
      - Path to the SQLite3 repository database file used to record download results.
      - Only used when C(use_repo_db=true).
      - Defaults to C(~/ibmi_ansible/fix_management/repo.sqlite3), which is always
        writable by the Ansible control-node user without elevated permissions.
    type: path
    default: '~/ibmi_ansible/fix_management/repo.sqlite3'
    required: False
author:
    - Rob Gjertsen (@robgjertsen1)
'''

EXAMPLES = r'''
- name: Download an individual PTF as a save file (default)
  ibm.power_ibmi.ibmi_download_fix_from_cloud:
    ptf_id: 'SJ08024'
    credentials: {
      'machine_model': 'HEX',
      'machine_type': '9080',
      'serial_number': 'XXXXXXX',
      'country': 'US'
    }
    directory: "~/PTFs/SJ08024"
    include_requisites: false

- name: Download a PTF group as a virtual image (always the latest level)
  ibm.power_ibmi.ibmi_download_fix_from_cloud:
    ptf_id: 'SF99965'
    credentials: {
      'machine_model': 'HEX',
      'machine_type': '9080',
      'serial_number': 'XXXXXXX',
      'country': 'US'
    }
    directory: "~/PTFs/SF99965"
    delivery_format: '*IMAGE'

- name: Start an asynchronous virtual image download (default for IMAGE)
  ibm.power_ibmi.ibmi_download_fix_from_cloud:
    ptf_id: 'SF99740'
    credentials: {
      'machine_model': 'HEX',
      'machine_type': '9080',
      'serial_number': 'XXXXXXX',
      'country': 'US'
    }
    directory: "~/PTFs/SF99740"
    delivery_format: '*IMAGE'
  register: cloud_download
  # Returns immediately with download_status='PREPARING' and efd_transaction_id.
  # Use ibmi_download_fix_from_cloud_status to poll for completion.

- name: Wait synchronously for a virtual image download to complete
  ibm.power_ibmi.ibmi_download_fix_from_cloud:
    ptf_id: 'SF99740'
    credentials: {
      'machine_model': 'HEX',
      'machine_type': '9080',
      'serial_number': 'XXXXXXX',
      'country': 'US'
    }
    directory: "~/PTFs/SF99740"
    delivery_format: '*IMAGE'
    wait: true

- name: Download individual PTF with requisites and record in repo DB
  ibm.power_ibmi.ibmi_download_fix_from_cloud:
    ptf_id: 'SJ08024'
    credentials: {
      'machine_model': 'HEX',
      'machine_type': '9080',
      'serial_number': 'XXXXXXX',
      'country': 'US'
    }
    directory: "~/PTFs/SJ08024"
    include_requisites: true
    use_repo_db: true
    database: "~/ibmi_ansible/fix_management/repo.sqlite3"
  register: cloud_download
  # download_list contains one entry per PTF downloaded (primary + requisites).
  # Each entry is written to single_ptf_info and a DOWNLOADED download_status
  # record is written so repo-server workflows can locate the files.

- name: Start an asynchronous save-file download (background transfer)
  ibm.power_ibmi.ibmi_download_fix_from_cloud:
    ptf_id: 'SJ08024'
    credentials: {
      'machine_model': 'HEX',
      'machine_type': '9080',
      'serial_number': 'XXXXXXX',
      'country': 'US'
    }
    directory: "~/PTFs/SJ08024"
    include_requisites: true
    delivery_format: '*SAVF'
    wait: false
  register: cloud_download
  # Returns immediately with download_status='DOWNLOADING' and a batch_sentinel
  # path.  Run ibmi_download_fix_from_cloud_status later to check completion.
'''

RETURN = r'''
delta:
    description: The module execution delta time.
    returned: always
    type: str
    sample: '0:00:00.307534'
stdout:
    description: The last command standard output.
    returned: always
    type: str
    sample: ''
stderr:
    description: The last command standard error.
    returned: always
    type: str
    sample: ''
cmd:
    description: The last command executed.
    returned: always
    type: str
    sample: ''
rc:
    description: The last command return code. 0 means success.
    returned: always
    type: int
    sample: 0
entitlement_verified:
    description: Returns whether the software entitlement for the fix is verified with the provided machine credentials.
                 Returns true if the machine has authorized access to the software fix.
                 This is only applicable for the validation and download operations where credential checking occurs.
    returned: always (however, the result is not applicable to the preview operation)
    type: bool
    sample: True
msg:
    description: The execution message.
    returned: always.
    type: str
    sample: ''
updates:
    description: Updates recieved from EFD portal after sending the payload.
                 Includes information on the fixes with the preview operation.
                 Includes information on the downloaded files with the download operation.
                 Provided in JSON format (list of dictionaries).
    returned: always
    type: list
    sample:
        [
          {
            "applies_to_version":"V7R6M0",
            "description":"JDK 80-32 SR8 FP55 IBM Technology for Java",
            "files":[
              {
                "description":"DeploymentDescriptor",
                "descriptor":"metadata/deployment-descriptor.fix",
                "hash":"E4AMkam85CBpdYpmhtZra5h3BEagg7UVtuchaGI+YA8=",
                "hashAlgorithm":"SHA-256",
                "size":4924,
                "url":"https://esupport.ibm.com/eccedge/fix/dhe/delivery04-bld/sar/CMA/ISA/0dmyw/0/SJ08024.dd.xml",
                "url_type":"edge",
                "urls":[
                  {
                    "type":"edge",
                    "url":"https://esupport.ibm.com/eccedge/fix/dhe/delivery04-bld/sar/CMA/ISA/0dmyw/0/SJ08024.dd.xml"
                  },
                  {
                    "type":"edge",
                    "url":"https://esupport.ibm.com/eccedge/fix/dhe/delivery04-mul/sar/CMA/ISA/0dmyw/0/SJ08024.dd.xml"
                  },
                  {
                    "type":"edge",
                    "url":"https://delivery04.mul.dhe.ibm.com/sar/CMA/ISA/0dmyw/0/SJ08024.dd.xml"
                  }
                ]
              },
              {
                "description":"PackageDescriptor",
                "descriptor":"metadata/package-descriptor.fix",
                "hash":"f2ItcEw3a2jlihlfM+wIPwy/667DNPZ6fxZTHhNg/cw=",
                "hashAlgorithm":"SHA-256",
                "size":2209,
                "url":"https://esupport.ibm.com/eccedge/fix/dhe/delivery04-bld/sar/CMA/ISA/0dmyw/0/SJ08024.pd.sdd",
                "url_type":"edge",
                "urls":[
                  {
                    "type":"edge",
                    "url":"https://esupport.ibm.com/eccedge/fix/dhe/delivery04-bld/sar/CMA/ISA/0dmyw/0/SJ08024.pd.sdd"
                  },
                  {
                    "type":"edge",
                    "url":"https://esupport.ibm.com/eccedge/fix/dhe/delivery04-mul/sar/CMA/ISA/0dmyw/0/SJ08024.pd.sdd"
                  },
                  {
                    "type":"edge",
                    "url":"https://delivery04.mul.dhe.ibm.com/sar/CMA/ISA/0dmyw/0/SJ08024.pd.sdd"
                  }
                ]
              },
              {
                "description":"Savefile",
                "descriptor":"data/installable-unit.fix",
                "hash":"tGjPjB+eW0UtF8hA57Epcpd3M4qOn6V/yXiPU1H+Yn4=",
                "hashAlgorithm":"SHA-256",
                "size":149526432,
                "url":"https://esupport.ibm.com/eccedge/fix/dhe/delivery04-bld/sar/CMA/ISA/0dmyw/0/SJ08024.savf",
                "url_type":"edge",
                "urls":[
                  {
                    "type":"edge",
                    "url":"https://esupport.ibm.com/eccedge/fix/dhe/delivery04-bld/sar/CMA/ISA/0dmyw/0/SJ08024.savf"
                  },
                  {
                    "type":"edge",
                    "url":"https://esupport.ibm.com/eccedge/fix/dhe/delivery04-mul/sar/CMA/ISA/0dmyw/0/SJ08024.savf"
                  },
                  {
                    "type":"edge",
                    "url":"https://delivery04.mul.dhe.ibm.com/sar/CMA/ISA/0dmyw/0/SJ08024.savf"
                  }
                ]
              },
              {
                "description":"Upper Case Coverletter",
                "descriptor":"metadata/readme.fix",
                "hash":"8FdiMKzxqyceo2WAVaXsNQBMVouacyV4KsJxMJOnxbk=",
                "hashAlgorithm":"SHA-256",
                "size":9440,
                "url":"https://esupport.ibm.com/eccedge/fix/dhe/delivery04-bld/sar/CMA/ISA/0dmyw/0/SJ08024.50.txt",
                "url_type":"edge",
                "urls":[
                  {
                    "type":"edge",
                    "url":"https://esupport.ibm.com/eccedge/fix/dhe/delivery04-bld/sar/CMA/ISA/0dmyw/0/SJ08024.50.txt"
                  },
                  {
                    "type":"edge",
                    "url":"https://esupport.ibm.com/eccedge/fix/dhe/delivery04-mul/sar/CMA/ISA/0dmyw/0/SJ08024.50.txt"
                  },
                  {
                    "type":"edge",
                    "url":"https://delivery04.mul.dhe.ibm.com/sar/CMA/ISA/0dmyw/0/SJ08024.50.txt"
                  }
                ]
              }
            ],
            "id":"SJ08024",
            "name":"SJ08024",
            "release_date":"2025-12-29T16:44:39.000Z",
            "status":"available",
            "type":"interim fix",
            "upgrades_to_version":"V7R6M0"
          }
        ]
download_list:
    description: The successful downloaded fix list including a dictionary entry for each PTF.
                 For C(delivery_format='*SAVF') a single-item list is returned per PTF.
                 For C(delivery_format='*IMAGE') with C(wait=true) one entry per C(.BIN) volume
                 file is returned, all sharing the same C(ptf_id) and C(file_path).
                 For C(delivery_format='*IMAGE') with C(wait=false) a single entry is returned
                 with C(download_status='PREPARING') and the C(efd_transaction_id) to use with
                 C(ibmi_download_fix_from_cloud_status) to track progress.
    returned: always
    type: list
    sample: [
      {
        "file_name": "QSJ08213.FILE",
        "file_path": "/home/gjertsen/ansible/ptf_repo/SJ08213/",
        "product": "5770JV1",
        "ptf_id": "SJ08213",
        "release": "V7R6M0",
        "delivery_format": "*SAVF"
      }
    ]
'''

# This module uses http POST requests to initiate a transaction with the cloud API for a specified fix from EFD.
# The protocol uses a "software update" event to request the fixes and validate fix entitlement for the specified IBM i server.
# The next set of requests uses a "last contact" event to check for when the fixes are ready (or will provide an error such as if
# lacking entitlement). On success, a list of download URLs will be provided in the updates section for the "last contact" event.
# The final request for a "confirm response" event closes out the transaction and allows clean-up for the cloud API.
# The list of provided URLs are downloaded to the specified destination directory.
# The validate operation follows this protocol, but does not download the fixes; validate should be used when there are other
# IBM i servers to update with the same fix/PTF that was previously downloaded.
# The preview operation follows this protocol, but specifically notes this is for a fix preview with the "software update" event,
# so only information on the fix will be returned with the "last contact" event request (and no validation is performed).

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.basic import AnsibleModule
from ansible_collections.ibm.power_ibmi.plugins.module_utils.ibmi import ibmi_util
from builtins import round
from pathlib import Path
import os
import re
import json
import time
import datetime
import urllib.request
import hashlib
import base64
import sqlite3
import xml.etree.ElementTree as ET
from typing import Any, Dict

__ibmi_module_version__ = "3.6.0"

# Defined Globals
event_id = ""
event_time = 0
event_time_ms = 0
size_of_file = 0
softwareupdate_event_id = ""
getresponse_event_id = ""
confirmresponse_event_id = ""
payload = {}
results: Dict[str, Any] = dict(
    changed=False,
    stdout='',
    stderr='',
    rc=0,
    cmd='',
    msg='',
    delta='',
    start='',
    end='',
    entitlement_verified=False,
    updates=[],
    download_list=[]
)
server_credentials = {}
curl_cmd = ""
payload_file = ""
payload_files = []   # All payload files written this run; all removed at cleanup
payload_seq = 0      # Sequence counter for unique per-call filenames
payload_pid = ""     # PID string set once in main(); used by dictionary_to_json
curl_cmd_base = ""   # URL + headers portion of curl command; set in main() based on delivery_format
efd_log_path = ""    # set to <directory>/efd_<txn_id>.log by download_image() / validate_image()
statuspost_efd_txn_id = ""  # Temporary used to pass efd_txn_id into generate_statuspost_body via generate_event
# target_space controls the "target_space" field in every payload.
# Both the save-file and the virtual image paths use "prod" and the production EFD endpoint.
target_space = "prod"

####################################################################################
# Repository DB Helper Functions (Phase 2 async path)
####################################################################################

# Default database path for async cloud downloads.
# Uses the user home directory so no elevated permissions are required on Linux.
# The tilde is expanded by Ansible's argspec type='path' handling.
DEFAULT_DB = '~/ibmi_ansible/fix_management/repo.sqlite3'

# Column schema for the download_status table — only the columns this module
# reads or writes.  The table is created / migrated on first use.
DOWNLOAD_STATUS_COLS = {
    'id': 'INTEGER PRIMARY KEY AUTOINCREMENT',
    'download_status': 'CHAR(20)',
    'order_id': 'VARCHAR(100)',   # widened from CHAR(10) for EFD txn IDs
    'job_name': 'CHAR(30)',
    'file_path': 'TEXT',
    'description': 'TEXT',
    'ptf_group_number': 'CHAR(10)',
    'ptf_group_level': 'INTEGER DEFAULT 0',
    'release_date': 'TIMESTAMP',
    'download_start_time': 'TIMESTAMP DEFAULT CURRENT_TIMESTAMP',
    'download_end_time': 'TIMESTAMP DEFAULT CURRENT_TIMESTAMP',
    'add_time': 'TIMESTAMP DEFAULT CURRENT_TIMESTAMP',
    'source': 'CHAR(20) DEFAULT "fix_management"',
    'download_url': 'TEXT',
    'process_time': 'INTEGER DEFAULT 0',  # EFD ISO-build estimate (seconds)
}


def open_db(database):
    '''
    Open (or create) the SQLite3 repository database, ensure the
    download_status table exists with all required columns, and apply any
    schema migrations needed for Phase 2 (widen order_id, add source and
    download_url columns).  Migrations use ALTER TABLE … ADD COLUMN and are
    silently skipped if the column already exists.

    arguments:
        database (str): Absolute path to the SQLite3 database file.

    returns:
        sqlite3.Connection: Open connection with row_factory set to
        sqlite3.Row so callers can access columns by name.
    '''
    os.makedirs(os.path.dirname(database) if os.path.dirname(database) else '.', exist_ok=True)
    conn = sqlite3.connect(database)
    conn.row_factory = sqlite3.Row

    cols_ddl = ', '.join('{} {}'.format(k, v) for k, v in DOWNLOAD_STATUS_COLS.items())
    conn.execute(
        'CREATE TABLE IF NOT EXISTS download_status ({}, '
        'CONSTRAINT download_status_idx UNIQUE (order_id))'.format(cols_ddl)
    )

    # Schema migrations: add Phase 2 columns if absent (no-op when already present).
    migration_cols = {
        'source': 'CHAR(20) DEFAULT "fix_management"',
        'download_url': 'TEXT',
        'process_time': 'INTEGER DEFAULT 0',
    }
    for col, typedef in migration_cols.items():
        try:
            conn.execute('ALTER TABLE download_status ADD COLUMN {} {}'.format(col, typedef))
        except sqlite3.OperationalError:
            pass  # column already exists

    # Migrate order_id width: recreate the table if order_id is still CHAR(10).
    # We detect this by checking the column type in sqlite_master.
    cur = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='download_status'"
    )
    row = cur.fetchone()
    if row and 'CHAR(10)' in row[0].upper() and 'order_id' in row[0].lower():
        # Rename, recreate with VARCHAR(100), copy data, drop old table.
        conn.execute('ALTER TABLE download_status RENAME TO download_status_old')
        cols_ddl_new = ', '.join('{} {}'.format(k, v) for k, v in DOWNLOAD_STATUS_COLS.items())
        conn.execute(
            'CREATE TABLE download_status ({}, '
            'CONSTRAINT download_status_idx UNIQUE (order_id))'.format(cols_ddl_new)
        )
        conn.execute(
            'INSERT INTO download_status SELECT id, download_status, order_id, job_name, '
            'file_path, description, ptf_group_number, ptf_group_level, release_date, '
            'download_start_time, download_end_time, add_time, '
            'COALESCE(source, "fix_management"), COALESCE(download_url, NULL), '
            'COALESCE(process_time, 0) '
            'FROM download_status_old'
        )
        conn.execute('DROP TABLE download_status_old')

    conn.commit()
    return conn


def db_write_preparing(database, ptf_id, file_path, efd_txn_id, process_time):
    '''
    Insert a PREPARING record into the download_status table.

    arguments:
        database (str): Path to the SQLite3 database.
        ptf_id (str): PTF or group identifier.
        file_path (str): Local destination directory (trailing slash normalised).
        efd_txn_id (str): EFD transaction ID (stored as order_id).
        process_time (int): EFD-suggested wait in seconds before first status poll.
    '''
    conn = open_db(database)
    conn.execute(
        'INSERT OR REPLACE INTO download_status '
        '(order_id, download_status, file_path, ptf_group_number, source, '
        'process_time, download_start_time) '
        'VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)',
        (efd_txn_id, 'PREPARING', file_path, ptf_id, 'cloud', int(process_time or 0))
    )
    conn.commit()
    conn.close()


def db_write_downloaded(database, ptf_id, file_path, efd_txn_id=None):
    '''
    Insert or replace a DOWNLOADED record in the download_status table for a
    completed synchronous download.

    For both delivery formats ('*IMAGE' and '*SAVF') the real EFD transaction
    ID is passed as efd_txn_id and used as the order_id, exactly as the async
    path does for its PREPARING / DOWNLOADING record.  ptf_id is used as the
    order_id only as a defensive fallback if efd_txn_id is not supplied; current
    callers always supply it.

    arguments:
        database (str): Path to the SQLite3 database.
        ptf_id (str): PTF or group identifier.
        file_path (str): Local directory containing the downloaded files.
        efd_txn_id (str|None): EFD transaction ID. Always supplied by current callers.
    '''
    order_id = efd_txn_id if efd_txn_id else ptf_id
    conn = open_db(database)
    conn.execute(
        'INSERT OR REPLACE INTO download_status '
        '(order_id, download_status, file_path, ptf_group_number, source, '
        'download_start_time, download_end_time) '
        'VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)',
        (order_id, 'DOWNLOADED', file_path, ptf_id, 'cloud')
    )
    conn.commit()
    conn.close()


def db_write_single_ptf_info(database, download_list):
    '''
    Insert or replace records in the single_ptf_info table, one per entry in
    download_list.  Covers the primary PTF and any requisites included in the
    download when include_requisites=true.

    Each download_list entry must contain at minimum ptf_id, product, and
    file_path (full symlink path, e.g. directory + Q<ptf>.FILE).  Optional
    fields file_name, release, order_id, description, and download_time are
    written when present.  A SHA1 checksum is computed from file_path so that
    subsequent ibmi_fix_repo action=find checksum=true calls can verify the
    file without re-downloading it.

    Uses INSERT OR REPLACE so re-running the same download updates the existing
    record rather than creating a duplicate (unique key: ptf_id + product).

    NOTE: the single_ptf_info schema and row population are duplicated in other places.
    If the record changes here, update them too:
      - plugins/modules/ibmi_fix_repo.py  (single_ptf_dict, the canonical schema)
      - plugins/modules/ibmi_download_fix_from_cloud_status.py  (write_single_ptf_info(),
        build_savf_ptf_info(); async *SAVF)
      - roles/fix_repo_extract_single_ptf_image_info  (async individual PTF *IMAGE)
      - roles/fix_repo_check_download_individual_ptfs  (ibmi_download_fix / SNDPTFORD)

    arguments:
        database (str): Path to the SQLite3 database.
        download_list (list): List of dicts from results['download_list'].
    '''
    import hashlib

    def sha1_of_file(path):
        '''Return SHA1 hex digest of a file, or None on any error.'''
        try:
            h = hashlib.sha1()
            with open(path, 'rb') as fh:
                for block in iter(lambda: fh.read(65536), b''):
                    h.update(block)
            return h.hexdigest()
        except OSError:
            return None

    conn = open_db(database)

    # Ensure single_ptf_info table exists with the expected schema.
    single_ptf_cols_ddl = (
        'id INTEGER PRIMARY KEY AUTOINCREMENT, '
        'ptf_id CHAR(10), '
        'order_id VARCHAR(50), '
        'file_path TEXT, '
        'file_name CHAR(10), '
        'product CHAR(10), '
        'release CHAR(10), '
        'description TEXT, '
        'checksum TEXT, '
        'ptf_status CHAR(10), '
        'download_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP, '
        'add_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP, '
        'source CHAR(20) DEFAULT "fix_management"'
    )
    conn.execute(
        'CREATE TABLE IF NOT EXISTS single_ptf_info ({}, '
        'CONSTRAINT single_ptf_info_idx UNIQUE (ptf_id, product))'.format(single_ptf_cols_ddl)
    )

    for entry in download_list:
        ptf_id = entry.get('ptf_id', '')
        product = entry.get('product', '')
        file_path = entry.get('file_path', '')
        file_name = entry.get('file_name', '')
        release = entry.get('release', '')
        download_time = entry.get('download_time', '')
        order_id = entry.get('order_id') or None
        description = entry.get('description') or None
        checksum = sha1_of_file(file_path) if file_path else None
        if not ptf_id or not product:
            continue
        conn.execute(
            'INSERT OR REPLACE INTO single_ptf_info '
            '(ptf_id, product, file_path, file_name, release, '
            'order_id, description, checksum, download_time, source) '
            'VALUES (?, ?, ?, ?, ?, ?, ?, ?, '
            'COALESCE(NULLIF(?, ""), CURRENT_TIMESTAMP), ?)',
            (ptf_id, product, file_path, file_name, release,
             order_id, description, checksum,
             download_time, 'cloud')
        )

    conn.commit()
    conn.close()


def db_write_ptf_group_info(database, ptf_id, file_path, efd_txn_id, group_level):
    '''
    Insert or update a record in the ptf_group_image_info table for a completed
    synchronous PTF group (*IMAGE) download.

    Produces the same record that the fix_repo_extract_ptf_group_info role (via
    ibmi_fix_repo type=ptf_group) writes for async downloads: the PTFs listed under
    the "SF#####  Level N" line of the readme (ptf_list), and the file names and
    SHA1 checksums of the downloaded .BIN volumes, each as a JSON list.

    NOTE: the ptf_group_image_info schema, readme parsing and row population are
    duplicated in other places.  If the record changes here, update them too:
      - plugins/modules/ibmi_fix_repo.py  (ptf_group_image_dict, get_group_name_from_txt(),
        check_sum(); the canonical schema and parsing)
      - roles/fix_repo_extract_ptf_group_info  (async PTF group *IMAGE, and IBM i
        ibmi_download_fix once the download is complete)
      - roles/fix_repo_download_add_ptf_group  (IBM i ibmi_download_fix, initial partial row)

    The unique key is (ptf_group_number, ptf_group_level), so re-running the
    download updates the existing record.

    arguments:
        database (str): Path to the SQLite3 database.
        ptf_id (str): PTF group identifier, used if the readme group name is not found.
        file_path (str): Local directory containing the downloaded .TXT and .BIN files.
        efd_txn_id (str): EFD transaction ID (stored as order_id).
        group_level (str|int): Group level from the readme.
    '''
    pattern_ptf = re.compile(r'[A-Z]{2}\d{5}')
    pattern_group = re.compile(r'(?P<group>[A-Z]{2}\d{5})\s+Level\s+(?P<level>\d+)')
    # Release is on the group's row of the PTF table:
    #   SF99962   ORDERED   <<< Shipped >>>   SEL Lst    V7R6M0
    pattern_vrm = re.compile(r'\bSEL\s+Lst\s+(?P<vrm>V\d+R\d+M\d+)')

    readme = None
    bin_names = []
    for name in sorted(os.listdir(file_path)):
        if name.endswith('.TXT'):
            readme = os.path.join(file_path, name)
        elif name.lower().endswith('.bin'):
            bin_names.append(name)

    group_name = ptf_id
    ptf_list = []
    vrm = None
    if readme:
        with open(readme, 'r', encoding='utf-8', errors='replace') as fh:
            lines = [line.strip() for line in fh if line.strip()]
        for line in lines:
            m_vrm = pattern_vrm.search(line)
            if m_vrm:
                vrm = m_vrm.group('vrm')
                break
        for idx, line in enumerate(lines):
            m = pattern_group.search(line)
            if m:
                group_name = m.group('group')
                # The PTFs of the group follow the "SF#####  Level N" line, one per line.
                for ptf_line in lines[idx + 1:]:
                    m_ptf = pattern_ptf.search(ptf_line)
                    if not m_ptf:
                        break
                    ptf_list.append(m_ptf.group())
                break

    checksums = []
    for name in bin_names:
        h = hashlib.sha1()
        with open(os.path.join(file_path, name), 'rb') as fh:
            for block in iter(lambda: fh.read(1048576), b''):
                h.update(block)
        checksums.append(name + ':' + h.hexdigest())

    ptf_group_cols_ddl = (
        'id INTEGER PRIMARY KEY AUTOINCREMENT, '
        'order_id VARCHAR(50), '
        'file_path TEXT, '
        'ptf_group_number CHAR(10), '
        'ptf_group_level INTEGER DEFAULT 0, '
        'release_date TIMESTAMP, '
        'release CHAR(10), '
        'description TEXT, '
        'url TEXT, '
        'ptf_list TEXT, '
        'file_name CHAR(10), '
        'checksum TEXT, '
        'ptf_group_status CHAR(20), '
        'download_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP, '
        'add_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP, '
        'source CHAR(20) DEFAULT "fix_management"'
    )
    conn = open_db(database)
    conn.execute(
        'CREATE TABLE IF NOT EXISTS ptf_group_image_info ({}, '
        'CONSTRAINT group_idx UNIQUE (ptf_group_number, ptf_group_level))'.format(ptf_group_cols_ddl)
    )
    conn.execute(
        'INSERT INTO ptf_group_image_info '
        '(order_id, file_path, ptf_group_number, ptf_group_level, release, ptf_list, '
        'file_name, checksum, source) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) '
        'ON CONFLICT(ptf_group_number, ptf_group_level) DO UPDATE SET '
        'order_id=excluded.order_id, file_path=excluded.file_path, '
        'release=excluded.release, '
        'ptf_list=excluded.ptf_list, file_name=excluded.file_name, '
        'checksum=excluded.checksum, source=excluded.source, '
        'download_time=CURRENT_TIMESTAMP',
        (efd_txn_id, file_path, group_name, int(group_level), vrm,
         json.dumps(ptf_list, separators=(',', ':')),
         json.dumps(bin_names, separators=(',', ':')),
         json.dumps(checksums, separators=(',', ':')), 'cloud')
    )
    conn.commit()
    conn.close()


####################################################################################
# Helper Functions
####################################################################################


def convert_wait_time_to_seconds(input_wait_time):
    m = re.match(r"^(-?\d+)([smhdw])?$", input_wait_time.lower())
    seconds_per_unit = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
    if m:
        wait_time = int(m.group(1)) * seconds_per_unit.get(m.group(2), 1)
    else:
        wait_time = 0
    return wait_time


def wait_for_certain_time(input_wait_time):
    wait_time = convert_wait_time_to_seconds(input_wait_time)
    time.sleep(wait_time)


def check_directory(module):
    '''
    Utility function to check if the provided directory exists and create directory if necessary.
    If "clean_directory" is set, then any files and symlinks in the provided directory are removed.

    arguments:
        module(dict) - The Ansible module.
    '''

    loc = module.params['directory']
    clean_directory = module.params['clean_directory']

    os.makedirs(loc, exist_ok=True)

    # Delete all files and symlinks in the provided directory if directory cleanout specified
    if clean_directory:
        for entry in os.listdir(loc):
            entry_path = os.path.join(loc, entry)
            # Check if the entry is a symlink
            if os.path.islink(entry_path):
                os.unlink(entry_path)
            # Check if the entry is a file (and not a directory)
            elif os.path.isfile(entry_path):
                os.remove(entry_path)


def filter_credentials(credentials):
    '''
    Utility function to filter whitespace out of provided credentials to keep in
    global server_credentials.

    arguments:
        credentials (dict) - The credentials.
    '''

    global server_credentials

    # Remove whitespace from credentials
    server_credentials = {}
    server_credentials['machine_type'] = credentials['machine_type'].strip()
    server_credentials['machine_model'] = credentials['machine_model'].strip()
    server_credentials['serial_number'] = credentials['serial_number'].strip()
    server_credentials['country'] = credentials['country'].strip()


def check_space(module, required_space):
    '''
    Utility function to check if the provided directory has required space or not.

    arguments:
        module (dict) - The Ansible module.
        required_space (int) - Space required in the provided directory.

    returns:
        True - If space is enough.
        False - If space is not enough.
    '''

    cmd = "df -m "
    cmd += module.params['directory']

    rc, stdout, stderr = module.run_command(cmd)

    results['cmd'] = cmd
    results['stdout'] = stdout
    results['stderr'] = stderr
    results['rc'] = rc

    if rc != 0:
        results['msg'] = "The following command failed: " + cmd
        module.fail_json(**results)

    # Assumes Linux format for "df -m" looks like
    #   Filesystem                                            1M-blocks  Used Available Use% Mounted on
    #   /dev/mapper/luks-ddcfc87e-0baf-4ee0-8f54-64e9bbf0b485    975267 55328    907818   6% /home
    values = stdout.split("\n")[1]
    details = values.split()
    space = float(details[3])
    required_space = float(required_space)

    if space < required_space:
        results['msg'] = "Not enough space present in the provided download directory. " + str(round(required_space - space, 1)) + "MB more needed."
        module.fail_json(**results)


def check_requirements(module):
    '''
    Utility Function to check if the requirements are already satisfied or not (curl present)

    arguments:
        module (dict) : The Ansible module.

    returns:
        Nothing
    '''

    cmd = "ls /usr/bin/"

    check_curl = cmd + 'curl'

    rc, stdout, stderr = module.run_command(check_curl)

    results['cmd'] = cmd
    results['stdout'] = stdout
    results['stderr'] = stderr
    results['rc'] = rc

    if rc != 0:
        results['msg'] = "Curl is not present in the system, please install and rerun."
        module.fail_json(**results)

    results['msg'] += " Curl is present on the system, requirement satisfied!"


def check_for_updates(stdout):
    '''
    Utility function to check if "updates" are available in the response field from the last contact event request.
    This indicates that the fixes are now available for download.

    arguments:
        stdout (str) : Contains standard output of the curl command

    returns:
        True: If updates are available
        False: If updates are not available
    '''

    res = json.loads(stdout)

    try:
        if res["response_state"]["transactions"][softwareupdate_event_id]["response_object"]["updates"]:
            return True
        return False
    except KeyError:
        return False


def get_efd_response_error(res):
    '''
    Utility function to find an error reported by EFD for our transaction in the
    last contact response, for example:
      "response_object": {"response_code": 401, "error": "Client.Authentication.NotRecognized",
                          "error_description": "Invalid SAS credential: null", ...}
    EFD answers within a second or so in this case and will never provide "updates",
    so there is no point polling for the full 2 minutes.

    arguments:
        res (dict|str) : Parsed last contact response (or its JSON text)

    returns:
        str: Error description, or None if EFD did not report an error
    '''

    try:
        if not isinstance(res, dict):
            res = json.loads(res)
        obj = res["response_state"]["transactions"][softwareupdate_event_id]["response_object"]
        code = obj.get("response_code")
        error = obj.get("error")
        if error or (isinstance(code, int) and code >= 400):
            return "EFD rejected the request: response_code={} error={} description={!r} efd_transaction_id={}".format(
                code, error, obj.get("error_description", ""), obj.get("efd_transaction_id", ""))
    except (KeyError, ValueError, TypeError, AttributeError):
        pass
    return None


def check_response(stdout):
    '''
    Utility function to check if the connection was successfully made.

    arguments:
        stdout (str) : Contains standard output of the curl command

    returns:
        True : If the response was 200 (OK)
        False : In all the other cases (Except 200 OK response)
    '''

    res = json.loads(stdout)

    try:
        if res["transaction"]["rc"] == 200:
            return True
        return False
    except KeyError:
        return False


def check_for_authentication(module, stdout):
    '''
    Utility function to check that there was not any authentication related faliure.

    arguments:
        stdout (str) : Contains standard output of the command

    returns:
        True: If no authentication faliure was faced.
        False: If there was any type of authentication faliure.
    '''

    res = json.loads(stdout)

    try:
        res = res["response_state"]["transactions"][softwareupdate_event_id]["response_object"]["updates"][0]["error"]
        results['msg'] = "Following error was encountered: " + res
        return False
    except KeyError:
        if module.params['operation'] != "preview":
            results['entitlement_verified'] = True
        return True


def write_efd_log(text):
    '''Append a timestamped entry to efd_log_path (no-op when path is unset).'''
    if not efd_log_path:
        return
    ts = str(datetime.datetime.now())[:19]
    try:
        with open(efd_log_path, 'a', encoding='utf-8') as fh:
            fh.write('[{}] {}\n'.format(ts, text))
    except OSError:
        pass  # best-effort — never let logging crash the module


def send_curl_logged(module, step_label):
    '''Execute curl_cmd, log the command and response, return (rc, stdout, stderr).'''
    if efd_log_path:
        write_efd_log('CMD [{}]: {}\n'.format(step_label, curl_cmd))
    rc, stdout, stderr = module.run_command(curl_cmd)
    if efd_log_path:
        try:
            pretty = json.dumps(json.loads(stdout), indent=2)
        except (ValueError, TypeError):
            pretty = stdout or ''
        write_efd_log('--- RESPONSE [{}] rc={} ---\n{}\n'.format(step_label, rc, pretty))
        if stderr:
            write_efd_log('--- STDERR [{}] ---\n{}\n'.format(step_label, stderr))
    return rc, stdout, stderr


def dictionary_to_json(dict_val, payload_type):
    '''
    Utility Function to convert the user provided data from dictionary
    format to JSON format, which will be used to send POST requests.
    Generates a sequenced payload file and updates the global curl_cmd to
    reference it so that every call produces an inspectable file on disk.

    When efd_log_path is set the payload JSON is also appended to the log
    file so the full request body is preserved for post-mortem debugging.

    arguments:
        dict_val (dict): Payload dictionary to serialise.
        payload_type (str): Used as a human-readable label in the filename.

    returns:
        Nothing
    '''

    global curl_cmd
    global payload_seq

    payload_seq += 1
    # Co-locate payload files with the log when the download directory is known.
    dir_prefix = os.path.dirname(efd_log_path) + '/' if efd_log_path else ''
    payload_file = "{prefix}payloadfile_{pid}_{seq:03d}_{ptype}.json".format(
        prefix=dir_prefix, pid=payload_pid, seq=payload_seq, ptype=payload_type
    )
    payload_files.append(payload_file)

    with open(payload_file, "w", encoding="utf-8") as out_file:
        json.dump(dict_val, out_file, indent=4)

    # Rebuild curl_cmd to point at the new file; the URL and flags portion was
    # set in main() and is stored in curl_cmd_base.
    curl_cmd = curl_cmd_base + " -d @" + payload_file

    if efd_log_path:
        write_efd_log('--- REQUEST payload_type={} seq={:03d} ---\n{}\n'.format(
            payload_type, payload_seq, json.dumps(dict_val, indent=2)
        ))


def remove_json_file(module):
    '''
    Remove all payload files written during this module run.

    arguments:
        module (dict) : The Ansible module.

    returns:
        Nothing
    '''

    failed = []
    for f in payload_files:
        rc, stdout, stderr = module.run_command("rm " + f)
        if rc != 0:
            failed.append(f)

    if failed:
        results['msg'] += " Warning: could not remove payload file(s): " + ", ".join(failed)
    else:
        results['msg'] += " {:d} payload file(s) removed.".format(len(payload_files))


def wait_for_response(module):
    '''
    Utility function to keep sending the last contact request until the required response is received including
    download fix information.

    arguments:
        module (dict) : The Ansible module.
        cmd (str) : CURL command to send the payload.

    returns:
        Nothing
    '''

    # Cloud API suggests waiting up to 2 minutes for a response to last contact request indicating
    # the fixes are available ("updates" response section provided)
    counter = 0
    efd_error = None
    while counter <= 11:
        time.sleep(10)
        rc, stdout, stderr = module.run_command(curl_cmd)
        if check_for_updates(stdout):
            break
        efd_error = get_efd_response_error(stdout)
        if efd_error:
            break
        counter += 1

    results['cmd'] = curl_cmd
    results['rc'] = rc
    results['stderr'] = stderr
    results['stdout'] = stdout

    if efd_error:
        results['msg'] += " " + efd_error
        module.fail_json(**results)
    elif counter > 11 and not check_for_updates(stdout):
        results['msg'] += " Request timed out. The request for fixes was not satisifed within 2 minutes."
        module.fail_json(**results)
    else:
        if not check_for_authentication(module, stdout):
            module.fail_json(**results)
        results['msg'] += " Response received."


def extract_number_after_char(text, char):
    """
    Returns number string after a specified character (e.g., -)

    Arguments:
        text (str): The text string.
        char (char): The character the precedes a number string (e.g., =).

    Returns:
        str: The number string. None on failure.
    """
    # Pattern explanation:
    # (?<={char}) looks for the character 'char' (positive lookbehind)
    # \\s* matches zero or more whitespace characters
    # (\\d+\\.?\\d*) captures the number (one or more digits, optional dot, optional more digits)
    pattern = rf"(?<={char})\s*(\d+\.?\d*)"
    match = re.search(pattern, text)
    if match:
        return match.group(1)
    return None


def sha_checksum(filename, sha_num, block_size=65536):
    """
    Calculates the checksum of a file for various SHA hash algorithms (e.g., SHA-256).

    Arguments:
        filename (str): The path to the file.
        sha_num (int): SHA algorithm number, e.g., 256 for SHA-256.
        block_size (int): The size of chunks to read the file in (default: 65536 bytes).

    Returns:
        str: The hexadecimal representation of the SHA checksum.
    """
    sha_method = "sha" + str(sha_num)
    sha_hash = getattr(hashlib, sha_method)()
#    sha256_hash = hashlib.sha256()
    with open(filename, 'rb') as f:
        # Read the file in chunks and update the hash object
        for block in iter(lambda: f.read(block_size), b''):
            sha_hash.update(block)
    return sha_hash.hexdigest()


def get_URLs(module):
    '''
    Function to retreive the download URLs from the JSON response.
    Send post(s) with last contact event until download URLs are provided by the cloud API.

    arguments:
        module (dict) - The Ansible module

    returns:
        tuple: (URLs (list of str), efd_transaction_id (str|None))
    '''

    global size_of_file
    size_of_file = 0

    # Payload for last contact event request
    generate_payload(module, "download")

    wait_for_response(module)

    res = json.loads(results['stdout'])

    # Extract the actual efd_transaction_id from last contact response
    efd_txn_id = None
    try:
        txn = res["response_state"]["transactions"][softwareupdate_event_id]
        obj = txn.get("response_object", {})
        efd_txn_id = obj.get("efd_transaction_id")
    except (KeyError, ValueError, TypeError):
        pass

    if not efd_txn_id:
        results['msg'] = "Could not retrieve efd_transaction_id from last contact event response."
        module.fail_json(**results)

    results["updates"] = res["response_state"]["transactions"][softwareupdate_event_id]["response_object"]["updates"]
    fields = res["response_state"]["transactions"][softwareupdate_event_id]["response_object"]["updates"]

    URLs = []

    for fix_group in fields:
        for keys in fix_group["files"]:
            URLs.append(keys["url"])
            size_of_file += keys['size']

    if URLs:
        return URLs, efd_txn_id
    else:
        results['msg'] = "Could not retrieve the URLs with last contact event request."
        module.fail_json(**results)


def generate_event_details():
    '''
    Utility function to generate get event_time and event_time_ms

    arguments: None

    returns:
        Nothing
    '''

    global event_time
    global event_time_ms

    event_time_ms = round(time.time() * 1000)
    event_time = str(datetime.datetime.now()).split('.', maxsplit=1)[0]


def generate_event_id(asset, asset_id):
    '''
    Utility function to generate the event id.

    arguments:
        module (dict) : The Ansible module.
        asset (str) : Asset information (type and model)
        asset_id (str) : Asset ID (serial number)

    returns:
        event_id (str) - Contains event_id that will be sent in the JSON payload.
    '''

    global event_id

    event_id = "IBM_IBMi_Ansible"

    event_id += "_" + asset
    event_id += "_" + asset_id
    event_id += "_" + str(event_time_ms)

    # event_id will look like the following: IBM_IBMi_Ansible_XXXX-XXX_XX-XXXXX_1687344006365
    return event_id


def generate_event_header(module, payload_type):
    '''
    Utility funtion for generating header of the event.

    arguments:
        module (dict) - The Ansible module
        payload_type (str) - Signifies the type of event (software_update, geturl, download or confirm_response)

    returns:
        event_header (dict) - Dictionary containing all the required details that need to go inside the event header.
    '''

    global softwareupdate_event_id
    global getresponse_event_id
    global confirmresponse_event_id

    event_header = {}
    if payload_type in ("post", "downloadpost", "imagepost", "statuspost"):
        event_header["event_type"] = "software_update"

    elif payload_type in ("geturl", "download"):
        event_header["event_type"] = "last_contact"

    else:
        # payload_type == "confirm"
        if not (payload_type == "confirm"):
            results['msg'] = "payload_type confirm expected and instead is " + payload_type
            module.fail_json(**results)
        event_header["event_type"] = "confirm_response"

    event_header["event_id"] = event_header["event_type"] + "_" + event_id

    if payload_type in ("post", "downloadpost", "imagepost", "statuspost"):
        softwareupdate_event_id = event_header["event_id"]
    elif payload_type in ("geturl", "download"):
        getresponse_event_id = event_header["event_id"]
    else:
        # payload_type == "confirm"
        if not (payload_type == "confirm"):
            results['msg'] = "payload_type confirm expected and instead is " + payload_type
            module.fail_json(**results)
        confirmresponse_event_id = event_header["event_id"]

    event_header["event_time"] = event_time
    event_header["event_time_ms"] = event_time_ms

    return event_header


def generate_post_body(module):
    '''
    Utility function that generates the body for the event part of the payload for POST method (preview specific fix).

    arguments:
       module (dict) - The Ansible module

    returns:
        event_body (dict) - Dictionary containing information which will go inside the body of the
                            payload for POST method.
    '''

    credentials = {}
    mtsn_info = {}
    ptf_id = module.params['ptf_id']

    event_body = {
        "action": "IBM i fix entitled by MTSN",
        "operation": "order_software",
        "request_type": "preview_specific_fix",
        "description": "Preview fix",
        "component": "system",
        "efd_product": "ibm/IBM i",
        "expand_groups": True,
    }

    # include_requisites applies only to individual PTFs (non-SF-prefixed IDs).
    # It is silently ignored for group, cumulative, and TR IDs (SF-prefixed).
    include_requisites = module.params['include_requisites']
    ptf_id_for_check = ptf_id[0] if isinstance(ptf_id, list) else ptf_id
    if include_requisites and not is_group_ptf_id(ptf_id_for_check):
        event_body["include_requisites"] = True

    if isinstance(ptf_id, list):
        event_body["update_ids"] = ptf_id
    else:
        event_body["update_ids"] = [ptf_id]

    mtsn_info["machine_type"] = server_credentials["machine_type"]
    mtsn_info["serial_number"] = server_credentials["serial_number"]
    mtsn_info["country"] = server_credentials["country"]

    credentials["mtsn"] = [mtsn_info]

    event_body["credentials"] = credentials

    return event_body


def generate_geturl_body():
    '''
    Utility function that generates the body for the event part of the payload for getting the fixes (last contact event).

    arguments: None

    returns:
        event_body (dict) - Dictionary containing information which will go inside the body of
                            the payload for getting the fixes.
    '''

    event_body = {}

    event_body["description"] = "Check on progress of software update with last contact event"
    event_body["enable_response_detail"] = True

    enable_response_detail_filter = []
    enable_response_detail_filter.append(softwareupdate_event_id)
    event_body["enable_response_detail_filter"] = enable_response_detail_filter

    event_body["component"] = "system"

    return event_body


def generate_confirm_body():
    '''
    Utility function that generates the body for the event part of the payload for confirming the response.

    arguments: None

    returns:
        event_body (dict) - Dictionary containing information which will go inside the body of the payload
                            for confirming the response.
    '''

    event_body = {}
    event_body["description"] = "Confirm response from earlier software update"
    event_body["event_transaction_id"] = softwareupdate_event_id
    event_body["event_type"] = "software_update"
    event_body["component"] = "system"

    return event_body


def generate_downloadpost_body(module):
    '''
    Utility function that generates the body for the event part of the payload for getting the URLs.

    arguments:
        module (dict) - The Ansible module

    returns:
        event_body (dict) - Dictionary containing information which will go inside the body of the payload
                            for getting the URLs.
    '''

    credentials = {}
    mtsn_info = {}
    ptf_id = module.params['ptf_id']

    event_body = {
        "action": "IBM i fix entitled by MTSN",
        "operation": "order_software",
        "request_type": "specific_fix",
        "description": "Single fix entitled by MTSN",
        "component": "system",
        "efd_product": "ibm/IBM i",
        "url_list": True,
        "expand_groups": True,
    }

    # include_requisites applies only to individual PTFs (non-SF-prefixed IDs).
    # It is silently ignored for group, cumulative, and TR IDs (SF-prefixed).
    include_requisites = module.params['include_requisites']
    ptf_id_for_check = ptf_id[0] if isinstance(ptf_id, list) else ptf_id
    if include_requisites and not is_group_ptf_id(ptf_id_for_check):
        event_body["include_requisites"] = True

    if isinstance(ptf_id, list):
        event_body["update_ids"] = ptf_id
    else:
        event_body["update_ids"] = [ptf_id]

    mtsn_info["machine_type"] = server_credentials["machine_type"]
    mtsn_info["serial_number"] = server_credentials["serial_number"]
    mtsn_info["country"] = server_credentials["country"]
    credentials["mtsn"] = [mtsn_info]

    event_body["credentials"] = credentials

    return event_body


def generate_download_body():
    '''
    Utility function that generates the body for the event part of the payload for getting the URLs for a particular fix (last contact event posted)

    arguments: None

    returns:
        event_body (dict) - Dictionary containing information which will go inside the body of
                            the payload for getting the URLs for fix.
    '''

    event_body = {}

    event_body["description"] = "Check on progress of software update with last contact event"
    event_body["enable_response_detail"] = True

    enable_response_detail_filter = []
    enable_response_detail_filter.append(softwareupdate_event_id)
    event_body["enable_response_detail_filter"] = enable_response_detail_filter

    event_body["component"] = "system"

    return event_body


def generate_event(module, payload_type):
    '''
    Utility function to generate the event for the JSON object that will be sent in the JSON payload.

    arguments:
        payload_type (str) - Contains the type of request for which the event needs to be generated

    returns:
        event (list) - Dictionary inside a list containing required information about the event.

    This part is being generated here :

    "events":[
    {
        "header":{
            "event_type":"software_update",
            "event_id": "software_update_IBM_IBMi_Ansible_Test_XXXX-XXX_XX-XXXXX-1768593293784",
            "event_time": "2026-01-16 13:54:53",
            "event_time_ms": 1768593293784
        },
        "body":{
            "action": "Fix entitled by MTSN",
            "operation": "order_software",
            "request_type": "specific_fix",
            "description": "Single fix with deps entitled by MTSN",
            "component": "system",
            "efd_product": "ibm/IBM i",
            "url_list": true,
            "include_requisites": true,
            "expand_groups": true,
            "update_ids": [
                "SJ08024"
            ],
            "credentials": {
                "mtsn": [
                {
                  "machine_type": "XXXX",
                  "serial_number": "XXXXXXX",
                  "country": "US"
                }
              ]
            }
        }
    }
  ]
    '''

    events = {}

    events["header"] = generate_event_header(module, payload_type)

    if payload_type == "post":
        events["body"] = generate_post_body(module)

    elif payload_type == "geturl":
        events["body"] = generate_geturl_body()

    elif payload_type == "download":
        events["body"] = generate_download_body()

    elif payload_type == "downloadpost":
        events["body"] = generate_downloadpost_body(module)

    elif payload_type == "imagepost":
        events["body"] = generate_imagepost_body(module)

    elif payload_type == "statuspost":
        # efd_txn_id is injected via a module-level temporary; see generate_payload()
        events["body"] = generate_statuspost_body(module, statuspost_efd_txn_id)

    else:
        # payload_type == "confirm"
        if not (payload_type == "confirm"):
            results['msg'] = "payload_type confirm expected and instead is " + payload_type
            module.fail_json(**results)
        events["body"] = generate_confirm_body()

    events_list = []
    events_list.append(events)

    return events_list


def generate_payload(module, payload_type, efd_txn_id=None):
    '''
    Function to generate the payload in json format and write it to the payload file.

    arguments:
        module - The Ansible module
        payload_type - Type of payload that needs to be created
        efd_txn_id (str, optional) - efd_transaction_id for "statuspost" payloads.
    returns:
        payload_json (JSON) - A JSON object containing payload.

    The payload will look like this:

    {
        "agent":"IBMi_Ansible",
        "api_key":"IBM_IBMi_Ansible_call_home_connect_28aG*712b_kba9wIUks*_9Jlsio#142",
        "private_key":"IBM_IBMi_Ansible_J8*1@#_kIj&^Hyh@1",
        "target_space":"prod",
        "asset":"XXXX-YYY",
        "asset_id":"XX-XXXXX",
        "asset_type":"Power",
        "asset_vendor":"IBM",
        "asset_virtual_id":"0000000000000000",
        "country_code":"US",
        "event_id": "IBM_IBMi_Ansible_XXXX-XXX_XX-XXXXX_1768596159965",
        "event_time": "2026-01-16 15:00:00",
        "event_time_ms": 1768596159965,
        "type":"eccnext_apisv1s",
        "version":"1.0.0.1",
        "software_level":{
            "name":"IBM_IBMi_Version",
            "vrmf":"7.4"
        },
        "events":[
        {
            "header":{
                "event_type":"software_update",
                "event_id": "software_update_IBM_IBMi_Ansible_Test_XXXX-XXX_XX-XXXXX-1768593293784",
                "event_time": "2026-01-16 13:54:53",
                "event_time_ms": 1768593293784
            },
            "body":{
                "action": "Fix entitled by MTSN",
                "operation": "order_software",
                "request_type": "specific_fix",
                "description": "Single fix with deps entitled by MTSN",
                "component": "system",
                "efd_product": "ibm/IBM i",
                "url_list": true,
                "include_requisites": true,
                "expand_groups": true,
                "update_ids": [
                    "SJ08024"
                ],
                "credentials": {
                    "mtsn": [
                    {
                        "machine_type": "XXXX",
                        "serial_number": "XXXXXXX",
                        "country": "US"
                    }
                  ]
                }
            }
        }
    ]
}

    '''

    global statuspost_efd_txn_id
    if efd_txn_id is not None:
        statuspost_efd_txn_id = efd_txn_id

    credentials = server_credentials
    software_level_info = {}

    payload["agent"] = "IBMi_Ansible"
    payload["api_key"] = "IBM_IBMi_Ansible_call_home_connect_28aG*712b_kba9wIUks*_9Jlsio#142"
    payload["private_key"] = "IBM_IBMi_Ansible_J8*1@#_kIj&^Hyh@1"
    payload["target_space"] = target_space
    payload["asset"] = credentials['machine_type'] + "-" + credentials['machine_model']
    payload["asset_id"] = credentials['serial_number'][:2] + "-" + credentials['serial_number'][2:]
    payload["asset_virtual_id"] = "0000000000000000"
    payload["asset_type"] = "Power"
    payload["asset_vendor"] = "IBM"
    payload["country_code"] = credentials['country']
    payload["type"] = "eccnext_apisv1s"
    payload["version"] = "1.0.0.1"
    payload["analytics_event_source_type"] = "asset_event"
    payload["analytics_type"] = payload["asset"]
    payload["analytics_instance"] = payload["asset_id"]
    payload["analytics_virtual_id"] = "0000000000000000"
    payload["analytics_group"] = "IBM"
    payload["analytics_category"] = "Power"

    generate_event_details()
    payload["event_time"] = event_time
    payload["event_time_ms"] = event_time_ms

    software_level_info["name"] = "IBM_IBMi_Version"
    # Provide an IBM i release in 'software_level' base field to satisfy protocol
    release = 'V7R6M0'
    # Short release form such as "7.6" for "V7R6M0"
    software_level_info["vrmf"] = release[1] + "." + release[3]
    payload["software_level"] = software_level_info

    # Value of event_id = will be something like this: IBM_IBMi_Ansible_XXXX-XXX_XXXXXXXXXXXX_1687344006365
    payload["event_id"] = generate_event_id(payload["asset"], payload["asset_id"])

    events = generate_event(module, payload_type)
    payload["events"] = events

    dictionary_to_json(payload, payload_type)


def read_xml_file(filename):
    '''
    Read and parse an XML file into Element Tree (ET) and return the root element of ET.
    '''

    tree = ET.parse(filename)
    root = tree.getroot()

    return root


def extract_xml_file_info(module, filename):
    '''
    Extract the product ID, release information, PTF ID for the PTF from the XML file, <PTF ID>.dd.xml.

    Returns dict with entries {"ptf_id": <ptf_id>, "product_id": <product_id>, "release:" <release>}.
    '''

    info = {}

    root = read_xml_file(filename)
    if not (root is not None):
        results['msg'] = "Expected ET root with file: " + filename
        module.fail_json(**results)

    # Define utilized namespaces in PTF XML file
    ns_sdd_dd = 'http://docs.oasis-open.org/sdd/ns/deploymentDescriptor'
    ns_sdd_common = 'http://docs.oasis-open.org/sdd/ns/common'

    # Find element for "sdd-dd:InstallableUnit"
    IU_element = root.find(f'{{{ns_sdd_dd}}}InstallableUnit')
    if not (IU_element is not None):
        results['msg'] = "Expected defined InstallableUnit element"
        module.fail_json(**results)

    # Find element for "sdd-common:Identity"
    Identity_element = IU_element.find(f'{{{ns_sdd_dd}}}Identity')
    if not (Identity_element is not None):
        results['msg'] = "Expected defined Identity element"
        module.fail_json(**results)

    # Product ID is attribute of Identity element
    product_id = Identity_element.attrib.get('softwareID')
    if not (product_id is not None):
        results['msg'] = "Expected defined softwareID attribute for Identity element"
        module.fail_json(**results)

    # Grab release (Version) and PTF ID (Name) from children of Identity element
    Version_element = Identity_element.find(f'{{{ns_sdd_common}}}Version')
    release = Version_element.text

    ptf_id_element = Identity_element.find(f'{{{ns_sdd_common}}}Name')
    ptf_id = (ptf_id_element.text).split()[0]

    # results['msg'] += " Debug extract_xml_file_info. Product ID: " + product_id + " release: " + release + " ptf id: " + ptf_id
    info = {"ptf_id": ptf_id, "product": product_id, "release": release}

    return info


def download_fix(module, URLs, use_repo_db=False, database=None, efd_txn_id=None):
    '''
    Function to download the fix(es) from the provided URL link(s).

    arguments:
        module (dict) - The Ansible module
        URLs (str) - fix URLs
        use_repo_db (bool) - When True, write a DOWNLOADED download_status record
            and one single_ptf_info record per downloaded PTF to the repo DB.
        database (str|None) - Path to the SQLite3 repo database; only used when
            use_repo_db is True.
        efd_txn_id (str|None) - EFD transaction ID for the download.

    returns:
        Nothing
    '''

    global size_of_file

    size_of_file /= 1000000
    check_space(module, size_of_file)

    # Retreive expected file size and encoded checksum with hash type corresponding to URLs from response update
    fields = results["updates"]
    file_sizes = []
    file_enc_checksums = []
    hash_types = []
    download_list = []

    for fix_group in fields:
        for keys in fix_group["files"]:
            file_sizes.append(keys["size"])
            file_enc_checksums.append(keys['hash'])
            hash_types.append(keys['hashAlgorithm'])

    # Download each file
    for index, link in enumerate(URLs):
        filename = link.split('/')[-1]
        directory = module.params['directory']

        if directory[-1] != '/':
            directory += '/'
        location = directory

        location += filename

        # urlretrieve will be used to download the file from the retrieved URL.
        # TODO: error handling, timeout?
        urllib.request.urlretrieve(link, location)

        # Verify file sizes match (once cloud API bug is fixed)
        size = os.path.getsize(location)
        # results['msg'] += " Index " + str(index) + " File: " + location + " Expected size: " + str(file_sizes[index]) + " Size: " + str(size)

        # Assert "SHA-" hash algorithm is being used as expected, so we fall over if something unexpected is added.
        if not (hash_types[index][0:4] == "SHA-"):
            results['msg'] = "Expected checksum hash algorithm SHA-X, but instead got: " + hash_types[index]
            module.fail_json(**results)

        # Verify downloaded file checksum matches what the cloud API provided.
        sha_num = extract_number_after_char(hash_types[index], '-')
        checksum = sha_checksum(location, sha_num, 65536)
        base64_str = file_enc_checksums[index]
        decoded_bytes = base64.b64decode(base64_str)
        hex_string = decoded_bytes.hex()
        # results['msg'] += " File: " + location + " Provided checksum: " + hex_string + " checksum: " + checksum + " hash alg: " + hash_types[index]
        if checksum != hex_string:
            results['msg'] = " Downloaded file checksum mismatch. File: " + filename + " Expect checksum: " + hex_string + ", File checksum: " + checksum
            module.fail_json(**results)

        extension = Path(filename).suffix
        # Create symlink for expected cover letter name to transfer to IBM i system (<ptf_id>.50.txt -> Q<ptf_id>.MBR). Ignore if it already exists.
        if extension == ".txt":
            coverletter_name = "Q" + Path(Path(filename).stem).stem + ".MBR"
            try:
                os.symlink(directory + filename, directory + coverletter_name)
            except FileExistsError:
                pass

        # Extract PTF information for returned download list from the XML information file
        if extension == ".xml":
            xml_info = extract_xml_file_info(module, location)
            ptf_id = Path(Path(filename).stem).stem
            # results['msg'] += " extract_xml_file_info file ptf_id: " + ptf_id + " from filename ptf_id: " + xml_info["ptf_id"] + "."
            # Generate new entry for download_list
            savefile_name = "Q" + ptf_id + ".FILE"
            results['msg'] += " Adding PTF to download_list: " + ptf_id + "."
            # file_path is the full symlink path (directory + Q<ptf>.FILE), matching
            # the SNDPTFORD convention and the async path, so that ibmi_fix_repo
            # action=find checksum=true can locate and verify the file.
            download_list.append(xml_info | {"file_name": savefile_name, "file_path": directory + savefile_name, "delivery_format": "*SAVF", "source": "cloud"})

        # Create symlink for expected save file name to transfer to IBM i system (<ptf_id>.savf -> Q<ptf_id>.FILE). Ignore if it already exists.
        if extension == ".savf":
            savefile_name = "Q" + Path(filename).stem + ".FILE"
            try:
                os.symlink(directory + filename, directory + savefile_name)
            except FileExistsError:
                pass

    results['download_list'] = download_list
    results['msg'] += " The fix has been downloaded and checksums verified."
    results['changed'] = True

    if use_repo_db and database and download_list:
        try:
            primary_ptf_id = module.params['ptf_id']
            if isinstance(primary_ptf_id, list):
                primary_ptf_id = primary_ptf_id[0]
            # Use the real EFD transaction ID as order_id, consistent with the async path.
            db_write_downloaded(database, primary_ptf_id, directory, efd_txn_id=efd_txn_id)
            results['msg'] += " DOWNLOADED record written to repo DB ({}).".format(database)
            # Populate order_id and description from the EFD response so single_ptf_info
            # records match what the async path produces.
            efd_description = fields[0].get('description') if fields else None
            for entry in download_list:
                entry['order_id'] = efd_txn_id
                entry['description'] = efd_description
            db_write_single_ptf_info(database, download_list)
            results['msg'] += " {} single_ptf_info record(s) written to repo DB.".format(len(download_list))
        except Exception as e:
            results['msg'] += " Warning: could not write to repo DB: {}".format(str(e))


####################################################################################
# Virtual Image Protocol Functions (Phase 1)
####################################################################################


def parse_process_time(pt_string):
    '''
    Parse the EFD processTime string to an integer number of seconds.

    The EFD protocol document specifies processTime in the format "PTxS" where x is
    the number of seconds (e.g. "PT120S" = 120 seconds).  Only this PTxS form is
    expected from EFD for IBM i virtual image builds.

    arguments:
        pt_string (str): processTime string from EFD response (e.g. "PT120S").

    returns:
        int: Seconds to wait.  Falls back to 120 if the string cannot be parsed.
    '''

    if not pt_string:
        return 120

    m = re.match(r'^PT(\d+)S$', pt_string.upper())
    if m:
        return int(m.group(1))

    # Defensive fallback: bare integer string
    try:
        return int(pt_string)
    except ValueError:
        return 120


def is_group_ptf_id(ptf_id):
    '''
    Return True if ptf_id is a PTF group, cumulative package, or Technology Refresh ID.

    All PTF group, cumulative package, and Technology Refresh (TR) IDs on IBM i use
    the prefix "SF" followed by five digits (e.g. "SF99965", "SF99740", "SF99967").
    TRs are delivered as group PTFs under the same SF-prefixed naming scheme.
    Individual fix PTF IDs use a different two-letter prefix (e.g. "SJ08024",
    "SI73543").

    The include_requisites field in the EFD software_update body is only applicable
    to non-SF-prefixed (individual PTF) IDs.

    arguments:
        ptf_id (str): A single PTF identifier string.

    returns:
        bool: True if this is an SF-prefixed group/cumulative/TR PTF ID.
    '''

    return ptf_id.strip().upper().startswith("SF")


def generate_imagepost_body(module):
    '''
    Generate the software_update event body for step 1 of the virtual image protocol
    (iso_create=true).

    For SF-prefixed IDs (PTF groups, cumulatives, and Technology Refreshes),
    update_scope is omitted; EFD delivers the latest level by default.
    For individual PTF IDs (all non-SF prefixed IDs), include_requisites is added
    when requested.

    arguments:
        module (dict): The Ansible module.

    returns:
        event_body (dict): Body dict for the software_update event.
    '''

    credentials = {}
    mtsn_info = {}
    ptf_id = module.params['ptf_id']

    event_body = {
        "action": "IBM i fix entitled by MTSN",
        "operation": "order_software",
        "request_type": "specific_fix",
        "description": "Single fix entitled by MTSN",
        "component": "system",
        "efd_product": "ibm/IBM i",
        "url_list": True,
        "iso_create": True,
    }

    if isinstance(ptf_id, list):
        event_body["update_ids"] = ptf_id
        ids_for_check = ptf_id
    else:
        event_body["update_ids"] = [ptf_id]
        ids_for_check = [ptf_id]

    # For SF-prefixed IDs (groups, cumulatives, TRs) EFD always delivers the latest
    # level; update_scope is not sent because it cannot be used to select a level.
    # For individual PTF IDs, include_requisites is sent when requested --
    # EFD does not auto-include requisites for individual PTF image requests the way
    # it does for group PTFs.
    # Use the first ID to determine the type — a mixed list is not a supported case.
    if not is_group_ptf_id(ids_for_check[0]):
        include_requisites = module.params['include_requisites']
        if include_requisites:
            event_body["include_requisites"] = True

    mtsn_info["machine_type"] = server_credentials["machine_type"]
    mtsn_info["serial_number"] = server_credentials["serial_number"]
    mtsn_info["country"] = server_credentials["country"]
    credentials["mtsn"] = [mtsn_info]

    event_body["credentials"] = credentials

    return event_body


def generate_statuspost_body(module, efd_txn_id):
    '''
    Generate the software_update event body for step 4 of the virtual image protocol
    (request_type="status").

    arguments:
        module (dict): The Ansible module.
        efd_txn_id (str): The efd_transaction_id from the step 2 last_contact response.

    returns:
        event_body (dict): Body dict for the status software_update event.
    '''

    credentials = {}
    mtsn_info = {}
    ptf_id = module.params['ptf_id']

    event_body = {
        "action": "IBM i fix entitled by MTSN",
        "operation": "order_software",
        "request_type": "status",
        "description": "Single fix entitled by MTSN",
        "component": "system",
        "efd_product": "ibm/IBM i",
        "url_list": True,
        "efd_transaction_id": efd_txn_id,
    }

    if isinstance(ptf_id, list):
        event_body["update_ids"] = ptf_id
    else:
        event_body["update_ids"] = [ptf_id]

    mtsn_info["machine_type"] = server_credentials["machine_type"]
    mtsn_info["serial_number"] = server_credentials["serial_number"]
    mtsn_info["country"] = server_credentials["country"]
    credentials["mtsn"] = [mtsn_info]

    event_body["credentials"] = credentials

    return event_body


def get_image_files(module, process_time, efd_txn_id):
    '''
    Poll EFD until state="complete.available".

    Outer loop: issues a fresh statuspost (step 4) each iteration.  EFD only
    produces a live backend response when it receives a new software_update
    event; re-querying last_contact against the same step-4 event ID returns
    a frozen cached snapshot.

    Inner loop: polls last_contact (step 5) up to max_lc_polls times (every
    20s, up to 2 minutes) per EFD best practice.  Returns immediately on
    complete.available.  If still processing after max_lc_polls attempts, the
    inner loop exits and the outer loop issues a new statuspost.

    After all last_contact attempts for a given statuspost, a confirm_response
    (step 6) frees the EFD resource before the next statuspost is sent.

    Sleeps for process_time seconds first (from the EFD processTime field in
    the step 2 response).

    arguments:
        module (dict): The Ansible module.
        process_time (int): Seconds to sleep before the poll loop begins.
        efd_txn_id (str): The efd_transaction_id from step 2, passed to each
                          fresh statuspost.

    returns:
        list: The files[] array from updates[0] when state is "complete.available".
    '''

    if process_time > 0:
        results['msg'] += " Waiting {:d}s for EFD ISO build (processTime).".format(process_time)
        time.sleep(process_time)

    # Outer loop: each iteration sends a fresh statuspost and then polls
    # last_contact up to max_lc_polls times before issuing a new statuspost.
    # TODO: restore max_sp_polls=6 once EFD image protocol is confirmed working.
    sp_poll = 0
    max_sp_polls = 10   # DEBUG: outer iterations; reduce to 6 for production
    max_lc_polls = 4    # inner last_contact polls per statuspost (4 x 30s = 2 min)
    while sp_poll < max_sp_polls:
        # Step 4 (repeated) -- fresh statuspost forces EFD to re-query the backend.
        generate_payload(module, "statuspost", efd_txn_id=efd_txn_id)
        rc_sp, stdout_sp, stderr_sp = send_curl_logged(
            module, 'step4/statuspost sp={:d}'.format(sp_poll))
        results['msg'] += " [step4/sp={:d} statuspost rc={}]".format(sp_poll, rc_sp)
        if not check_response(stdout_sp):
            results['msg'] += " Step 4 statuspost failed at sp_poll {:d}.".format(sp_poll)
            module.fail_json(**results)

        # Inner loop: poll last_contact every 30s for up to 2 minutes.
        lc_poll = 0
        while lc_poll < max_lc_polls:
            # Wait 30s before retrieving the response via last_contact.
            time.sleep(30)

            # Step 5 (repeated) -- last_contact filtered on fresh statuspost event_id.
            generate_payload(module, "download")
            rc, stdout, stderr = send_curl_logged(
                module, 'step5/last_contact sp={:d} lc={:d}'.format(sp_poll, lc_poll))
            results['cmd'] = curl_cmd
            results['rc'] = rc
            results['stderr'] = stderr
            results['stdout'] = stdout

            state = ""
            efd_delta = ""
            update_time = ""
            try:
                res = json.loads(stdout)
                efd_error = get_efd_response_error(res)
                if efd_error:
                    results['msg'] += " " + efd_error
                    module.fail_json(**results)
                txn = res["response_state"]["transactions"][softwareupdate_event_id]
                obj = txn["response_object"]
                state = obj.get("state", "")
                efd_delta = obj.get("times", {}).get("efd_delta", "")
                update_time = txn.get("update_time", "")
                if state == "complete.available":
                    results["updates"] = obj["updates"]
                    # Aggregate files across all updates entries (e.g. cumulative/multi-package orders)
                    files = []
                    for update in obj.get("updates", []):
                        files.extend(update.get("files", []))
                    results['msg'] += " EFD image ready (complete.available)."
                    # Step 6 -- confirm_response to free the final statuspost resource.
                    confirm_json(module)
                    return files
            except (KeyError, IndexError, ValueError) as e:
                results['msg'] += " [DEBUG sp={:d} lc={:d} parse_error={}]".format(
                    sp_poll, lc_poll, str(e)
                )

            results['msg'] += " [step5 sp={:d} lc={:d} state={!r} efd_delta={!r} update_time={!r} rc={}]".format(
                sp_poll, lc_poll, state, efd_delta, update_time, rc
            )
            lc_poll += 1

        # Step 6 -- confirm_response to free this statuspost's EFD resource.
        confirm_json(module)
        sp_poll += 1

    total_s = process_time + sp_poll * max_lc_polls * 30
    results['msg'] += (
        " Timed out waiting for EFD ISO build after {:d}s"
        " ({:d} statuspost(s) x {:d} last_contact polls x 30s).".format(
            total_s, sp_poll, max_lc_polls
        )
    )
    module.fail_json(**results)


def derive_image_filename(f):
    '''
    Derive the filename for an EFD image file entry.

    Uses the last path segment of files[].url (or the first URL from files[].urls).
    Falls back to the last segment of files[].dataURI (a relative path whose final
    segment matches url) if url is absent or blank.

    arguments:
        f (dict): A single entry from the EFD files[] array.

    returns:
        str: Filename, or empty string if it cannot be determined.
    '''
    url = f.get("url", "")
    # Fall back to urls array if top-level url is blank
    if not url and f.get("urls"):
        first_url = f["urls"][0]
        url = first_url.get("url", "") if isinstance(first_url, dict) else str(first_url)
    filename = url.split('/')[-1] if url else ""
    if not filename:
        data_uri = f.get("dataURI", "")
        filename = data_uri.split('/')[-1] if data_uri else ""
    return filename


def parse_group_level_from_txt(file_path):
    '''
    Parse the group PTF level from a downloaded EFD readme .TXT file.

    Two patterns are recognised:
      - Group PTF download:     a line containing "SF#####  Level N" under the
                                "Group PTF Ordered" section, e.g. "SF99963  Level 3".
                                Returns (level_string, True).
      - Individual PTF download: a line containing "Single PTFs Ordered:".
                                No level is present; returns (None, True).

    If neither pattern is found the TXT content is unexpected; returns (None, False)
    so the caller can treat it as an error.

    arguments:
        file_path (str): Absolute path to the downloaded .TXT file.

    returns:
        tuple: (group_level_str_or_None, recognised_bool)
            group_level_str_or_None -- level string (e.g. "3") for group PTFs, or
                                       None for individual PTFs or on read error.
            recognised_bool         -- True if the file matched a known format,
                                       False if the format was unrecognised.
    '''
    pattern_level = re.compile(r'[A-Z]{2}\d{5}\s+Level\s+(?P<level>\d+)')
    pattern_single = re.compile(r'Single PTFs Ordered')
    try:
        with open(file_path, 'r', encoding='utf-8', errors='replace') as fh:
            for line in fh:
                m = pattern_level.search(line)
                if m:
                    return m.group('level'), True
                if pattern_single.search(line):
                    return None, True
    except OSError:
        pass
    return None, False


def parse_individual_ptf_lines_from_txt(file_path):
    '''
    Parse every shipped PTF line from an individual PTF image readme .TXT file
    and return a list of dicts suitable for passing to db_write_single_ptf_info().

    The readme PTF table has one fixed-width line per PTF in the image.  The
    "Reason PTF Listed" column is ORDERED for the PTF that was requested and
    CO-REQ OF / PREREQ OF / IF-REQ OF / PE-RES OF for requisites; the Status
    column is "<<< Shipped >>>" for every PTF that is actually in the image:
      SJ11231   ORDERED              <<< Shipped >>>   5770SS1    V7R6M0
      SJ11230   CO-REQ OF    SJ11231 <<< Shipped >>>   5770SS1    V7R6M0
      SJ07199   PREREQ OF    SJ11230 <<< Shipped >>>   5770SS1    V7R6M0
    Superseded PTFs ("Sup'd by SJ#####") are not in the image and are skipped.
    Each shipped line yields one dict with keys ptf_id, product, and release.
    Entries where either ptf_id or product cannot be parsed are silently skipped.

    This function is only called for individual PTF image downloads
    (parse_group_level_from_txt returned (None, True)).  Group PTF readme files
    are not passed here.

    arguments:
        file_path (str): Absolute path to the downloaded .TXT readme file.

    returns:
        list: [{ptf_id, product, release}, ...], one entry per shipped line.
              Empty list on read error or if no parseable lines are found.
    '''
    pattern_ordered = re.compile(r'<<<\s*Shipped\s*>>>')
    pattern_ptf_id = re.compile(r'^\s*(\S+)')
    # Product IDs are 7 characters, e.g. 5770SS1, 5770999, 5770HAS.
    pattern_product = re.compile(r'\b(\d{4}[A-Z0-9]{3})\b')
    pattern_release = re.compile(r'(V\dR\d+M\d)')
    ptf_list = []
    try:
        with open(file_path, 'r', encoding='utf-8', errors='replace') as fh:
            for line in fh:
                if not pattern_ordered.search(line):
                    continue
                m_id = pattern_ptf_id.search(line)
                m_prod = pattern_product.search(line)
                if not m_id or not m_prod:
                    continue
                m_rel = pattern_release.search(line)
                ptf_list.append({
                    'ptf_id': m_id.group(1),
                    'product': m_prod.group(1),
                    'release': m_rel.group(1) if m_rel else '',
                })
    except OSError:
        pass
    return ptf_list


def download_image_files(module, files, dest_dir):
    '''
    Download virtual image files returned by the EFD API (step 5 files[] array).

    Two passes over files[] so that group_level from the readme is known before
    the download_list entries for .BIN volumes are built:

      Pass 1 -- "data/readme" entries: downloads the .TXT readme via
                urllib.request.urlretrieve() and parses it to determine whether
                this is a group PTF download (extracts "SF#####  Level N") or an
                individual PTF download ("Single PTFs Ordered:" section).  An
                unrecognised readme format is treated as a fatal error.  A readme
                download failure is non-fatal; group_level will be absent from
                download_list entries but the image volumes are still downloaded.
                For individual PTF downloads, all "<<< Shipped >>>" lines are also
                parsed into ptf_info_list (primary PTF + requisites) for repo DB use.

      Pass 2 -- "data/installable-unit.fix" entries: downloads each .BIN image
                volume, verifies the downloaded file size matches files[].size,
                and appends an entry to the returned download_list.  A download
                failure or size mismatch is fatal (module.fail_json).

    Filename: last path segment of files[].url.  Falls back to the last segment
    of files[].dataURI if url is absent or blank.

    arguments:
        module (dict): The Ansible module.
        files (list): files[] array from the EFD last_contact response.
        dest_dir (str): Local destination directory (already created by check_directory).

    returns:
        tuple: (download_list, ptf_info_list)
            download_list  -- one entry per "data/installable-unit.fix" .BIN volume.
            ptf_info_list  -- for individual PTF downloads: list of {ptf_id, product,
                              release, file_path} dicts (primary + requisites), each
                              with file_path pointing at the first .BIN volume so the
                              caller can write single_ptf_info records.  Empty list for
                              group PTF downloads (use fix_repo_extract_ptf_group_info).
    '''

    if dest_dir[-1] != '/':
        dest_dir += '/'

    ptf_id = module.params['ptf_id']
    if isinstance(ptf_id, list):
        ptf_id = ptf_id[0]

    group_level = None
    is_individual = False  # set True when readme confirms individual PTF format
    readme_location = None  # path to the downloaded readme, used for Pass 1b parsing
    download_list = []
    ptf_info_list = []

    # Pass 1: download readme(s) and extract group PTF level (or confirm individual PTF).
    # Individual PTF image downloads also include a readme but carry no level line;
    # group_level stays None in that case and is omitted from download_list entries.
    # Matches descriptors "data/readme", "metadata/readme.fix", or .txt extension.
    for f in files:
        desc = f.get("descriptor", "")
        filename = derive_image_filename(f)
        if (
            desc not in ("data/readme", "metadata/readme.fix")
            and not desc.endswith("readme.fix")
            and not filename.lower().endswith(".txt")
        ):
            continue
        if not filename:
            results['msg'] += " Warning: could not derive filename for readme entry: " + str(f)
            continue
        location = dest_dir + filename
        url = f.get("url", "")
        if not url and f.get("urls"):
            first_url = f["urls"][0]
            url = first_url.get("url", "") if isinstance(first_url, dict) else str(first_url)
        try:
            urllib.request.urlretrieve(url, location)
            results['msg'] += " Downloaded readme: " + filename
        except Exception as e:
            results['msg'] += " Warning: could not download readme {}: {}".format(filename, str(e))
            continue
        level, recognised = parse_group_level_from_txt(location)
        if not recognised:
            results['msg'] += " Error: readme {} did not match a known format (expected group PTF or individual PTF layout).".format(filename)
            module.fail_json(**results)
        if level is not None:
            group_level = level
            results['msg'] += " Group PTF download; group level from readme: " + group_level
        else:
            is_individual = True
            readme_location = location
            results['msg'] += " Individual PTF download; no group level in readme."

    # Pass 2: download image volumes, verify size, and build download_list.
    # Matches descriptors "data/installable-unit.fix", "data/installable-unit.image", or .bin/.iso extension.
    for f in files:
        desc = f.get("descriptor", "")
        filename = derive_image_filename(f)
        if (
            desc not in ("data/installable-unit.fix", "data/installable-unit.image")
            and not desc.startswith("data/installable-unit")
            and not filename.lower().endswith((".bin", ".iso"))
        ):
            continue
        if not filename:
            results['msg'] += " Warning: could not derive filename for image entry: " + str(f)
            continue
        expected_size = f.get("size", 0)
        location = dest_dir + filename
        url = f.get("url", "")
        if not url and f.get("urls"):
            first_url = f["urls"][0]
            url = first_url.get("url", "") if isinstance(first_url, dict) else str(first_url)
        try:
            urllib.request.urlretrieve(url, location)
        except Exception as e:
            results['msg'] += " Error: could not download image volume {}: {}".format(filename, str(e))
            module.fail_json(**results)
        actual_size = os.path.getsize(location)
        if expected_size > 0 and actual_size != expected_size:
            results['msg'] += (
                " Error: size mismatch for {}: expected {:d} bytes, got {:d} bytes.".format(
                    filename, expected_size, actual_size
                )
            )
            module.fail_json(**results)
        results['msg'] += " Downloaded image volume: {} ({:d} bytes).".format(filename, actual_size)
        entry = {
            "ptf_id": ptf_id,
            "file_path": dest_dir,
            "file_name": filename,
            "file_size": actual_size,
            "delivery_format": "*IMAGE",
        }
        if group_level is not None:
            entry["group_level"] = group_level
        download_list.append(entry)

    # Pass 1b: for individual PTF downloads, parse all ORDERED lines from the readme
    # now that the .BIN path is known (use the first volume as the shared file_path).
    if is_individual and readme_location and download_list:
        bin_path = download_list[0]["file_path"] + download_list[0]["file_name"]
        parsed = parse_individual_ptf_lines_from_txt(readme_location)
        for item in parsed:
            item['file_path'] = bin_path
        ptf_info_list = parsed
        results['msg'] += " Parsed {:d} PTF(s) from readme (primary + requisites).".format(len(ptf_info_list))

    return download_list, ptf_info_list


def start_image_download_async(module, use_repo_db, database):
    '''
    Begin a virtual image download asynchronously (Phase 2 wait=false path).

    Executes only steps 1-3 of the image protocol:
      Step 1 -- software_update POST (iso_create=true) to order the ISO from EFD.
      Step 2 -- last_contact loop to obtain efd_transaction_id and processTime.
      Step 3 -- confirm_response to acknowledge the EFD transaction.

    When use_repo_db is True, writes a PREPARING record to the SQLite repository
    database so that ibmi_download_fix_from_cloud_status can locate and manage
    the download later.

    Returns immediately after step 3 without waiting for the ISO to be built or
    downloaded.  The caller receives a download_list entry with
    download_status='PREPARING' and the efd_transaction_id that
    ibmi_download_fix_from_cloud_status uses to poll for completion.

    arguments:
        module (dict): The Ansible module.
        use_repo_db (bool): Whether to record the order in the repo DB.
        database (str): Path to the SQLite3 repository database.
    '''
    global efd_log_path

    check_directory(module)

    directory = module.params['directory']
    if directory:
        norm_dir = directory.rstrip('/') + '/'
        meta_dir = norm_dir + '_meta/'
        os.makedirs(norm_dir, exist_ok=True)
        os.makedirs(meta_dir, exist_ok=True)
        efd_log_path = meta_dir + 'efd_download.log'
        write_efd_log('=== start_image_download_async begin: directory={} ===\n'.format(norm_dir))

    # Step 1 -- software_update with iso_create=true
    send_imagepost(module)

    # Steps 2-3 -- last_contact (get efd_transaction_id + processTime) + confirm_response
    efd_txn_id, process_time = get_image_transaction(module)

    # Rename placeholder log to final efd_<txn_id>.log now that txn_id is known.
    if efd_log_path and efd_txn_id:
        new_path = os.path.dirname(efd_log_path) + '/efd_{}.log'.format(efd_txn_id)  # stays in _meta/
        try:
            os.rename(efd_log_path, new_path)
            efd_log_path = new_path
            write_efd_log('=== efd_transaction_id={} process_time={}s ===\n'.format(
                efd_txn_id, process_time))
        except OSError:
            pass

    ptf_id = module.params['ptf_id']
    if isinstance(ptf_id, list):
        ptf_id = ptf_id[0]

    directory = module.params['directory']
    if directory[-1] != '/':
        directory += '/'

    if use_repo_db:
        try:
            db_write_preparing(database, ptf_id, directory, efd_txn_id, process_time)
            results['msg'] += " PREPARING record written to repo DB ({}).".format(database)
        except Exception as e:
            results['msg'] += " Warning: could not write PREPARING record to repo DB: {}".format(str(e))

    results['download_list'] = [{
        "ptf_id": ptf_id,
        "file_path": directory,
        "delivery_format": "*IMAGE",
        "download_status": "PREPARING",
        "efd_transaction_id": efd_txn_id,
        "process_time": process_time,
    }]
    results['msg'] += (
        " Async image download initiated (wait=false)."
        " efd_transaction_id={} process_time={}s.".format(efd_txn_id, process_time)
    )


def start_savf_download_async(module, database):
    '''
    Begin an asynchronous *SAVF download (wait=false path).

    Completes the full EFD handshake to obtain download URLs (steps 1-3 of the
    save-file protocol), then immediately launches a background subprocess to
    download the .savf, .xml, and .txt files.  Returns to the caller with
    download_status='DOWNLOADING' without waiting for the transfer to finish.

    The background subprocess uses the same sentinel pattern as the *IMAGE async
    path: a <batch_sentinel>.done file is written on full success and a
    <batch_sentinel>.error file on failure.  ibmi_download_fix_from_cloud_status
    checks these in run_pass_b() to transition the DB record to DOWNLOADED or
    FAILED.

    Checksum verification (SHA hash), symlink creation, and single_ptf_info
    population all happen in ibmi_download_fix_from_cloud_status when it
    detects DOWNLOADED, using file metadata stored in the download_url DB column.

    The repository database is always written by this function (use_repo_db is
    implicitly true for the async *SAVF path).

    arguments:
        module (dict): The Ansible module.
        database (str): Path to the SQLite3 repository database.
    '''
    check_directory(module)

    directory = module.params['directory']
    if directory[-1] != '/':
        directory += '/'
    os.makedirs(directory, exist_ok=True)

    ptf_id = module.params['ptf_id']
    if isinstance(ptf_id, list):
        ptf_id = ptf_id[0]

    # Steps 1-3 of the *SAVF protocol: get download URLs and per-file metadata.
    # confirm_json is sent here to close the EFD transaction; the module returns
    # immediately after launching the background downloader.
    send_downloadpost(module)
    URLs, efd_txn_id = get_URLs(module)
    confirm_json(module)

    # Build the queued file list from results["updates"], which was populated by
    # get_URLs().  Each files[] entry carries the URL, expected size, SHA hash
    # algorithm, and base64-encoded checksum.  These are persisted in the DB so
    # run_pass_b can verify checksums after the transfer completes without
    # re-contacting EFD.
    queued = []
    fields = results.get("updates", [])
    url_index = 0
    for fix_group in fields:
        for f in fix_group.get("files", []):
            # Prefer the url field from the files[] entry; fall back to URLs list.
            url = f.get("url", "")
            if not url and url_index < len(URLs):
                url = URLs[url_index]
            url_index += 1
            filename = url.split('/')[-1] if url else ""
            if not filename:
                continue
            queued.append({
                "url": url,
                "dest": directory + filename,
                "size": int(f.get("size") or 0),
                "hash": f.get("hash", ""),
                "hashAlgorithm": f.get("hashAlgorithm", ""),
            })

    if not queued:
        results['msg'] += " Warning: no files found in EFD response for async *SAVF download."
        results['download_list'] = [{
            "ptf_id": ptf_id,
            "file_path": directory,
            "delivery_format": "*SAVF",
            "download_status": "FAILED",
        }]
        return

    # Launch the background downloader subprocess using the same sentinel-based
    # pattern as the *IMAGE path.  The subprocess downloads each file to a .tmp
    # file, renames on success, and writes <dest>.done per file plus a batch-
    # level <batch_sentinel>.done (or .error) on completion.
    meta_dir = directory + '_meta/'
    os.makedirs(meta_dir, exist_ok=True)
    batch_sentinel_base = meta_dir + 'batch_' + efd_txn_id
    script_lines = [
        'import urllib.request, os, sys, json',
        'files = json.loads(sys.argv[1])',
        'batch_sentinel = sys.argv[2]',
        'for f in files:',
        '    url, dest = f["url"], f["dest"]',
        '    tmp = dest + ".tmp"',
        '    try:',
        '        urllib.request.urlretrieve(url, tmp)',
        '        os.rename(tmp, dest)',
        '        open(dest + ".done", "w").close()',
        '    except Exception as e:',
        '        try: os.remove(tmp)',
        '        except OSError: pass',
        '        open(dest + ".error", "w").write(str(e))',
        '        open(batch_sentinel + ".error", "w").write("Failed on {}: {}".format(dest, str(e)))',
        '        raise SystemExit(1)',
        'open(batch_sentinel + ".done", "w").close()',
    ]
    script_src = '\n'.join(script_lines) + '\n'

    launched = False
    try:
        import subprocess as _sp
        import sys as _sys
        import tempfile as _tmp
        import json as _json
        script_fd, script_path = _tmp.mkstemp(suffix='.py', prefix='savf_dl_')
        with os.fdopen(script_fd, 'w') as fh:
            fh.write(script_src)
        files_arg = _json.dumps([{'url': e['url'], 'dest': e['dest']} for e in queued])
        _sp.Popen(
            [_sys.executable, script_path, files_arg, batch_sentinel_base],
            close_fds=True,
            stdout=_sp.DEVNULL,
            stderr=_sp.DEVNULL,
        )
        launched = True
        results['msg'] += " Background downloader launched for {:d} file(s).".format(len(queued))
    except Exception as e:
        results['msg'] += " Warning: could not launch background downloader: {}".format(str(e))

    # Write DOWNLOADING record to DB.  download_url stores the complete file
    # list (including hashes and expected sizes) plus the batch sentinel path
    # so run_pass_b can verify checksums, create symlinks, and populate
    # single_ptf_info after the transfer completes.
    # description comes from updates[0]["description"] in the EFD response
    # (e.g. "OSP-OTHER WEB ADMIN GUI SECURITY FIXES - 1") and is propagated
    # to single_ptf_info by run_pass_b in ibmi_download_fix_from_cloud_status
    # when the download completes.
    efd_description = fields[0].get('description') if fields else None
    try:
        import json as _json
        download_url_json = _json.dumps({
            "files": queued,
            "batch_sentinel": batch_sentinel_base,
            "delivery_format": "*SAVF",
        })
        conn = open_db(database)
        conn.execute(
            'INSERT OR REPLACE INTO download_status '
            '(order_id, download_status, file_path, ptf_group_number, source, '
            'description, download_url, download_start_time) '
            'VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)',
            (efd_txn_id, 'DOWNLOADING', directory, ptf_id, 'cloud',
             efd_description, download_url_json)
        )
        conn.commit()
        conn.close()
        results['msg'] += " DOWNLOADING record written to repo DB ({}).".format(database)
    except Exception as e:
        results['msg'] += " Warning: could not write DOWNLOADING record to repo DB: {}".format(str(e))

    results['download_list'] = [{
        "ptf_id": ptf_id,
        "file_path": directory,
        "delivery_format": "*SAVF",
        "download_status": "DOWNLOADING" if launched else "FAILED",
        "batch_sentinel": batch_sentinel_base,
        "efd_transaction_id": efd_txn_id,
    }]
    results['msg'] += (
        " Async *SAVF download initiated (wait=false). batch_sentinel={}.".format(
            batch_sentinel_base)
    )
    results['changed'] = True


def send_imagepost(module):
    '''
    Send the step 1 software_update POST for the virtual image protocol (iso_create=true).

    arguments:
        module (dict): The Ansible module.
    '''

    generate_payload(module, "imagepost")

    rc, stdout, stderr = send_curl_logged(module, 'step1/imagepost')

    results['cmd'] = curl_cmd
    results['rc'] = rc
    results['stderr'] = stderr
    results['stdout'] = stdout
    results['msg'] += " [step1 imagepost rc={} response={}]".format(
        rc, stdout[:300] if stdout else ""
    )

    if not check_response(stdout):
        results['msg'] += " POST software_update event for virtual image request unsuccessful."
        module.fail_json(**results)

    results['msg'] += " Virtual image POST request successful."


def get_image_transaction(module):
    '''
    Send last_contact (step 2) to obtain efd_transaction_id and processTime, then send
    confirm_response (step 3).

    Follows the EFD best practice of polling every 20 seconds for up to 2 minutes
    (6 attempts) for the initial transaction acknowledgement response.

    arguments:
        module (dict): The Ansible module.

    returns:
        tuple(str, int): (efd_transaction_id, process_time_seconds)
    '''

    counter = 0
    efd_txn_id = None
    process_time = 120

    while counter <= 5:
        time.sleep(20)
        # Regenerate payload each iteration so each last_contact event carries a
        # fresh event_id and timestamp (same behaviour as the save-file poll loop).
        generate_payload(module, "download")
        rc, stdout, stderr = send_curl_logged(module, 'step2/last_contact iter={:d}'.format(counter))
        results['cmd'] = curl_cmd
        results['rc'] = rc
        results['stderr'] = stderr
        results['stdout'] = stdout

        try:
            res = json.loads(stdout)
            efd_error = get_efd_response_error(res)
            if efd_error:
                results['msg'] += " " + efd_error
                module.fail_json(**results)
            txn = res["response_state"]["transactions"][softwareupdate_event_id]
            obj = txn.get("response_object", {})
            efd_txn_id = obj.get("efd_transaction_id")
            pt_str = obj.get("processTime", "")
            state = obj.get("state", "")
            results['msg'] += (
                " [step2 iter={:d} filter={} efd_txn_id={} state={!r} processTime={}]".format(
                    counter, softwareupdate_event_id, efd_txn_id, state, pt_str
                )
            )
            if efd_txn_id:
                process_time = parse_process_time(pt_str)
                break
        except (KeyError, ValueError) as e:
            results['msg'] += (
                " [step2 iter={:d} parse_error={} response={}]".format(
                    counter, str(e), stdout[:400] if stdout else ""
                )
            )

        counter += 1

    if not efd_txn_id:
        results['msg'] += " Request timed out: could not obtain efd_transaction_id from EFD."
        module.fail_json(**results)

    results['msg'] += " Obtained efd_transaction_id: " + efd_txn_id

    # Step 3 -- confirm_response for step 1
    confirm_json(module)

    return efd_txn_id, process_time


def send_statuspost(module, efd_txn_id):
    '''
    Send the step 4 software_update POST with request_type="status".

    arguments:
        module (dict): The Ansible module.
        efd_txn_id (str): The efd_transaction_id from step 2.
    '''

    generate_payload(module, "statuspost", efd_txn_id=efd_txn_id)

    rc, stdout, stderr = send_curl_logged(module, 'step4/statuspost')

    results['cmd'] = curl_cmd
    results['rc'] = rc
    results['stderr'] = stderr
    results['stdout'] = stdout
    try:
        res = json.loads(stdout)
        # step 4 response is just the POST acknowledgement (rc:200); the ISO
        # status will appear in the step 5 last_contact response.
        results['msg'] += " [step4 statuspost rc={} transaction_rc={}]".format(
            rc, res.get("transaction", {}).get("rc", "?")
        )
    except (KeyError, ValueError):
        results['msg'] += " [step4 statuspost rc={} response={}]".format(
            rc, stdout[:300] if stdout else ""
        )

    if not check_response(stdout):
        results['msg'] += " POST software_update status request unsuccessful."
        module.fail_json(**results)

    results['msg'] += " Virtual image status POST request successful."


def validate_image(module):
    '''
    Validate machine entitlement for a virtual image download without downloading
    the ISO image.  Executes steps 1-3 of the image protocol only:

      Step 1 -- software_update (iso_create=true) to assert entitlement
      Step 2 -- last_contact to confirm EFD accepted the request and
                return efd_transaction_id (entitlement verified at this point)
      Step 3 -- confirm_response to close out the transaction

    No files are downloaded.
    Sets results['entitlement_verified'] = True on success.

    arguments:
        module (dict): The Ansible module.
    '''
    global efd_log_path

    directory = module.params['directory']
    if directory:
        norm_dir = directory.rstrip('/') + '/'
        meta_dir = norm_dir + '_meta/'
        os.makedirs(norm_dir, exist_ok=True)
        os.makedirs(meta_dir, exist_ok=True)
        efd_log_path = meta_dir + 'efd_validate.log'
        write_efd_log('=== validate_image begin: directory={} ===\n'.format(norm_dir))

    # Step 1 -- software_update with iso_create=true
    send_imagepost(module)

    # Steps 2-3 -- last_contact (get efd_transaction_id) + confirm_response
    # get_image_transaction handles the confirm internally; stop here so the
    # ISO build status poll (steps 4-6) is never triggered.
    efd_txn_id, _process_time = get_image_transaction(module)

    if efd_log_path and efd_txn_id:
        new_path = os.path.dirname(efd_log_path) + '/efd_{}.log'.format(efd_txn_id)
        try:
            os.rename(efd_log_path, new_path)
            efd_log_path = new_path
        except OSError:
            pass

    results['entitlement_verified'] = True
    results['msg'] += " Entitlement verified for virtual image download."


def download_image(module, use_repo_db=False, database=None):
    '''
    Execute the full synchronous virtual image protocol (steps 1-6) and populate
    results['download_list'].

    steps 1-6 correspond to the numbered protocol steps in the design document
    (docs/cloud_download_virtual_images_design.html section 4.2).

    All EFD curl requests and responses are logged to
    <directory>/efd_<txn_id>.log for post-mortem debugging.

    arguments:
        module (dict): The Ansible module.
        use_repo_db (bool): When True, write a DOWNLOADED download_status record
            (keyed on the real efd_transaction_id) to the repo DB after the
            download completes.
        database (str|None): Path to the SQLite3 repo database; only used when
            use_repo_db is True.
    '''
    global efd_log_path

    check_directory(module)

    # Open the EFD log in the download directory.  The txn_id is not yet
    # known, so use a placeholder name; it will be renamed once we have it.
    directory = module.params['directory']
    if directory:
        norm_dir = directory.rstrip('/') + '/'
        meta_dir = norm_dir + '_meta/'
        os.makedirs(norm_dir, exist_ok=True)
        os.makedirs(meta_dir, exist_ok=True)
        efd_log_path = meta_dir + 'efd_download.log'
        write_efd_log('=== download_image begin: directory={} ===\n'.format(norm_dir))

    # Step 1 -- software_update with iso_create=true
    send_imagepost(module)

    # Step 2 -- last_contact to get efd_transaction_id and processTime
    # Step 3 -- confirm_response for step 1
    efd_txn_id, process_time = get_image_transaction(module)

    # Rename the log from the placeholder to the final efd_<txn_id>.log now
    # that we have the transaction ID.
    if efd_log_path and efd_txn_id:
        new_path = os.path.dirname(efd_log_path) + '/efd_{}.log'.format(efd_txn_id)
        try:
            os.rename(efd_log_path, new_path)
            efd_log_path = new_path
            write_efd_log('=== efd_transaction_id={} process_time={}s ===\n'.format(
                efd_txn_id, process_time))
        except OSError:
            pass

    # Steps 4-6 (repeated per poll) -- statuspost + last_contact + confirm_response.
    # Each iteration issues a fresh statuspost to force EFD to re-query the backend,
    # paired with a last_contact to read the state, then a confirm_response to free
    # the EFD resource.  See get_image_files() for the polling logic.
    files = get_image_files(module, process_time, efd_txn_id)

    directory = module.params['directory']
    download_list, ptf_info_list = download_image_files(module, files, directory)

    results['download_list'] = download_list
    results['changed'] = True
    results['msg'] += " Virtual image metadata collected ({:d} volume(s)).".format(len(download_list))

    if use_repo_db and database and download_list:
        try:
            ptf_id = module.params['ptf_id']
            if isinstance(ptf_id, list):
                ptf_id = ptf_id[0]
            # Use the real EFD transaction ID as order_id, consistent with the async path.
            db_write_downloaded(database, ptf_id, directory, efd_txn_id=efd_txn_id)
            results['msg'] += " DOWNLOADED record written to repo DB ({}).".format(database)
            # For individual PTF downloads, write one single_ptf_info record per PTF
            # (primary + requisites) parsed from the readme "<<< Shipped >>>" lines.
            if ptf_info_list:
                db_write_single_ptf_info(database, ptf_info_list)
                results['msg'] += " {:d} single_ptf_info record(s) written to repo DB.".format(len(ptf_info_list))
            # For PTF group downloads (readme has a group level), write the
            # ptf_group_image_info record (level, PTF list, file names, checksums).
            group_level = download_list[0].get('group_level')
            if group_level is not None:
                db_write_ptf_group_info(database, ptf_id, directory, efd_txn_id, group_level)
                results['msg'] += " ptf_group_image_info record written to repo DB (level {}).".format(group_level)
        except Exception as e:
            results['msg'] += " Warning: could not write to repo DB: {}".format(str(e))


####################################################################################
# Action Handler Functions
####################################################################################


def send_post(module):
    '''
    To send the POST software update event request to EFD portal including all the necessary information for previewing a fix.

    arguments:
        module (dict): The Ansible module.

    returns:
        Nothing
    '''

    generate_payload(module, "post")

    rc, stdout, stderr = module.run_command(curl_cmd)

    results['cmd'] = curl_cmd
    results['rc'] = rc
    results['stderr'] = stderr
    results['stdout'] = stdout
    results['msg'] += " [post rc={} response={}]".format(
        rc, stdout[:300] if stdout else ""
    )

    if not check_response(stdout):
        results['msg'] += " POST software update event request unsuccessful."
        module.fail_json(**results)
    results['msg'] += " POST request successful."


def send_downloadpost(module):
    '''
    To send the POST request to EFD portal including all the necessary information required for getting the URLs and further downloading the fixes.
    Sends post for software update event to request specified fix to download with the cloud API.

    arguments:
        module (dict) : The Ansible module.

    returns:
        Nothing
    '''

    generate_payload(module, "downloadpost")

    rc, stdout, stderr = module.run_command(curl_cmd)

    results['cmd'] = curl_cmd
    results['rc'] = rc
    results['stderr'] = stderr
    results['stdout'] = stdout
    results['msg'] += " [downloadpost rc={} response={}]".format(
        rc, stdout[:300] if stdout else ""
    )

    if not check_response(stdout):
        results['msg'] += " POST request for software update event is unsuccessful."
        module.fail_json(**results)

    results['msg'] += " POST request for software update event successful."


def get_fixes(module):
    '''
    To send the POST last contact event request(s) to EFD portal including all the necessary information (preview fix request)
    until response with fix URLs provided.

    arguments:
        module (dict): The Ansible module.

    returns:
        Nothing
    '''

    generate_payload(module, "geturl")

    wait_for_response(module)

    res = json.loads(results['stdout'])

    results["updates"] = res["response_state"]["transactions"][str(softwareupdate_event_id)]["response_object"]["updates"]
    results['msg'] += " Successfully retrieved information about fixes."


def confirm_json(module):
    '''
    To send the POST request to EFD portal including all the necessary information (post confirm response event
    to close out transaction initiated by software update event).

    arguments:
        module (dict): The Ansible module.

    returns:
        Nothing
    '''

    generate_payload(module, "confirm")

    rc, stdout, stderr = module.run_command(curl_cmd)

    results['cmd'] = curl_cmd
    results['rc'] = rc
    results['stderr'] = stderr
    results['stdout'] = stdout
    results['msg'] += " [confirm rc={} response={}]".format(
        rc, stdout[:300] if stdout else ""
    )

    if not check_response(stdout):
        results['msg'] += " Could not send confirm response request."
        module.fail_json(**results)

    results['msg'] += " Response confirmed."


def main():
    module = AnsibleModule(
        argument_spec=dict(
            ptf_id=dict(type='str', required=True),
            credentials=dict(type='dict', required=True),
            operation=dict(type='str', default='download', choices=['download', 'validate', 'preview']),
            directory=dict(type='str', required=True),
            clean_directory=dict(type='bool', default=False),
            include_requisites=dict(type='bool', default=False),
            time_out=dict(type='str', default='15m'),
            delivery_format=dict(type='str', default='*SAVF', choices=['*SAVF', '*IMAGE']),
            wait=dict(type='bool', required=False),
            use_repo_db=dict(type='bool', required=False),
            database=dict(type='path', default=DEFAULT_DB),
        ),
        supports_check_mode=True,
    )
    ibmi_util.log_info("version: " + __ibmi_module_version__, module._name)

    global curl_cmd
    global target_space
    global payload_files
    global payload_seq
    global payload_pid
    global curl_cmd_base
    global efd_log_path

    # Validate parameters
    if not module.params['ptf_id']:
        results['msg'] = "PTF id was not provided."
        module.fail_json(**results)
    if not module.params['credentials']:
        results['msg'] = "Credentials were not provided."
    credentials = module.params['credentials']
    required_credential_keys = ["machine_model", "machine_type", "serial_number", "country"]
    all_credential_keys = all(key in credentials for key in required_credential_keys)
    if not all_credential_keys:
        results['msg'] = "Credentials missing some required fields from machine_model, machine_type, serial_number, and country."
        module.fail_json(**results)
    operation = module.params['operation']
    if operation == 'download' and not module.params['directory']:
        results['msg'] = "Download directory was not specified."
        module.fail_json(**results)

    check_requirements(module)
    filter_credentials(credentials)

    # Build curl command and select EFD endpoint / target_space.
    # Currently include PID in payload file name to allow concurrent download operations.
    # Format: payloadfile_<pid>.json
    payload_pid = str(os.getpid())
    payload_files = []
    payload_seq = 0
    efd_log_path = ''

    # curl_cmd_base holds everything except "-d @<file>"; dictionary_to_json
    # appends the current payload filename each time it writes a new file.
    delivery_format = module.params['delivery_format']

    # Both *SAVF and *IMAGE use the production EFD endpoint and target_space="prod".
    # (*IMAGE previously used esupport-stage and "test"; see design doc section 4.5.)
    curl_cmd_base = (
        "/usr/bin/curl --request POST"
        " --header 'accept: application/json'"
        " --header 'content-type: application/json'"
        " --url 'https://esupport.ibm.com/connect/api/v1' -S"
    )
    target_space = "prod"

    # curl_cmd will be set to its first real value by the first generate_payload call.
    curl_cmd = curl_cmd_base

    # Resolve the effective value of 'wait' now that delivery_format is known.
    # For *SAVF: default True (synchronous); False enables the async path.
    # For *IMAGE: default is False (async); caller may set True for synchronous.
    wait_param = module.params['wait']
    if delivery_format == '*SAVF':
        wait = wait_param if wait_param is not None else True
    else:
        # *IMAGE: default to False (async) if not specified
        wait = wait_param if wait_param is not None else False

    # Resolve use_repo_db.
    # All async paths require the DB; default True when wait=False.
    # Synchronous paths default False but honour an explicit True.
    # Enforce use_repo_db=True for async paths even if caller set it False.
    use_repo_db_param = module.params['use_repo_db']
    if use_repo_db_param is None:
        use_repo_db = not wait   # True for any async path, False for sync
    else:
        use_repo_db = use_repo_db_param
    if not wait and not use_repo_db:
        results['msg'] = (
            "use_repo_db=false is not supported for async downloads (wait=false). "
            "The database is required to track download progress."
        )
        module.fail_json(**results)
    database = module.params['database']

    startd = datetime.datetime.now()

    if delivery_format == '*IMAGE':
        if operation == "preview":
            # No EFD preview request type is defined for the virtual image protocol.
            results['msg'] = (
                "operation='preview' is not supported for delivery_format='*IMAGE'. "
                "Use operation='download' or operation='validate'."
            )
            module.fail_json(**results)
        elif operation == "validate":
            validate_image(module)
        else:
            # operation == "download"
            if wait:
                download_image(module, use_repo_db, database)
            else:
                start_image_download_async(module, use_repo_db, database)
    else:
        # *SAVF path — supports all three operations
        if operation == "preview":
            send_post(module)
            get_fixes(module)
            confirm_json(module)
        elif operation == "validate":
            send_downloadpost(module)
            get_URLs(module)
            confirm_json(module)
        else:
            # operation == "download"
            if not wait:
                start_savf_download_async(module, database)
            else:
                check_directory(module)
                send_downloadpost(module)
                URLs, efd_txn_id = get_URLs(module)
                download_fix(module, URLs, use_repo_db, database, efd_txn_id=efd_txn_id)
                confirm_json(module)

    # Clean up payload file
    remove_json_file(module)

    endd = datetime.datetime.now()
    delta = endd - startd

    results.update({'delta': str(delta)})
    results.update({'start': str(startd)})
    results.update({'end': str(endd)})

    module.exit_json(**results)


if __name__ == '__main__':
    main()
