#!/usr/bin/python
# -*- coding: utf-8 -*-

# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# Author, Xu Meng <mengxumx@cn.ibm.com>

from __future__ import absolute_import, division, print_function

__metaclass__ = type

ANSIBLE_METADATA = {'metadata_version': '1.1',
                    'status': ['preview'],
                    'supported_by': 'community'}

DOCUMENTATION = r'''
---
module: ibmi_fix_repo
short_description: Manipulate the PTF database via sqlite3
version_added: '1.1.0'
description:
     - The C(ibmi_fix_repo) module manipulate the PTF database via sqlite3.
     - Required dependencies are C(SQLite3 >= 3.26) and python module C(requests).
     - Install them using C(yum install libsqlite3) and C(pip3 install requests)
options:
  action:
    description:
      - The action the C(ibmi_fix_repo) module takes towards the PTF database.
      - C(add), C(update), C(find), C(delete) or C(clear).
    type: str
    required: yes
  type:
    description:
      - The type of the target, C(single_ptf), C(ptf_group) or C(download_status).
    type: str
  checksum:
    description:
      - Specified if check the ptf/group image files as well when checking database
    type: bool
    default: False
  database:
    description:
      - Specified database file name, e.g. '/tmp/testdb.sqlite3'
    type: path
    default: '/etc/ibmi_ansible/fix_management/repo.sqlite3'
  parameters:
    description:
      - The binding parameters for the action executed by the task.
    type: list
    elements: dict

author:
  - Xu Meng(@dmabupt)
'''

EXAMPLES = r'''
- name: add some group records
  ibm.power_ibmi.ibmi_fix_repo:
    action: 'add'
    type: 'ptf_group'
    checksum: true
    parameters:
      - {'order_id':'2020579181', 'file_path':'/QIBM/UserData/OS/Service/ECS/PTF/2020579181'}
- name: query some PTFs records
  ibm.power_ibmi.ibmi_fix_repo:
    action: "find"
    type: 'ptf_group'
    parameters:
      - {'ptf_group_number':'SF99738', 'ptf_group_level':'10'}
- name: delete some PTFs records
  ibm.power_ibmi.ibmi_fix_repo:
    action: "delete"
    type: 'ptf_group'
    parameters:
      - {'ptf_group_number':'SF99738', 'ptf_group_level':'10'}
- name: run sql to drop the table
  ibm.power_ibmi.ibmi_fix_repo:
    action: "clear"
    type: 'ptf_group'
'''

RETURN = r'''
start:
    description: The sql statement execution start time.
    returned: always
    type: str
    sample: '2019-12-02 11:07:53.757435'
end:
    description: The sql statement execution end time.
    returned: always
    type: str
    sample: '2019-12-02 11:07:54.064969'
delta:
    description: The sql statement execution delta time.
    returned: always
    type: str
    sample: '0:00:00.307534'
row_changed:
    description: The updated row number after add/update/delete operations.
    returned: when action is 'update', 'add' or 'delete'
    type: str
    sample: 1
rows:
    description: The result of the found PTFs.
    returned: when action is 'find'
    type: list
    elements: dict
    sample: [
        {
            "add_time": "2020-08-17 00:26:01",
            "checksum": "d02367d07c5ef43a5722a1ad2c36034409aad2fe",
            "description": "SF99738 740 Group Security",
            "download_time": "2020-08-17 00:26:01",
            "file_name": "S6582V01.BIN",
            "file_path": "/QIBM/UserData/OS/Service/ECS/PTF/2020579181",
            "id": 1,
            "order_id": "2020579181",
            "product": null,
            "ptf_group_level": 10,
            "ptf_group_number": "SF99738",
            "ptf_group_status": null,
            "ptf_list": [
                "SI69187",
                "SI69189",
                "SI69886",
                "SI70103",
                "SI70725",
                "SI70734",
                "SI70767",
                "SI70819",
                "SI70961",
                "SI71097",
                "SI71746",
                "SI72577",
                "SI72646",
                "SI73284",
                "SI73415",
                "SI73430",
                "SI73482"
            ],
            "release": "R740",
            "release_date": "07/07/2020",
            "source": "fix_management"
        }
    ]
sql:
    description: The formatted sql statement executed by the task.
    returned: always
    type: str
    sample: "SELECT * FROM ptf_group_image_info WHERE ptf_group_number=:ptf_group_number AND ptf_group_level=:ptf_group_level"
parameters:
    description: The input binding parameters for the sql statement executed by the task.
    returned: always
    type: list
    elements: dict
    sample: [
        {
            "ptf_group_level": "10",
            "ptf_group_number": "SF99738"
        }
    ]
'''

