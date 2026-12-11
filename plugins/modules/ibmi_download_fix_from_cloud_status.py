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
module: ibmi_download_fix_from_cloud_status
short_description: Check or advance the status of an asynchronous EFD cloud download.
version_added: '3.6.0'
description:
    - The C(ibmi_download_fix_from_cloud_status) module checks and advances the status
      of one or more downloads that were started asynchronously by
      C(ibmi_download_fix_from_cloud) with C(wait=false). It handles both delivery formats,
      C(*SAVF) save files and C(*IMAGE) virtual image volumes, for individual PTFs and
      for PTF groups.
    - The module operates in up to two passes per transaction. Both passes run in a single
      module invocation, so the caller does not need to distinguish between them.
    - B(Pass A - PREPARING to DOWNLOADING.) Applies to C(*IMAGE) records only. Queries EFD
      for ISO readiness (steps 4-6 of the virtual image protocol). When the state is
      C(complete.available) the module launches a background file-transfer subprocess and
      updates the database record to C(DOWNLOADING).
    - B(Pass B - DOWNLOADING to DOWNLOADED or FAILED.) Applies to both formats. Checks the
      sentinel written by the background download subprocess. When the download has completed
      the module updates the database record to C(DOWNLOADED). If the subprocess reported an
      error the record is updated to C(FAILED).
    - For C(*SAVF) records, C(*SAVF) downloads start directly in C(DOWNLOADING) (there is no
      Pass A). When Pass B finds the download complete the module also verifies the SHA
      checksums, creates the C(Q*.FILE) and C(Q*.MBR) symlinks in the download directory, and
      writes the C(single_ptf_info) records to the repository database.
options:
  transaction_list:
    description:
      - List of transaction IDs to process. These are the C(efd_transaction_id)
        values from the C(download_list) returned by C(ibmi_download_fix_from_cloud)
        with C(wait=false) (for both C(*IMAGE) and C(*SAVF) formats).
      - If not specified, all C(PREPARING) and C(DOWNLOADING) records with
        C(source='cloud') are read from the repository database.
    type: list
    elements: str
    required: False
  directory:
    description:
      - Destination directory for the downloaded files, on the host where the module runs.
      - Required when C(transaction_list) is specified and no database record exists yet
        (rare, recovery scenario).  Otherwise the directory is read from the database.
    type: str
    required: False
  credentials:
    description:
      - Machine credentials used to validate entitlement, same format as
        C(ibmi_download_fix_from_cloud).
      - Used by Pass A (PREPARING to DOWNLOADING) so EFD can confirm entitlement. Pass A
        applies to C(*IMAGE) records only.
    type: dict
    required: True
  database:
    description:
      - Path to the SQLite3 repository database file used to track async downloads.
      - Defaults to C(~/ibmi_ansible/fix_management/repo.sqlite3), which is always
        writable by the user running the module without elevated permissions.
    type: path
    default: '~/ibmi_ansible/fix_management/repo.sqlite3'
    required: False
  strict_size:
    description:
      - Controls how a downloaded file whose size differs from the size reported by EFD
        is treated.
      - When C(true) a size mismatch on a C(.BIN) image volume is a fatal error.
      - When C(false) a size mismatch is logged as a warning only.
      - Files other than C(.BIN), for example the C(.TXT) readme, are always warn-only because
        the sizes reported by EFD for those files are known to differ from the actual sizes.
      - Applies to C(*IMAGE) downloads.
    type: bool
    default: False
    required: False
author:
    - Rob Gjertsen (@robgjertsen1)
'''

EXAMPLES = r'''
- name: Check status of all pending cloud downloads
  ibm.power_ibmi.ibmi_download_fix_from_cloud_status:
    credentials:
      machine_model: 'HEX'
      machine_type: '9080'
      serial_number: 'XXXXXXX'
      country: 'US'
  register: status_result

- name: Check status of a specific transaction
  ibm.power_ibmi.ibmi_download_fix_from_cloud_status:
    transaction_list:
      - 'H55664587'
    credentials:
      machine_model: 'HEX'
      machine_type: '9080'
      serial_number: 'XXXXXXX'
      country: 'US'
  register: status_result
'''

RETURN = r'''
status_list:
    description:
      - Status of each transaction processed by the module.
    returned: always
    type: list
    sample: [
      {
        "efd_transaction_id": "H55664587",
        "download_status": "DOWNLOADED",
        "ptf_id": "SF99740",
        "file_path": "/home/ansible/ptf_repo/SF99740/",
        "complete_time": "2025-06-01 14:32:00"
      },
      {
        "efd_transaction_id": "SI12345",
        "download_status": "DOWNLOADING",
        "ptf_id": "SI12345",
        "file_path": "/home/ansible/ptf_repo/",
        "complete_time": ""
      }
    ]
msg:
    description: Execution message.
    returned: always
    type: str
    sample: ''
changed:
    description: Whether any database records were updated.
    returned: always
    type: bool
    sample: false