from ansible_collections.ibm.power_ibmi.plugins.module_utils.ibmi import ibmi_util
from ansible.module_utils.basic import AnsibleModule
import os
import sqlite3
import datetime
import re
import json


__ibmi_module_version__ = "3.6.0"

single_ptf_table = 'single_ptf_info'
ptf_group_image_table = 'ptf_group_image_info'
download_status_table = 'download_status'


# NOTE: single_ptf_info row format.  If the columns, or the way a row is populated,
# change here, make the matching change in the other places that write single_ptf_info
# rows (the two modules keep their own copy of the CREATE TABLE and INSERT; the roles
# pass the row fields to this module):
#   - plugins/modules/ibmi_download_fix_from_cloud.py         db_write_single_ptf_info()
#       (sync *SAVF download, sync individual PTF *IMAGE download)
#   - plugins/modules/ibmi_download_fix_from_cloud_status.py  write_single_ptf_info(),
#       build_savf_ptf_info()  (async *SAVF download, on completion)
#   - roles/fix_repo_extract_single_ptf_image_info            (async individual PTF *IMAGE)
#   - roles/fix_repo_check_download_individual_ptfs           (ibmi_download_fix / SNDPTFORD)
single_ptf_dict = {
    'id': 'INTEGER PRIMARY KEY AUTOINCREMENT',
    'ptf_id': 'CHAR(10)',
    'order_id': 'VARCHAR(50)',
    'file_path': 'TEXT',
    'file_name': 'CHAR(10)',
    'product': 'CHAR(10)',
    'release': 'CHAR(10)',
    'description': 'TEXT',
    'checksum': 'TEXT',
    'ptf_status': 'CHAR(10)',
    'download_time': 'TIMESTAMP DEFAULT CURRENT_TIMESTAMP',
    'add_time': 'TIMESTAMP DEFAULT CURRENT_TIMESTAMP',
    'source': 'CHAR(20) DEFAULT "fix_management"',
}


# NOTE: ptf_group_image_info row format.  If the columns, or the way a row is populated
# (including get_group_name_from_txt() and check_sum() readme/checksum handling), change
# here, make the matching change in the other places that write ptf_group_image_info rows:
#   - plugins/modules/ibmi_download_fix_from_cloud.py   db_write_ptf_group_info()
#       (sync PTF group *IMAGE download; keeps its own CREATE TABLE, readme parsing and INSERT)
#   - roles/fix_repo_extract_ptf_group_info             (async PTF group *IMAGE, and IBM i
#       ibmi_download_fix, once the download is complete)
#   - roles/fix_repo_download_add_ptf_group             (IBM i ibmi_download_fix, initial
#       partial row with ptf_list, level and release_date)
ptf_group_image_dict = {
    'id': 'INTEGER PRIMARY KEY AUTOINCREMENT',
    'order_id': 'VARCHAR(50)',
    'file_path': 'TEXT',
    'ptf_group_number': 'CHAR(10)',
    'ptf_group_level': 'INTEGER DEFAULT 0',
    'release_date': 'TIMESTAMP',
    'release': 'CHAR(10)',
    'description': 'TEXT',
    'url': 'TEXT',
    'ptf_list': 'TEXT',
    'file_name': 'CHAR(10)',
    'checksum': 'TEXT',
    'ptf_group_status': 'CHAR(20)',
    'download_time': 'TIMESTAMP DEFAULT CURRENT_TIMESTAMP',
    'add_time': 'TIMESTAMP DEFAULT CURRENT_TIMESTAMP',
    'source': 'CHAR(20) DEFAULT "fix_management"',
}


download_status_dict = {
    'id': 'INTEGER PRIMARY KEY AUTOINCREMENT',
    'download_status': 'CHAR(20)',
    # order_id is CHAR(10) for traditional DB compatibility (non-cloud download).
    # Widened dynamically to VARCHAR(100) by the cloud download module.
    # SQLite text affinity ensures complete runtime compatibility across both paths.
    'order_id': 'CHAR(10)',
    'job_name': 'CHAR(30)',
    'file_path': 'TEXT',
    'description': 'TEXT',
    'ptf_group_number': 'CHAR(10)',
    'ptf_group_level': 'INTEGER DEFAULT 0',
    'release_date': 'TIMESTAMP',
    'download_start_time': 'TIMESTAMP DEFAULT CURRENT_TIMESTAMP',
    'download_end_time': 'TIMESTAMP DEFAULT CURRENT_TIMESTAMP',
    'add_time': 'TIMESTAMP DEFAULT CURRENT_TIMESTAMP',
    # Origin of the download: 'cloud' (ibmi_download_fix_from_cloud) or the default
    # 'fix_management' (IBM i ibmi_download_fix).  The cloud module adds this column by
    # migration; declared here so tables created by this module carry it as well.
    # NOTE: this module does not migrate existing tables (CREATE TABLE IF NOT EXISTS), so a
    # download_status table created before this column was declared, and not yet touched by a
    # cloud module, will not have it.  Callers must not write 'source' to download_status, and
    # readers must tolerate its absence (e.g. .get('source') | default('fix_management', true)),
    # unless the table is known to have been migrated.
    'source': 'CHAR(20) DEFAULT "fix_management"',
}


required_params_enable_checksum = {
    'single_ptf': ['file_path', 'ptf_id', 'product'],
    # release_date is intentionally absent: it is not present in the downloaded
    # .TXT file so check_sum() cannot derive it, and the column is nullable.
    # Callers that have a real release_date (e.g. from ibmi_fix_group_check)
    # may still pass it; check_sum() copies it if provided (line 439).
    'ptf_group': ['file_path', 'ptf_group_number', 'ptf_group_level'],
    'download_status': ['order_id'],
}


required_params_disable_checksum = {
    'single_ptf': ['ptf_id', 'product'],
    'ptf_group': ['ptf_group_number', 'ptf_group_level'],
    'download_status': ['order_id'],
}

# Constraints used for ON CONFLICT upsert keys and UNIQUE index creation.
# These must match the actual UNIQUE constraint on each table.
# NOTE: release_date is intentionally absent from 'ptf_group'.  SQLite treats
# NULL as distinct from every other value (including NULL) in a UNIQUE index,
# so including a nullable column like release_date breaks upsert — every insert
# with release_date=NULL would create a new row rather than update the existing one.
upsert_constraints = {
    'single_ptf': ['ptf_id', 'product'],
    'ptf_group': ['ptf_group_number', 'ptf_group_level'],
    'download_status': ['order_id'],
}


def get_constraints(_type):
    return ','.join(upsert_constraints.get(_type))


def json2obj(json_str):
    if isinstance(json_str, str):
        return json.loads(json_str)
    return json_str


def obj2json(obj):
    if isinstance(obj, str):
        return obj
    return json.dumps(obj, separators=(',', ':'))


def getpath(dir_path):
    if dir_path.endswith('.FILE'):
        return dir_path
    if not os.path.isdir(dir_path):
        return 'FileNotFound'
    downloaded_files = dict(
        txt='',
        images=[]
    )
    cum_txt = None
    with os.scandir(dir_path) as dirs:
        for entry in dirs:
            if entry.name.endswith('.TXT'):
                downloaded_files['txt'] = os.path.join(dir_path, entry.name)
            elif entry.name.endswith('.txt'):
                cum_txt = os.path.join(dir_path, entry.name)
            elif entry.name.endswith('.BIN') or entry.name.endswith('.bin'):
                downloaded_files['images'].append(os.path.join(dir_path, entry.name))
    if cum_txt:  # this is a cum directory
        downloaded_files['txt'] = cum_txt
    return downloaded_files