'''

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.ibm.power_ibmi.plugins.module_utils.ibmi import ibmi_util
import os
import json
import time
import datetime
import sqlite3
from typing import Any, Dict

__ibmi_module_version__ = "3.6.0"

# -------------------------------------------------------------------------
# EFD API helpers (subset mirroring ibmi_download_fix_from_cloud.py)
# -------------------------------------------------------------------------

# Module-level globals used by the EFD payload builders
event_id = ""
event_time = 0
event_time_ms = 0
softwareupdate_event_id = ""
target_space = "prod"
server_credentials = {}

curl_cmd_base = (
    "/usr/bin/curl --request POST"
    " --header 'accept: application/json'"
    " --header 'content-type: application/json'"
    " --url 'https://esupport.ibm.com/connect/api/v1' -S"
)

payload_pid = ""
payload_seq = 0
payload_files = []
payload_file = ""
curl_cmd = ""
efd_log_path = ""   # set to <file_path>/efd_<txn_id>.log by run_pass_a()

results: Dict[str, Any] = dict(
    changed=False,
    msg='',
    status_list=[],
)


def generate_event_details():
    global event_time, event_time_ms
    event_time_ms = round(time.time() * 1000)
    event_time = str(datetime.datetime.now()).split('.', maxsplit=1)[0]


def generate_event_id():
    global event_id
    asset = server_credentials.get('machine_type', 'UNKNOWN')
    asset_id = server_credentials.get('serial_number', 'UNKNOWN')
    event_id = "IBM_IBMi_Ansible_{}_{}_{}".format(asset, asset_id, event_time_ms)
    return event_id


def generate_header(payload_type):
    global softwareupdate_event_id
    generate_event_details()
    generate_event_id()

    if payload_type == 'statuspost':
        event_type = 'software_update'
    elif payload_type == 'download':
        event_type = 'last_contact'
    else:
        event_type = 'confirm_response'

    hdr = {
        'event_type': event_type,
        'event_id': event_type + '_' + event_id,
        'event_time': event_time,
        'event_time_ms': event_time_ms,
    }

    if payload_type == 'statuspost':
        softwareupdate_event_id = hdr['event_id']

    return hdr


def generate_statuspost_body(efd_txn_id, ptf_id):
    cred = {
        'mtsn': [{
            'machine_type': server_credentials.get('machine_type', ''),
            'serial_number': server_credentials.get('serial_number', ''),
            'country': server_credentials.get('country', ''),
        }]
    }
    body = {
        'action': 'IBM i fix entitled by MTSN',
        'operation': 'order_software',
        'request_type': 'status',
        'description': 'Single fix entitled by MTSN',
        'component': 'system',
        'efd_product': 'ibm/IBM i',
        'efd_transaction_id': efd_txn_id,
        'url_list': True,
        'update_ids': [ptf_id] if ptf_id else [],
        'credentials': cred,
    }
    return body


def generate_download_body():
    body = {
        'description': 'Check on progress of software update with last contact event',
        'enable_response_detail': True,
        'enable_response_detail_filter': [softwareupdate_event_id],
        'component': 'system',
    }
    return body


def generate_confirm_body():
    body = {
        'description': 'Confirm response from earlier software update',
        'event_transaction_id': softwareupdate_event_id,
        'event_type': 'software_update',
        'component': 'system',
    }
    return body


def write_payload(module, payload_type, extra=None):
    '''Write a payload JSON file and update the global curl command.

    Builds the same full outer envelope that ibmi_download_fix_from_cloud.py
    sends via generate_payload() / dictionary_to_json().  The envelope fields
    (agent, api_key, private_key, asset, asset_id, ...) are required by EFD's
    server.js; omitting them causes a 532 "res.join is not a function" crash.

    When efd_log_path is set the payload JSON is also appended to the log file
    so the full request body is preserved for post-mortem debugging.
    '''
    global payload_seq, payload_file, curl_cmd

    payload_seq += 1
    # Write payload files into the download directory when available so they
    # are co-located with the log and the downloaded images.
    dir_prefix = os.path.dirname(efd_log_path) + '/' if efd_log_path else ''
    fname = '{prefix}payloadfile_status_{pid}_{seq:03d}_{ptype}.json'.format(
        prefix=dir_prefix, pid=payload_pid, seq=payload_seq, ptype=payload_type
    )
    payload_files.append(fname)

    header = generate_header(payload_type)
    if payload_type == 'statuspost':
        body = generate_statuspost_body(extra['efd_txn_id'], extra.get('ptf_id', ''))
    elif payload_type == 'download':
        body = generate_download_body()
    else:
        body = generate_confirm_body()

    cred = server_credentials
    machine_type = cred.get('machine_type', '')
    machine_model = cred.get('machine_model', '')
    serial_number = cred.get('serial_number', '')
    country = cred.get('country', '')

    asset = '{}-{}'.format(machine_type, machine_model)
    asset_id = '{}-{}'.format(serial_number[:2], serial_number[2:]) if len(serial_number) > 2 else serial_number

    payload = {
        'agent': 'IBMi_Ansible',
        'api_key': 'IBM_IBMi_Ansible_call_home_connect_28aG*712b_kba9wIUks*_9Jlsio#142',
        'private_key': 'IBM_IBMi_Ansible_J8*1@#_kIj&^Hyh@1',
        'target_space': target_space,
        'asset': asset,
        'asset_id': asset_id,
        'asset_virtual_id': '0000000000000000',
        'asset_type': 'Power',
        'asset_vendor': 'IBM',
        'country_code': country,
        'type': 'eccnext_apisv1s',
        'version': '1.0.0.1',
        'analytics_event_source_type': 'asset_event',
        'analytics_type': asset,
        'analytics_instance': asset_id,
        'analytics_virtual_id': '0000000000000000',
        'analytics_group': 'IBM',
        'analytics_category': 'Power',
        'event_id': 'IBM_IBMi_Ansible_{}_{}_{}'.format(asset, asset_id, event_time_ms),
        'event_time': event_time,
        'event_time_ms': event_time_ms,
        'software_level': {'name': 'IBM_IBMi_Version', 'vrmf': '7.6'},
        'events': [{'header': header, 'body': body}],
    }

    with open(fname, 'w', encoding='utf-8') as fh:
        json.dump(payload, fh, indent=4)

    payload_file = fname
    curl_cmd = curl_cmd_base + ' -d @' + fname

    if efd_log_path:
        write_efd_log(
            '--- REQUEST payload_type={} seq={:03d} ---\n{}\n'.format(
                payload_type, payload_seq, json.dumps(payload, indent=2)
            )
        )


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


def send_curl(module):
    '''Execute the current curl command and return (rc, stdout, stderr).'''
    if efd_log_path:
        write_efd_log('CMD: {}\n'.format(curl_cmd))
    rc, stdout, stderr = module.run_command(curl_cmd)
    results['msg'] += ' [curl rc={}]'.format(rc)
    if efd_log_path:
        try:
            pretty = json.dumps(json.loads(stdout), indent=2)
        except (ValueError, TypeError):
            pretty = stdout or ''
        write_efd_log('--- RESPONSE rc={} ---\n{}\n'.format(rc, pretty))
        if stderr:
            write_efd_log('--- STDERR ---\n{}\n'.format(stderr))
    return rc, stdout, stderr


def get_efd_response_error(res):
    '''
    Return a description of an error reported by EFD for our transaction in the
    last contact response (e.g. response_code 401 Client.Authentication.NotRecognized),
    or None.  EFD never provides "updates" in this case, so polling can stop at once.
    '''
    try:
        obj = res['response_state']['transactions'][softwareupdate_event_id]['response_object']
        code = obj.get('response_code')
        error = obj.get('error')
        if error or (isinstance(code, int) and code >= 400):
            return 'EFD rejected the request: response_code={} error={} description={!r} efd_transaction_id={}'.format(
                code, error, obj.get('error_description', ''), obj.get('efd_transaction_id', ''))
    except (KeyError, TypeError, AttributeError):
        pass
    return None


def check_response(stdout):
    try:
        return json.loads(stdout).get('transaction', {}).get('rc') == 200
    except (ValueError, AttributeError):
        return False


def confirm_json(module):
    write_payload(module, 'confirm')
    send_curl(module)


def cleanup_payload_files(module):
    for f in payload_files:
        module.run_command('rm -f ' + f)


# -------------------------------------------------------------------------
# DB helpers
# -------------------------------------------------------------------------

DOWNLOAD_STATUS_COLS = {
    'id': 'INTEGER PRIMARY KEY AUTOINCREMENT',
    'download_status': 'CHAR(20)',
    'order_id': 'VARCHAR(100)',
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
    '''Open DB, ensure table exists with required columns.'''
    os.makedirs(os.path.dirname(database) if os.path.dirname(database) else '.', exist_ok=True)
    conn = sqlite3.connect(database)
    conn.row_factory = sqlite3.Row

    cols_ddl = ', '.join('{} {}'.format(k, v) for k, v in DOWNLOAD_STATUS_COLS.items())
    conn.execute(
        'CREATE TABLE IF NOT EXISTS download_status ({}, '
        'CONSTRAINT download_status_idx UNIQUE (order_id))'.format(cols_ddl)
    )
    for col, typedef in {
        'source': 'CHAR(20) DEFAULT "fix_management"',
        'download_url': 'TEXT',
        'process_time': 'INTEGER DEFAULT 0',
    }.items():
        try:
            conn.execute('ALTER TABLE download_status ADD COLUMN {} {}'.format(col, typedef))
        except sqlite3.OperationalError:
            pass
    conn.commit()
    return conn


def db_get_pending(database):
    '''Return all PREPARING and DOWNLOADING rows with source=cloud.'''
    conn = open_db(database)
    cur = conn.execute(
        "SELECT * FROM download_status WHERE source='cloud' "
        "AND download_status IN ('PREPARING', 'DOWNLOADING')"
    )
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def db_get_row(database, efd_txn_id):
    '''Return the DB row for a specific EFD transaction ID, or None.'''
    conn = open_db(database)
    cur = conn.execute(
        "SELECT * FROM download_status WHERE order_id=?", (efd_txn_id,)
    )
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def db_update(database, efd_txn_id, updates):
    '''Apply a dict of column→value updates for the given transaction ID.'''
    if not updates:
        return
    set_clause = ', '.join('{}=?'.format(k) for k in updates)
    vals = list(updates.values()) + [efd_txn_id]
    conn = open_db(database)
    conn.execute(
        'UPDATE download_status SET {} WHERE order_id=?'.format(set_clause), vals
    )
    conn.commit()
    conn.close()


# -------------------------------------------------------------------------
# Async download subprocess
# -------------------------------------------------------------------------

# Batch downloader script template.
# argv[1]: JSON-encoded list of {"url": ..., "dest": ..., "size": ...} dicts.
# argv[2]: batch_sentinel path prefix.
# argv[3]: strict_size flag — "1" treats a size mismatch as a fatal error for
#          .BIN image volumes; "0" (default) logs the mismatch as a warning and
#          proceeds.  Size mismatches for non-.BIN files (e.g. .TXT readme) are
#          always treated as warnings regardless of this flag, since EFD-reported
#          sizes for those files are known to differ from actual download sizes.
#
# Downloads each file sequentially to dest+'.tmp', verifies the downloaded
# size matches the expected size from the EFD files[] array (when size > 0),
# renames on success, and writes dest+'.done'.
# On any failure writes dest+'.error' and a shared batch-level
# <batch_sentinel>.error, then exits non-zero.
# On full success writes the batch-level <batch_sentinel>.done.
BATCH_DOWNLOADER_TEMPLATE = '''\
import urllib.request, os, sys, json
files = json.loads(sys.argv[1])
batch_sentinel = sys.argv[2]
strict_size    = (sys.argv[3] if len(sys.argv) > 3 else '0') == '1'
for f in files:
    url           = f['url']
    dest          = f['dest']
    expected_size = int(f.get('size') or 0)
    tmp           = dest + '.tmp'
    try:
        urllib.request.urlretrieve(url, tmp)
        actual_size = os.path.getsize(tmp)
        if expected_size > 0 and actual_size != expected_size:
            msg = 'Size mismatch for {}: expected {:d} bytes, got {:d} bytes'.format(
                dest, expected_size, actual_size)
            if strict_size and dest.upper().endswith('.BIN'):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                with open(dest + '.error', 'w') as fh:
                    fh.write(msg)
                with open(batch_sentinel + '.error', 'w') as fh:
                    fh.write('Failed on {}: {}'.format(dest, msg))
                raise SystemExit(1)
            else:
                with open(dest + '.warn', 'w') as fh:
                    fh.write(msg)
        os.rename(tmp, dest)
        open(dest + '.done', 'w').close()
    except SystemExit:
        raise
    except Exception as e:
        try:
            os.remove(tmp)
        except OSError:
            pass
        with open(dest + '.error', 'w') as fh:
            fh.write(str(e))
        with open(batch_sentinel + '.error', 'w') as fh:
            fh.write('Failed on {}: {}'.format(dest, str(e)))
        raise SystemExit(1)