# file_path: /QIBM/UserData/OS/Service/ECS/PTF/2021109109/S6582.TXT
def get_group_name_from_txt(file_path):
    pattern_ptf = r'[A-Z]{2}\d{5}'
    pattern_group = r'(?P<group>[A-Z]{2}\d{5})\s+Level\s+(?P<level>\d+)'
    pattern_vrm = r'VERSION\s+(?P<v>\d+)\s+RELEASE\s+(?P<r>\d+)\.(?P<m>\d+)'
    # Newer (cloud/EFD) readmes have no "VERSION n RELEASE n.n" text; the release is on
    # the group's row of the PTF table instead:
    #   SF99962   ORDERED   <<< Shipped >>>   SEL Lst    V7R6M0
    pattern_vrm_sel = r'\bSEL\s+Lst\s+(?P<vrm>V\d+R\d+M\d+)'

    group_name = None
    group_level = -1
    vrm = None
    idx_in_group = -100
    ptf_list = []
    lines = []

    with open(file_path, 'r', encoding="utf-8") as f:
        lines += filter(None, (line.strip() for line in f))

    for idx, val in enumerate(lines):
        if vrm is None:
            vrm_line = re.search(pattern_vrm, val)
            if vrm_line:
                vrm = 'V' + vrm_line.group('v') + 'R' + vrm_line.group('r') + 'M' + vrm_line.group('m')
            else:
                vrm_line = re.search(pattern_vrm_sel, val)
                if vrm_line:
                    vrm = vrm_line.group('vrm')
        if group_name is None:
            ptf_line = re.search(pattern_group, val)
            if ptf_line:
                idx_in_group = idx
                group_name = ptf_line.group('group')
                group_level = ptf_line.group('level')
        if idx == idx_in_group + 1:
            idx_in_group += 1
            ptf_line = re.search(pattern_ptf, val)
            if ptf_line:
                ptf_list.append(ptf_line.group())
            else:
                break

    group_item = dict(
        group=group_name,
        level=group_level,
        vrm=vrm,
        ptf_list=obj2json(ptf_list)
    )
    return group_item


# check invalid input parameters
def check_param(module, parameters, _type, checksum):
    success_list = []
    fail_list = []
    ptfid_pattern = r'^[a-zA-Z0-9]{7}$'
    productid_pattern = r'^[a-zA-Z0-9]{7}$'
    required_params = required_params_disable_checksum.get(_type)
    if checksum is True:
        required_params = required_params_enable_checksum.get(_type)
    for parameter in parameters:
        group_item = parameter.copy()
        rc = 0
        for required_param in required_params:
            if parameter.get(required_param) is None:
                rc = -1
                group_item['msg'] = 'Required parameter [' + required_param + '] is missing in parameters'
                break
        if group_item.get('ptf_id'):
            if not re.match(ptfid_pattern, group_item.get('ptf_id')):
                rc = -2
                group_item['msg'] = 'Input parameter (ptf_id) [' + group_item.get('ptf_id') + '] is not valid'
        if group_item.get('product'):
            if not re.match(productid_pattern, group_item.get('product')):
                rc = -2
                group_item['msg'] = 'Input parameter (product) [' + group_item.get('product') + '] is not valid'
        if rc < 0:
            group_item['rc'] = rc
            fail_list.append(group_item)
            continue
        if isinstance(group_item.get('ptf_list'), list):
            group_item['ptf_list'] = obj2json(parameter.get('ptf_list'))
        group_level = group_item.get('ptf_group_level')
        if isinstance(group_level, str):
            try:
                group_item['ptf_group_level'] = int(group_level)
            except ValueError as ex:
                group_item['msg'] = f'Group level [{group_level}] cannot be converted to int. {ex}'
                group_item['rc'] = -5
                fail_list.append(group_item)
                continue
        success_list.append(group_item)
    return success_list, fail_list


# append checksum data from files to the parameter list
def check_sum(module, parameters, _type):
    success_list = []
    fail_list = []
    if _type == 'ptf_group':
        for parameter in parameters:
            # if input parameters at least contains order_id and file_path, check the files now
            if not parameter.get('file_path'):
                group_item = parameter.copy()
                group_item['msg'] = 'Required parameter [file_path] is missing'
                group_item['rc'] = -1
                fail_list.append(group_item)
                continue
            group_item = {}
            if parameter.get('order_id'):
                group_item['order_id'] = parameter.get('order_id')
            path = parameter.get('file_path')
            group_item['file_path'] = path
            path_object = getpath(path)
            if not isinstance(path_object, dict):
                group_item['msg'] = 'Specified image path [' + path + '] is not a valid directory'
                group_item['rc'] = -2
                fail_list.append(group_item)
                continue
            image_paths = path_object.get('images')
            if len(image_paths) == 0:
                group_item['msg'] = 'Specified image path [' + path + '] is empty'
                if group_item.get('db_record'):
                    group_item['db_record'] += '_NOT_FOUND'
                else:
                    group_item['db_record'] = 'FILE_NOT_FOUND'
                group_item['rc'] = -4
                fail_list.append(group_item)
                continue
            checksums = []
            file_names = []
            rc = 0
            for image_path in image_paths:
                if not os.path.isfile(image_path):
                    group_item['msg'] = 'Target image file [' + image_path + '] not found'
                    if group_item.get('db_record'):
                        group_item['db_record'] += '_NOT_FOUND'
                    else:
                        group_item['db_record'] = 'FILE_NOT_FOUND'
                    rc = -4
                    group_item['rc'] = rc
                    fail_list.append(group_item)
                    break
                checksum = module.sha1(image_path)
                file_name = os.path.basename(image_path)
                if not checksum:
                    group_item['msg'] = 'Target image file [' + image_path + '] is not readable'
                    if group_item.get('db_record'):
                        group_item['db_record'] += '_NOT_READABLE'
                    else:
                        group_item['db_record'] = 'FILE_NOT_READABLE'
                    rc = -3
                    group_item['rc'] = rc
                    fail_list.append(group_item)
                    break
                checksums.append(file_name + ':' + checksum)
                file_names.append(file_name)
            if rc < 0:
                continue
            group_item['checksum'] = obj2json(checksums)
            group_item['file_name'] = obj2json(file_names)
            if parameter.get('release_date'):
                group_item['release_date'] = parameter.get('release_date')
            if parameter.get('description'):
                group_item['description'] = parameter.get('description')
            if parameter.get('url'):
                group_item['url'] = parameter.get('url')

            group_info_from_txt = get_group_name_from_txt(path_object.get('txt'))
            group_item['ptf_group_number'] = group_info_from_txt.get('group')
            group_item['ptf_group_level'] = int(group_info_from_txt.get('level'))
            if group_item.get('ptf_group_number') == parameter.get('ptf_group_number') and \
                    group_item.get('ptf_group_level') == int(parameter.get('ptf_group_level')):
                if parameter.get('release'):
                    group_item['release'] = parameter.get('release')
                if parameter.get('ptf_list'):
                    group_item['ptf_list'] = obj2json(parameter.get('ptf_list'))
            else:
                group_item['release'] = group_info_from_txt.get('vrm')
                group_item['ptf_list'] = obj2json(group_info_from_txt.get('ptf_list'))
            success_list.append(group_item)
    elif _type == 'single_ptf':
        for parameter in parameters:
            # if input parameters are valid, check the file now
            ptf_item = parameter.copy()
            if not parameter.get('file_path'):
                ptf_item['msg'] = 'Required parameter [file_path] is missing'
                ptf_item['rc'] = -1
                fail_list.append(ptf_item)
                continue
            path = parameter.get('file_path')
            if not os.path.isfile(path):
                ptf_item['msg'] = 'Target image file [' + path + '] not found'
                if ptf_item.get('db_record'):
                    ptf_item['db_record'] += '_NOT_FOUND'
                else:
                    ptf_item['db_record'] = 'FILE_NOT_FOUND'
                ptf_item['rc'] = -4
                fail_list.append(ptf_item)
                continue
            ptf_item['file_name'] = os.path.basename(path)
            ptf_item['checksum'] = module.sha1(path)
            if not ptf_item.get('checksum'):
                ptf_item['msg'] = 'Target image file [' + path + '] is not readable'
                if ptf_item.get('db_record'):
                    ptf_item['db_record'] += '_NOT_READABLE'
                else:
                    ptf_item['db_record'] = 'FILE_NOT_READABLE'
                ptf_item['rc'] = -3
                fail_list.append(ptf_item)
                continue
            success_list.append(ptf_item)
    return success_list, fail_list