open(batch_sentinel + '.done', 'w').close()
'''


def start_batch_background_download(queued, batch_sentinel_base, strict_size=False):
    '''
    Launch a single detached Python subprocess to download all files in queued
    sequentially.

    queued is a list of {"url": ..., "dest": ..., "descriptor": ..., "size": ...} dicts.
    batch_sentinel_base is the path prefix for the batch-level sentinel files:
      <batch_sentinel_base>.done  — written on full success
      <batch_sentinel_base>.error — written on first failure (contains error message)

    Each individual file also gets a per-file <dest>.done sentinel so progress
    can be observed mid-batch.  When strict_size=False a size mismatch writes
    a <dest>.warn file instead of failing.

    The subprocess survives module process exit.

    returns:
        True if the subprocess was launched successfully; False otherwise.
    '''
    script_path = batch_sentinel_base + '.downloader.py'
    # Pass url, dest, and size — descriptor is stripped (not needed by subprocess).
    files_arg = json.dumps([{'url': e['url'], 'dest': e['dest'], 'size': e.get('size', 0)} for e in queued])
    strict_arg = '1' if strict_size else '0'
    try:
        with open(script_path, 'w', encoding='utf-8') as fh:
            fh.write(BATCH_DOWNLOADER_TEMPLATE)
        sp = __import__('subprocess')
        sy = __import__('sys')
        sp.Popen(
            [sy.executable, script_path, files_arg, batch_sentinel_base, strict_arg],
            close_fds=True,
            stdout=sp.DEVNULL,
            stderr=sp.DEVNULL,
        )
        return True
    except Exception:
        return False


# -------------------------------------------------------------------------
# Protocol helpers: Pass A (PREPARING → DOWNLOADING)
# -------------------------------------------------------------------------

def derive_filename(f):
    '''
    Derive the filename for an EFD image file entry.

    Uses the last path segment of files[].url (or the first URL in files[].urls).
    Falls back to the last segment of files[].dataURI (a relative path whose final
    segment matches url) if url is absent or blank.
    '''
    url = f.get('url', '')
    # Fall back to urls array if top-level url is blank
    if not url and f.get('urls'):
        first_url = f['urls'][0]
        url = first_url.get('url', '') if isinstance(first_url, dict) else str(first_url)
    filename = url.split('/')[-1] if url else ''
    if not filename:
        data_uri = f.get('dataURI', '')
        filename = data_uri.split('/')[-1] if data_uri else ''
    return filename


def run_pass_a(module, database, efd_txn_id, ptf_id, file_path, strict_size=False):
    '''
    Steps 4-6: send statuspost, poll last_contact for complete.available,
    send confirm_response.  When ISO is ready, launch background downloads
    for each .BIN volume and update the DB record to DOWNLOADING.

    Mirrors the outer/inner loop structure of get_image_files() in
    ibmi_download_fix_from_cloud.py:
      - Outer loop: up to max_sp_polls fresh statuspost attempts.
      - Inner loop: up to max_lc_polls last_contact polls (30s each) per statuspost.
      - confirm_response sent after each statuspost's inner loop to free EFD resources.

    All curl requests and responses are appended to efd_<txn_id>.log in the
    download directory for post-mortem debugging.

    arguments:
        module (dict): The Ansible module.
        database (str): Path to the SQLite3 repo database.
        efd_txn_id (str): EFD transaction ID.
        ptf_id (str): PTF or group identifier.
        file_path (str): Local destination directory.
        strict_size (bool): When False, a downloaded file size mismatch is logged
            to a .warn sentinel and the batch proceeds rather than failing.
            Default True.  Set False temporarily while investigating EFD
            reported-vs-actual size discrepancies.

    returns:
        tuple(bool, str): (advanced, msg)
        advanced=True means the ISO was ready and background transfer(s) started.
    '''
    global efd_log_path

    msg = ''

    # Set up the per-transaction log file in the _meta/ subdirectory.
    if file_path:
        norm_path = file_path.rstrip('/') + '/'
        meta_path = norm_path + '_meta/'
        os.makedirs(norm_path, exist_ok=True)
        os.makedirs(meta_path, exist_ok=True)
        efd_log_path = meta_path + 'efd_{}.log'.format(efd_txn_id)
        write_efd_log('=== Pass A begin: txn={} ptf={} ===\n'.format(efd_txn_id, ptf_id))
    else:
        efd_log_path = ''

    max_sp_polls = 6    # outer statuspost iterations
    max_lc_polls = 4    # inner last_contact polls per statuspost (4 x 30s = 2 min)

    files = None
    state = ''
    efd_error = None

    for sp in range(max_sp_polls):
        # Step 4 (repeated): fresh statuspost forces EFD to re-query the backend.
        write_payload(module, 'statuspost', {'efd_txn_id': efd_txn_id, 'ptf_id': ptf_id})
        rc, stdout, stderr = send_curl(module)
        if not check_response(stdout):
            msg += ' Step4 statuspost failed for txn={} (sp={}, response={}).'.format(
                efd_txn_id, sp, (stdout or '')[:300])
            # Step 6: confirm_response to free any EFD resource before retrying
            confirm_json(module)
            continue
        msg += ' [sp={} Step4 statuspost OK]'.format(sp)

        # Step 5: poll last_contact every 30s for up to 2 minutes.
        for lc in range(max_lc_polls):
            time.sleep(30)
            write_payload(module, 'download')
            rc, stdout, stderr = send_curl(module)
            try:
                res = json.loads(stdout)
                efd_error = get_efd_response_error(res)
                if efd_error:
                    msg += ' [sp={} lc={}] {}'.format(sp, lc, efd_error)
                    break
                txn = res['response_state']['transactions'][softwareupdate_event_id]
                obj = txn['response_object']
                state = obj.get('state', '')
                msg += ' [sp={} lc={} state={!r}]'.format(sp, lc, state)
                if state == 'complete.available':
                    # Aggregate files across all updates entries (e.g. cumulative/multi-package orders)
                    files = []
                    for update in obj.get('updates', []):
                        files.extend(update.get('files', []))
                    break
            except (KeyError, IndexError, ValueError) as e:
                msg += ' [sp={} lc={} parse_error={}]'.format(sp, lc, str(e))

            if files:
                break

        # Step 6: confirm_response to free this statuspost's EFD resource.
        confirm_json(module)

        if files or efd_error:
            break

    if state != 'complete.available' or not files:
        msg += ' ISO not yet ready for txn={} (state={!r}).'.format(efd_txn_id, state)
        return False, msg

    # Build the download list and launch a single background subprocess that
    # downloads all files sequentially.  One subprocess per transaction avoids
    # a process storm when many files are present (e.g. SAVF with requisites).
    if file_path and file_path[-1] != '/':
        file_path += '/'

    msg += ' EFD files[]: {}'.format(
        [(f.get('descriptor', ''), derive_filename(f), f.get('size', '?')) for f in files])

    queued = []
    primary_count = 0
    for f in files:
        descriptor = f.get('descriptor', '')
        filename = derive_filename(f)
        if not filename:
            msg += ' Warning: could not derive filename for entry descriptor={!r}.'.format(descriptor)
            continue
        # Fall back to urls array if top-level url field is empty
        url = f.get('url', '')
        if not url and f.get('urls'):
            first_url = f['urls'][0]
            url = first_url.get('url', '') if isinstance(first_url, dict) else str(first_url)
        queued.append({'url': url, 'dest': file_path + filename,
                       'descriptor': descriptor, 'size': int(f.get('size') or 0)})
        msg += ' Will download: {} ({} bytes, descriptor={!r}).'.format(
            filename, f.get('size', '?'), descriptor)
        # Recognize fix/image volumes by EFD descriptor or file extension (.bin/.iso/.savf)
        if (
            descriptor in ('data/installable-unit.fix', 'data/installable-unit.image')
            or descriptor.startswith('data/installable-unit')
            or filename.lower().endswith(('.bin', '.iso', '.savf'))
        ):
            primary_count += 1

    if primary_count == 0:
        msg += ' No primary (installable-unit) files found for txn={}.'.format(efd_txn_id)
        return False, msg

    # Batch sentinel base path goes in _meta/ to keep the image directory clean.
    meta_path = file_path.rstrip('/') + '/_meta/'
    os.makedirs(meta_path, exist_ok=True)
    batch_sentinel_base = meta_path + 'batch_' + efd_txn_id
    ok = start_batch_background_download(queued, batch_sentinel_base, strict_size=strict_size)
    if not ok:
        msg += ' Could not launch batch downloader subprocess for txn={}.'.format(efd_txn_id)
        return False, msg

    db_update(database, efd_txn_id, {
        'download_status': 'DOWNLOADING',
        'download_url': json.dumps({'files': queued, 'batch_sentinel': batch_sentinel_base}),
        'download_start_time': str(datetime.datetime.now()),
    })
    msg += ' Batch downloader launched for {:d} file(s) ({:d} primary, {:d} supplementary); DB updated to DOWNLOADING.'.format(
        len(queued), primary_count, len(queued) - primary_count)
    return True, msg


# -------------------------------------------------------------------------
# Protocol helpers: Pass B (DOWNLOADING → DOWNLOADED)
# -------------------------------------------------------------------------

def verify_savf_checksums(queued):
    '''
    Verify SHA checksums for all downloaded *SAVF files against the expected
    values stored in the queued list (written to download_url by
    start_savf_download_async in ibmi_download_fix_from_cloud.py).

    Each queued entry may contain:
      "hash"          -- base64-encoded expected checksum
      "hashAlgorithm" -- e.g. "SHA-256"
      "dest"          -- local file path

    arguments:
        queued (list): file list from the download_url DB column.

    returns:
        list: error strings; empty list means all checksums passed.
    '''
    import base64
    import hashlib

    errors = []
    for entry in queued:
        dest = entry.get('dest', '')
        hash_b64 = entry.get('hash', '')
        hash_alg = entry.get('hashAlgorithm', '')
        if not hash_b64 or not hash_alg or not dest:
            continue
        if not hash_alg.upper().startswith('SHA-'):
            errors.append('{}: unexpected hash algorithm {!r}'.format(dest, hash_alg))
            continue
        sha_num = hash_alg.split('-', 1)[1]    # e.g. "256"
        alg_name = 'sha' + sha_num              # e.g. "sha256"
        try:
            h = hashlib.new(alg_name)
        except ValueError:
            errors.append('{}: unsupported hash algorithm {!r}'.format(dest, hash_alg))
            continue
        try:
            with open(dest, 'rb') as fh:
                for block in iter(lambda: fh.read(65536), b''):
                    h.update(block)
        except OSError as e:
            errors.append('{}: could not read file: {}'.format(dest, str(e)))
            continue
        actual_hex = h.hexdigest()
        expected_hex = base64.b64decode(hash_b64).hex()
        if actual_hex != expected_hex:
            errors.append(
                '{}: checksum mismatch (expected {}, got {})'.format(
                    dest, expected_hex, actual_hex)
            )
    return errors


def create_savf_symlinks(queued):
    '''
    Create IBM i-compatible symlinks for downloaded *SAVF files:
      <ptf_id>.savf  →  Q<ptf_id>.FILE   (save file)
      <ptf_id>.50.txt  →  Q<ptf_id>.MBR  (cover letter)

    Mirrors the symlink creation performed by download_fix() on the synchronous
    path.  Silently skips symlinks that already exist.

    arguments:
        queued (list): file list from the download_url DB column.

    returns:
        list: paths of symlinks that were created.
    '''
    from pathlib import Path

    created = []
    for entry in queued:
        dest = entry.get('dest', '')
        if not dest:
            continue
        ext = Path(dest).suffix.lower()
        directory = str(Path(dest).parent) + '/'
        if ext == '.savf':
            link_name = directory + 'Q' + Path(dest).stem + '.FILE'
            try:
                os.symlink(dest, link_name)
                created.append(link_name)
            except FileExistsError:
                pass
        elif ext == '.txt':
            # Cover letter: <ptf_id>.50.txt → Q<ptf_id>.MBR
            stem = Path(Path(dest).stem).stem   # strip both extensions
            link_name = directory + 'Q' + stem + '.MBR'
            try:
                os.symlink(dest, link_name)
                created.append(link_name)
            except FileExistsError:
                pass
    return created


def build_savf_ptf_info(queued, directory, order_id=None, description=None):
    '''
    Build single_ptf_info records from downloaded *SAVF XML descriptor files.

    Each .xml entry in the queued list corresponds to one downloaded PTF
    (primary or requisite).  The XML InstallableUnit element is parsed to
    extract ptf_id, product, and release — the same fields extracted by
    extract_xml_file_info() in the synchronous download_fix() path.

    file_path is set to the full path of the Q<ptf_id>.FILE symlink (not the
    directory), matching the SNDPTFORD convention used by ibmi_download_fix.
    This allows ibmi_fix_repo action=find checksum=true to locate and verify
    the file using os.path.isfile(file_path) without any special-casing.

    arguments:
        queued (list): file list from the download_url DB column.
        directory (str): local download directory.
        order_id (str): EFD order/transaction ID from the download_status row.
        description (str): human-readable description from the download_status row.

    returns:
        list: [{ptf_id, product, release, file_path, file_name, order_id,
                description}, ...]
              suitable for passing to write_single_ptf_info().
    '''
    import xml.etree.ElementTree as ET
    from pathlib import Path

    ns_dd = 'http://docs.oasis-open.org/sdd/ns/deploymentDescriptor'
    ns_common = 'http://docs.oasis-open.org/sdd/ns/common'

    norm_dir = directory.rstrip('/') + '/'

    ptf_list = []
    for entry in queued:
        dest = entry.get('dest', '')
        if not dest or not dest.lower().endswith('.xml'):
            continue
        try:
            root = ET.parse(dest).getroot()
            iu = root.find('{{{}}}'.format(ns_dd) + 'InstallableUnit')
            identity = iu.find('{{{}}}'.format(ns_dd) + 'Identity') if iu is not None else None
            if identity is None:
                continue
            product = identity.attrib.get('softwareID', '')
            ver_el = identity.find('{{{}}}'.format(ns_common) + 'Version')
            release = ver_el.text if ver_el is not None else ''
            name_el = identity.find('{{{}}}'.format(ns_common) + 'Name')
            ptf_id = (name_el.text or '').split()[0] if name_el is not None else ''
            if ptf_id and product:
                file_name = 'Q' + ptf_id + '.FILE'
                # Use the full symlink path as file_path, matching the SNDPTFORD
                # convention in ibmi_download_fix where file_path is the complete
                # IFS path to the save file (e.g. /qsys.lib/qgpl.lib/QSJ08500.FILE).
                ptf_list.append({
                    'ptf_id': ptf_id,
                    'product': product,
                    'release': release,
                    'file_path': norm_dir + file_name,
                    'file_name': file_name,
                    'order_id': order_id,
                    'description': description,
                })
        except Exception:
            pass   # malformed XML — skip silently
    return ptf_list


def sha1_file(path):
    '''Compute SHA1 hex digest of a file; return empty string on any error.'''
    import hashlib
    try:
        h = hashlib.sha1()
        with open(path, 'rb') as fh:
            for block in iter(lambda: fh.read(65536), b''):
                h.update(block)
        return h.hexdigest()
    except OSError:
        return ''


def write_single_ptf_info(database, ptf_list):
    '''
    Insert or replace records in the single_ptf_info table.

    Mirrors db_write_single_ptf_info() in ibmi_download_fix_from_cloud.py;
    duplicated here to avoid cross-module imports.

    NOTE: the single_ptf_info schema and row population are duplicated in other places.
    If the record changes here, update them too:
      - plugins/modules/ibmi_fix_repo.py  (single_ptf_dict, the canonical schema)
      - plugins/modules/ibmi_download_fix_from_cloud.py  (db_write_single_ptf_info();
        sync *SAVF and sync individual PTF *IMAGE)
      - roles/fix_repo_extract_single_ptf_image_info  (async individual PTF *IMAGE)
      - roles/fix_repo_check_download_individual_ptfs  (ibmi_download_fix / SNDPTFORD)
      - build_savf_ptf_info() in this module, which builds the rows passed here

    file_path in each entry is expected to be the full path to the Q<ptf>.FILE
    symlink (as set by build_savf_ptf_info), matching the SNDPTFORD convention.
    A SHA1 checksum is computed from that file and stored in the checksum column
    so that subsequent ibmi_fix_repo action=find checksum=true calls can verify
    the file without re-computing it from scratch and match the stored value.

    order_id and description are copied from the download_status row (via
    build_savf_ptf_info) so the single_ptf_info record is fully populated,
    matching what SNDPTFORD-based records contain.

    arguments:
        database (str): Path to the SQLite3 repository database.
        ptf_list (list): [{ptf_id, product, release, file_path, file_name,
                           order_id, description}, ...]
    '''
    conn = open_db(database)
    single_ptf_cols_ddl = (
        'id INTEGER PRIMARY KEY AUTOINCREMENT, '
        'ptf_id CHAR(10), order_id VARCHAR(50), file_path TEXT, '
        'file_name CHAR(10), product CHAR(10), release CHAR(10), '
        'description TEXT, checksum TEXT, ptf_status CHAR(10), '
        'download_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP, '
        'add_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP, '
        'source CHAR(20) DEFAULT "fix_management"'
    )
    conn.execute(
        'CREATE TABLE IF NOT EXISTS single_ptf_info ({}, '
        'CONSTRAINT single_ptf_info_idx UNIQUE (ptf_id, product))'.format(single_ptf_cols_ddl)
    )
    for entry in ptf_list:
        ptf_id = entry.get('ptf_id', '')
        product = entry.get('product', '')
        if not ptf_id or not product:
            continue
        file_path = entry.get('file_path', '')
        # Compute SHA1 of the save file so that ibmi_fix_repo action=find
        # checksum=true can verify it using the same algorithm it uses for
        # SNDPTFORD records (module.sha1 also produces a SHA1 hex digest).
        checksum = sha1_file(file_path) if file_path else ''
        conn.execute(
            'INSERT OR REPLACE INTO single_ptf_info '
            '(ptf_id, product, file_path, file_name, release, '
            'order_id, description, checksum, source) '
            'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (ptf_id, product,
             file_path, entry.get('file_name', ''),
             entry.get('release', ''),
             entry.get('order_id') or None,
             entry.get('description') or None,
             checksum or None, 'cloud')
        )
    conn.commit()
    conn.close()


def run_pass_b(module, database, efd_txn_id, file_path):
    '''
    Check whether the batch background download is complete.

    download_url in the DB holds a JSON object written by run_pass_a() (for
    *IMAGE downloads) or start_savf_download_async() (for *SAVF downloads):
      {"files": [{"url":..., "dest":..., ...}, ...],
       "batch_sentinel": "<path_prefix>",
       "delivery_format": "*SAVF"}   # key present only for *SAVF records

    Pass B checks:
      - <batch_sentinel>.error → FAILED; read and report error message.
      - <batch_sentinel>.done  → all files downloaded; for *SAVF records,
          additionally verifies SHA checksums, creates Q*.FILE / Q*.MBR
          symlinks, and populates single_ptf_info; then updates DB to DOWNLOADED.
      - Neither present        → still in progress; report per-file .done count.

    arguments:
        module (dict): The Ansible module.
        database (str): Path to the SQLite3 repo database.
        efd_txn_id (str): EFD transaction ID (from EFD response).
        file_path (str): Local destination directory.

    returns:
        tuple(bool, str): (complete, msg)
        complete=True means all downloads finished and post-processing succeeded.
    '''
    msg = ''
    if file_path and file_path[-1] != '/':
        file_path += '/'

    conn = open_db(database)
    cur = conn.execute(
        'SELECT download_url FROM download_status WHERE order_id=?', (efd_txn_id,)
    )
    row = cur.fetchone()
    conn.close()

    if not row or not row['download_url']:
        msg += ' No download_url recorded for txn={}; cannot check sentinel.'.format(efd_txn_id)
        return False, msg

    try:
        parsed = json.loads(row['download_url'])
        queued = parsed['files']
        batch_sentinel = parsed['batch_sentinel']
        delivery_format = parsed.get('delivery_format', '*IMAGE')
    except (ValueError, TypeError, KeyError) as e:
        msg += ' Malformed download_url for txn={}: {}.'.format(efd_txn_id, str(e))
        return False, msg

    msg += ' Checking batch sentinel {} for txn={} ({:d} file(s)).'.format(
        batch_sentinel, efd_txn_id, len(queued))

    if os.path.exists(batch_sentinel + '.error'):
        with open(batch_sentinel + '.error') as fh:
            err_msg = fh.read().strip()
        db_update(database, efd_txn_id, {
            'download_status': 'FAILED',
            'download_end_time': str(datetime.datetime.now()),
        })
        msg += ' Batch FAILED for txn={}: {}.'.format(efd_txn_id, err_msg)
        return False, msg

    if os.path.exists(batch_sentinel + '.done'):
        if delivery_format == '*SAVF':
            # Checksum verification against EFD-provided SHA hashes.
            checksum_errors = verify_savf_checksums(queued)
            if checksum_errors:
                db_update(database, efd_txn_id, {
                    'download_status': 'FAILED',
                    'download_end_time': str(datetime.datetime.now()),
                })
                msg += ' Checksum verification FAILED for txn={}: {}'.format(
                    efd_txn_id, '; '.join(checksum_errors))
                return False, msg
            msg += ' Checksums verified for txn={}.'.format(efd_txn_id)

            # Symlink creation: Q*.FILE and Q*.MBR for IBM i compatibility.
            created_links = create_savf_symlinks(queued)
            if created_links:
                msg += ' Created {:d} symlink(s).'.format(len(created_links))

            # Populate single_ptf_info from XML descriptors (primary + requisites).
            # Pass order_id and description from the download_status row so the
            # single_ptf_info record is fully populated (matches SNDPTFORD records).
            ds_order_id = None
            ds_description = None
            conn_ds = open_db(database)
            cur_ds = conn_ds.execute(
                'SELECT order_id, description FROM download_status WHERE order_id=?',
                (efd_txn_id,)
            )
            ds_row = cur_ds.fetchone()
            conn_ds.close()
            if ds_row:
                ds_order_id = ds_row['order_id']
                ds_description = ds_row['description']
            ptf_list = build_savf_ptf_info(queued, file_path,
                                           order_id=ds_order_id,
                                           description=ds_description)
            if ptf_list:
                try:
                    write_single_ptf_info(database, ptf_list)
                    msg += ' {:d} single_ptf_info record(s) written.'.format(len(ptf_list))
                except Exception as e:
                    msg += ' Warning: could not write single_ptf_info: {}.'.format(str(e))

        # Move per-file .done (and .warn) sentinels into _meta/ to keep the
        # download directory clean.  Applies to both *SAVF and *IMAGE formats.
        # The batch sentinel itself already lives in _meta/.
        meta_dir = os.path.dirname(batch_sentinel) + '/'
        moved_sentinels = 0
        for entry in queued:
            dest = entry.get('dest', '')
            for suffix in ('.done', '.warn'):
                sentinel = dest + suffix
                if os.path.exists(sentinel):
                    try:
                        os.rename(sentinel, meta_dir + os.path.basename(sentinel))
                        moved_sentinels += 1
                    except OSError:
                        pass
        if moved_sentinels:
            msg += ' Moved {:d} sentinel file(s) to _meta/.'.format(moved_sentinels)

        db_update(database, efd_txn_id, {
            'download_status': 'DOWNLOADED',
            'download_end_time': str(datetime.datetime.now()),
        })
        msg += ' Batch complete for txn={}; DB updated to DOWNLOADED.'.format(efd_txn_id)
        return True, msg

    # Still in progress — report per-file .done count for visibility.
    done_count = sum(1 for e in queued if os.path.exists(e.get('dest', '') + '.done'))
    msg += ' {:d}/{:d} file(s) done for txn={} — batch still in progress.'.format(
        done_count, len(queued), efd_txn_id)
    return False, msg


# -------------------------------------------------------------------------
# Main
# -------------------------------------------------------------------------

def main():
    module = AnsibleModule(
        argument_spec=dict(
            transaction_list=dict(type='list', elements='str', required=False),
            directory=dict(type='str', required=False),
            credentials=dict(type='dict', required=True),
            database=dict(type='path', default='~/ibmi_ansible/fix_management/repo.sqlite3'),
            # strict_size=true enables fatal size-mismatch checking for .BIN image
            # volumes.  Non-.BIN files (e.g. .TXT readme) are always warn-only since
            # EFD-reported sizes for those files are known to differ from actual sizes.
            strict_size=dict(type='bool', default=False),
        ),
        supports_check_mode=False,
    )
    ibmi_util.log_info('version: ' + __ibmi_module_version__, module._name)

    global payload_pid, payload_seq, payload_files, server_credentials

    credentials = module.params['credentials']
    required_keys = ['machine_model', 'machine_type', 'serial_number', 'country']
    if not all(k in credentials for k in required_keys):
        module.fail_json(msg='Credentials missing required fields: ' + ', '.join(required_keys))

    server_credentials = {k: credentials[k].strip() for k in required_keys}
    payload_pid = str(os.getpid())
    payload_seq = 0
    payload_files = []

    database = module.params['database']
    transaction_list = module.params['transaction_list']
    directory = module.params['directory']
    strict_size = module.params['strict_size']

    startd = datetime.datetime.now()

    # Collect the rows to process
    if transaction_list:
        rows_to_process = []
        for txn_id in transaction_list:
            row = db_get_row(database, txn_id)
            if row is None:
                # No DB record for this transaction ID (use_repo_db=false on the original
                # download call, or the DB was lost/wrong path).  Synthesize a minimal row
                # so the caller gets a PREPARING entry back rather than a hard crash.
                # Tag it explicitly: real PREPARING rows written by db_write_preparing()
                # also have download_url=NULL until Pass A succeeds, so download_url cannot
                # be used as the discriminator.
                row = {
                    'order_id': txn_id,
                    'download_status': 'PREPARING',
                    'ptf_group_number': '',
                    'file_path': directory or '',
                    'download_url': None,
                    '_synthesized': True,
                }
            rows_to_process.append(row)
    else:
        rows_to_process = db_get_pending(database)

    if not rows_to_process:
        results['msg'] = 'No pending cloud downloads found.'
        module.exit_json(**results)

    changed = False
    status_list = []

    for row in rows_to_process:
        efd_txn_id = row['order_id']
        current_status = row.get('download_status', 'PREPARING')
        ptf_id = row.get('ptf_group_number', '') or ''
        file_path = row.get('file_path', '') or directory or ''
        entry = {
            'efd_transaction_id': efd_txn_id,
            'ptf_id': ptf_id,
            'file_path': file_path,
            'download_status': current_status,
            'complete_time': None,
        }

        if current_status == 'PREPARING':
            # Synthesized rows (no real DB record for this transaction ID) cannot be
            # advanced — there is no live EFD transaction to poll.  Real PREPARING rows
            # written by db_write_preparing() also have download_url=NULL until Pass A
            # succeeds, so download_url cannot be used as the discriminator here.
            if row.get('_synthesized'):
                results['msg'] += (
                    ' Transaction {} not found in database;'
                    ' returned as synthesized PREPARING entry.'.format(efd_txn_id)
                )
                status_list.append(entry)
                continue

            # Respect the EFD processTime estimate: if the ISO build window has not
            # elapsed since download_start_time, skip Pass A entirely for this run.
            # This avoids burning an EFD API call before the cloud is ready.
            pt_seconds = int(row.get('process_time') or 0)
            if pt_seconds > 0:
                start_str = row.get('download_start_time')
                if start_str:
                    try:
                        start_dt = datetime.datetime.strptime(
                            str(start_str)[:19], '%Y-%m-%d %H:%M:%S'
                        )
                        elapsed = (datetime.datetime.utcnow() - start_dt).total_seconds()
                        if elapsed < pt_seconds:
                            remaining = int(pt_seconds - elapsed)
                            results['msg'] += (
                                ' Skipping Pass A for txn={}: EFD ISO build window not elapsed'
                                ' ({:d}s remaining of {:d}s estimate).'.format(
                                    efd_txn_id, remaining, pt_seconds)
                            )
                            status_list.append(entry)
                            continue
                    except (ValueError, TypeError):
                        pass  # unparseable timestamp — fall through to Pass A

            advanced, pmsg = run_pass_a(module, database, efd_txn_id, ptf_id, file_path,
                                        strict_size=strict_size)
            results['msg'] += pmsg
            if advanced:
                entry['download_status'] = 'DOWNLOADING'
                changed = True
            # Immediately attempt Pass B — harmless if sentinel not yet present
            complete, bmsg = run_pass_b(module, database, efd_txn_id, file_path)
            results['msg'] += bmsg
            if complete:
                entry['download_status'] = 'DOWNLOADED'
                entry['complete_time'] = str(datetime.datetime.now())
                changed = True

        elif current_status == 'DOWNLOADING':
            complete, bmsg = run_pass_b(module, database, efd_txn_id, file_path)
            results['msg'] += bmsg
            if complete:
                entry['download_status'] = 'DOWNLOADED'
                entry['complete_time'] = str(datetime.datetime.now())
                changed = True

        elif current_status in ('DOWNLOADED', 'FAILED'):
            # Nothing to advance — just report current state
            entry['complete_time'] = row.get('download_end_time')

        status_list.append(entry)

    results['status_list'] = status_list
    results['changed'] = changed

    cleanup_payload_files(module)

    endd = datetime.datetime.now()
    results['delta'] = str(endd - startd)
    results['start'] = str(startd)
    results['end'] = str(endd)

    module.exit_json(**results)


if __name__ == '__main__':
    main()