def select_table_dict(_type):
    constraints = get_constraints(_type)
    if _type == 'ptf_group':
        return ptf_group_image_table, ptf_group_image_dict, 'CONSTRAINT group_idx UNIQUE (' + constraints + ')'
    elif _type == 'single_ptf':
        return single_ptf_table, single_ptf_dict, 'UNIQUE (' + constraints + ')'
    elif _type == 'download_status':
        return download_status_table, download_status_dict, 'CONSTRAINT download_status_idx UNIQUE (' + constraints + ')'


def build_sql_init(_type):
    table, table_dict, constraints = select_table_dict(_type)
    fields = ''
    for k, v in table_dict.items():
        fields += f'{k} {v}, '
    sql = f'CREATE TABLE IF NOT EXISTS {table} ({fields} {constraints})'
    return sql


def build_sql_update(_type, parameters):
    table, table_dict, constraints = select_table_dict(_type)
    names = ''
    values = ''
    upserts = ''
    conflictions = ''
    constraints = get_constraints(_type)
    constraints_list = constraints.split(', ')
    for param_key in parameters[0].keys():
        if param_key in table_dict.keys():
            names += param_key + ', '
            values += ':' + param_key + ', '
            if param_key not in constraints_list:
                upserts += param_key + '=excluded.' + param_key + ', '
    if upserts != '':
        upserts = upserts.rstrip(', ')
        conflictions = f'ON CONFLICT({constraints}) DO UPDATE SET {upserts}'
    name = names.rstrip(', ')
    value = values.rstrip(', ')
    return f'INSERT INTO {table} ({name}) VALUES({value}) {conflictions}'


def build_sql_delete(_type, parameters):
    table, table_dict, constraints = select_table_dict(_type)
    unique_keys = []
    where = ''
    for param_key in parameters[0].keys():
        if param_key in table_dict.keys():
            unique_keys.append(param_key)
    for unique_key in unique_keys:
        where += unique_key + '=:' + unique_key + ' AND '
    if where.endswith(' AND '):
        where = where[:-5]
    return f'DELETE FROM {table} WHERE {where}'


def build_sql_find(_type, parameter):
    table, table_dict, constraints = select_table_dict(_type)
    unique_keys = []
    where = ''
    additional_param = ''
    for param_key, param_val in parameter.items():
        if param_key in table_dict.keys() and param_val is not None:
            unique_keys.append(param_key)
        if param_key == 'additional_param':
            additional_param = parameter.get(param_key)
    for unique_key in unique_keys:
        where += unique_key + '=:' + unique_key + ' AND '
    if where.endswith(' AND '):
        where = where[:-5]
        return f'SELECT * FROM {table} WHERE {where} {additional_param}'
    else:
        return f'SELECT * FROM {table} {additional_param}'


def dict_factory(cursor, row):
    d = {}
    for idx, col in enumerate(cursor.description):
        d[col[0]] = row[idx]
    return d


def run_sql(module, database, parameters, action, _type):
    sql = ''
    success_list = []
    fail_list = []
    table, table_dict, constraints = select_table_dict(_type)

    try:
        ibmi_util.ensure_dir(os.path.dirname(database))
    except Exception:
        module.fail_json(msg='Failed to create path ' + database)

    try:
        conn = sqlite3.connect(database)
        # if the database file not exist, it will be created automatically.
    except sqlite3.Error as e:
        module.fail_json(msg=e.args[0])

    if (conn is not None):
        c = conn.cursor()
        # create the table first if needed.
        sql = build_sql_init(_type)
        c.execute(sql)

        if action == 'add' or action == 'update':
            sql = build_sql_update(_type, parameters)
        elif action == 'delete':
            sql = build_sql_delete(_type, parameters)
        elif action == 'clear':
            sql = 'DROP TABLE IF EXISTS ' + table
        elif action != 'find':
            return -2, 'Unsupported action: ' + action, -1, success_list, fail_list, sql
        try:
            if isinstance(parameters, list):
                if action == 'find':  # cannot execute SELECT statements in executemany()
                    c.row_factory = dict_factory
                    for param in parameters:
                        sql = build_sql_find(_type, param)
                        c.execute(sql, param)
                        rs = c.fetchall()
                        if isinstance(rs, list):
                            if len(rs) > 0:
                                for row in rs:
                                    row['db_record'] = 'MATCH'
                                    if row.get('ptf_list'):
                                        row['ptf_list'] = json2obj(row.get('ptf_list'))
                                    elif row.get('ptf_group_level'):
                                        row['ptf_group_level'] = int(row.get('ptf_group_level'))
                                    if _type == 'ptf_group':
                                        if row.get('checksum'):
                                            row['checksum'] = json2obj(row.get('checksum'))
                                        if row.get('file_name'):
                                            row['file_name'] = json2obj(row.get('file_name'))
                                    success_list.append(row)
                            else:
                                fail_item = param.copy()
                                fail_item['db_record'] = 'RECORD_NOT_FOUND'
                                fail_list.append(fail_item)
                        else:
                            fail_item = param.copy()
                            fail_item['db_record'] = 'UNKNOWN'
                            fail_list.append(fail_item)
                else:
                    c.executemany(sql, parameters)
            else:  # clear/init tables (no param)
                c.execute(sql)
        except sqlite3.Error as e:
            module.fail_json(msg=e.args[0] + ' ***SQL:' + sql + ' ***Param:' + str(parameters))
        finally:
            conn.commit()
            conn.close()

        return 0, '', c.rowcount, success_list, fail_list, sql


# This is only called on action insert or update and checksum is enabled
def merge_param_before_upsert(_type, param_from_input, param_from_file):
    success_list = []
    fail_list = []
    for in_param in param_from_input:
        match_param = None
        # Find if the input parameter's image file exist
        for fs_param in param_from_file:
            if (
                (_type == 'ptf_group' and in_param.get('ptf_group_number') == fs_param.get('ptf_group_number') and
                 # ptf_group_level 0 is a placeholder meaning "not yet known" (PTF groups start at
                 # level 1, so 0 never occurs in practice).  Treat it as a wildcard so the merge
                 # succeeds and the real level derived by check_sum() from the .TXT file overwrites it.
                 (int(in_param.get('ptf_group_level') or 0) == 0 or
                  int(in_param.get('ptf_group_level')) == int(fs_param.get('ptf_group_level'))))
                or
                (_type == 'single_ptf' and
                 in_param.get('ptf_id') == fs_param.get('ptf_id'))
            ):
                for key, val in fs_param.items():
                    # if the input checksum not match with the calculated checksum,
                    # override the input with the real checksum for the db record and no error thrown.
                    if in_param.get(key) is None or in_param.get(key) != val:
                        in_param[key] = val
                match_param = in_param
                break
        if match_param is None:
            in_param['db_record'] = 'FILE_NOT_FOUND'
            fail_list.append(in_param)
        else:
            success_list.append(match_param)
    return success_list, fail_list


# This is only called on action find and checksum is enabled
def checksum_after_find(_type, list_from_db, list_from_file):
    success_list = []
    fail_list = []
    for file_item in list_from_file:
        for db_item in list_from_db:
            if _type == 'ptf_group':
                if db_item.get('ptf_group_number') == file_item.get('ptf_group_number') and \
                   int(db_item.get('ptf_group_level')) == int(file_item.get('ptf_group_level')):
                    # if the input checksum not match with the calculated checksum
                    db_item_checksum = json2obj(db_item.get('checksum'))
                    file_item_checksum = json2obj(file_item.get('checksum'))
                    if [i for i in db_item_checksum if i not in file_item_checksum] == []:
                        db_item['db_record'] = 'MATCH'
                        db_item['checksum'] = file_item_checksum
                        success_list.append(db_item)
                    else:
                        if file_item.get('checksum'):
                            db_item['db_record'] = 'FILE_NOT_MATCH'
                        else:
                            db_item['db_record'] = 'FILE_NOT_FOUND'
                        db_item['checksum'] = db_item_checksum
                        fail_list.append(db_item)
                    break
            elif _type == 'single_ptf':
                new_item = db_item.copy()
                if db_item.get('ptf_id') == file_item.get('ptf_id'):
                    if new_item.get('checksum') == file_item.get('checksum'):
                        new_item['db_record'] = 'MATCH'
                        success_list.append(new_item)
                    else:
                        if file_item.get('checksum'):
                            new_item['db_record'] = 'FILE_NOT_MATCH'
                        else:
                            new_item['db_record'] = 'FILE_NOT_FOUND'
                        fail_list.append(new_item)
                    break

    return success_list, fail_list


def main():
    module = AnsibleModule(
        argument_spec=dict(
            action=dict(type='str', required=True),
            type=dict(type='str'),
            database=dict(type='path', default='/etc/ibmi_ansible/fix_management/repo.sqlite3'),
            parameters=dict(type='list', elements='dict'),
            checksum=dict(type='bool', default=False),
        ),
        supports_check_mode=True,
    )

    ibmi_util.log_info("version: " + __ibmi_module_version__, module._name)

    action = module.params['action'].strip().lower()
    _type = module.params['type']
    database = module.params['database'].strip()
    parameters = module.params['parameters']
    checksum = module.params['checksum']

    if action == 'delete' or _type == 'download_status':
        checksum = False

    result = dict(
        action=action,
        database=database,
        checksum=checksum,
        type=_type,
        parameters=parameters,
        sqlite3Runtime=sqlite3.sqlite_version,
    )

    row_changed = -1
    success_list = []
    fail_list = []
    invalid_params = []
    checksum_failed_params = []
    mismatched_params = []
    fail_list_after_run_sql = []
    list_to_sqlite = []
    sql = ''

    startd = datetime.datetime.now()
    # for adding/updating records, retrieve file's checksum first when checksum == True.
    if action == 'add' or action == 'update':
        # filter out the invalid parameters without required input parameters
        valid_parameters, invalid_params = check_param(module, parameters, _type, checksum)
        if checksum is True:  # filter out the not existing files
            valid_parameters, checksum_failed_params = check_sum(module, valid_parameters, _type)
        if len(valid_parameters) > 0:
            if action == 'add' or _type == 'download_status':  # all the parameter data come from the physical files.
                list_to_sqlite = valid_parameters
            elif action == 'update' and checksum is True:  # merge physical files data into input parameters.
                list_to_sqlite, mismatched_params = merge_param_before_upsert(_type, parameters, valid_parameters)
        else:
            result['fail_list'] = invalid_params + checksum_failed_params
            module.exit_json(**result)
    else:
        list_to_sqlite = parameters
    if action == 'clear' or len(list_to_sqlite) > 0:
        rc, msg, row_changed, success_list, fail_list, sql = run_sql(module, database, list_to_sqlite, action, _type)
        if rc != 0:
            module.fail_json(msg=msg, **result)

        if isinstance(row_changed, int):
            result['row_changed'] = row_changed
        if len(success_list) > 0:  # only for action = 'find'
            # check physical files when the query has been done.
            # because we need the file_path parameter for checksum
            if checksum is True:
                # check_sum returns the checksums of the input list. But it does not compare it.
                # if all the image files exist, fail_list_not_existing_files is empty.
                success_list_existing_files, fail_list_not_existing_files = check_sum(module, success_list, _type)
                # checksum_after_find compares the checksums with the database records.
                # if all parameters' checksums are matched, fail_list_checksum_mismatched is empty
                # it also adds the PTF lists of groups to the result.
                success_list_checksum_matched, fail_list_checksum_mismatched = checksum_after_find(_type, success_list, success_list_existing_files)
                fail_list_after_run_sql = fail_list_not_existing_files + fail_list_checksum_mismatched
                result['success_list'] = success_list_checksum_matched
            else:
                result['success_list'] = success_list
    if len(fail_list) > 0 or len(invalid_params) > 0 or len(checksum_failed_params) > 0 or len(fail_list_after_run_sql) > 0 or len(mismatched_params) > 0:
        result['fail_list'] = fail_list + invalid_params + checksum_failed_params + fail_list_after_run_sql + mismatched_params

    endd = datetime.datetime.now()
    delta = endd - startd
    result['sql'] = sql
    result['start'] = str(startd)
    result['end'] = str(endd)
    result['delta'] = str(delta)

    module.exit_json(**result)


if __name__ == '__main__':
    main()
