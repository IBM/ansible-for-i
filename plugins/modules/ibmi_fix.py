#!/usr/bin/python
# -*- coding: utf-8 -*-

# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# Author, Wang Yun <cdlwangy@cn.ibm.com>


from __future__ import absolute_import, division, print_function

__metaclass__ = type

ANSIBLE_METADATA = {'metadata_version': '1.1',
                    'status': ['preview'],
                    'supported_by': 'community'}

DOCUMENTATION = r'''
---
module: ibmi_fix
short_description: Install, remove or query an individual fix or a set of fixes on to IBM i system.
version_added: '1.0.0'
description:
     - The C(ibmi_fix) module install fixes to target IBM i system.
     - The installation file of the fixes should be in the format of save file.
     - The fixes are normally known as PTFs for IBM i users.
options:
  save_file_object:
    description:
      - The object name of the save file to be installed.
    type: str
  save_file_lib:
    description:
      - The library name of the save file to be installed.
    type: str
    default: 'QGPL'
  product_id:
    description:
      - Product identifier to which PTFs are applied.
    type: str
  fix_list:
    description:
      - PTF list that will be applied to the IBM i system.
    type: list
    elements: str
    default: ['*ALL']
  fix_omit_list:
    description:
      - The list of PTFs that will be omitted.
      - The key of the dict should be the product ID of the fix that is omitted.
    type: list
    elements: str
    required: false
  delayed_option:
    description:
      - Controls whether the PTF is delayed apply or not
    choices: ['*YES', '*NO', '*IMMDLY']
    type: str
    default: '*NO'
  operation:
    description:
      - The operation for the fix, the options are as follows
      - load_and_apply will load the PTF and apply the PTF
      - apply_only will only apply the already-loaded PTF via APYPTF.
        Does not populate C(ptf_list) or C(ptf_not_on_system_list) in the result.
        The post-apply query is skipped entirely because with the default
        C(product_id=*ALL) and C(fix_list=[*ALL]) it would return every PTF on the
        system, producing a JSON response possibly too large for the SSH transport channel.
        If you need PTF status after applying, use a separate C(query) operation.
      - load_only will only load the PTF by LODPTF
      - remove will remove the PTF
      - query will return the specific PTF status. When neither C(product_id) nor
        C(fix_list) narrows the query (both are C(*ALL) or omitted), the query reads
        every row in C(QSYS2.PTF_INFO) and may produce a response too large for the
        SSH transport channel on systems with many PTFs. Supplying explicit PTF
        identifiers in C(fix_list) when using C(query) will avoid this issue.
    choices: ['load_and_apply', 'apply_only', 'load_only', 'remove', 'query']
    type: str
    default: 'load_and_apply'
  temp_or_perm:
    description:
      - Controls whether the PTF will be permanent applied or temporary applied.
    choices: ['*TEMP', '*PERM']
    type: 'str'
    default: '*TEMP'
  joblog:
    description:
      - The job log of the job executing the task will be returned even rc is zero if it is set to true.
    type: bool
    default: false
  become_user:
    description:
      - The name of the user profile that the IBM i task will run under.
      - Use this option to set a user with desired privileges to run the task.
    type: str
  become_user_password:
    description:
      - Use this option to set the password of the user specified in C(become_user).
    type: str
notes:
   - Ansible hosts file need to specify ansible_python_interpreter=/QOpenSys/pkgs/bin/python3(or python2)
   - For C(apply_only), C(ptf_list) and C(ptf_not_on_system_list) are always returned
     as empty lists. The post-apply C(QSYS2.PTF_INFO) query is unconditionally skipped
     to prevent a possible SSH channel buffer overflow when C(product_id) and C(fix_list) are
     both C(*ALL) (the defaults for that operation). Use a subsequent C(query) call if
     post-apply PTF status is required.
   - For C(query) with C(fix_list=['*ALL']) and no C(product_id) (or
     C(product_id='*ALL')), the module queries all rows in C(QSYS2.PTF_INFO) with no
     filter. On systems with many PTFs this can exceed the SSH channel buffer and cause
     a deserialization failure. Providing explicit PTF identifiers in C(fix_list)
     when using C(query) will avoid the issue.
seealso:
  - module: ibm.power_ibmi.ibmi_fix_imgclg

author:
    - Wang Yun (@airwangyun)
'''

EXAMPLES = r'''
- name: Remove a single PTF
  ibm.power_ibmi.ibmi_fix:
    product_id: '5770DBM'
    delayed_option: "*NO"
    temp_or_perm: "*PERM"
    operation: 'remove'
    fix_list:
      - "SI72223"
    become_user: "QSECOFR"
    become_user_password: "yourpassword"
- name: Install a single PTF
  ibm.power_ibmi.ibmi_fix:
    product_id: '5770DBM'
    save_file_object: 'QSI72223'
    save_file_lib: 'QGPL'
    delayed_option: "*NO"
    temp_or_perm: "*TEMP"
    operation: 'load_and_apply'
    fix_list:
      - "SI72223"
    become_user: "QSECOFR"
    become_user_password: "yourpassword"
- name: query ptf
  ibm.power_ibmi.ibmi_fix:
    operation: 'query'
    fix_list:
      - "SI72223"
      - "SI70819"
'''

RETURN = r'''
start:
    description: The task execution start time
    type: str
    sample: '2019-12-02 11:07:53.757435'
    returned: When rc is zero
end:
    description: The task execution end time
    type: str
    sample: '2019-12-02 11:07:54.064969'
    returned: When rc is zero
delta:
    description: The task execution delta time
    type: str
    sample: '0:00:00.307534'
    returned: When rc is zero
stdout:
    description: The task standard output
    type: str
    sample: 'CPC2102: Library TESTLIB created'
    returned: When error occurs.
stderr:
    description: The task standard error
    type: str
    sample: 'CPF2111:Library TESTLIB already exists'
    returned: When error occurs.
rc:
    description: The task return code (0 means success, non-zero means failure)
    type: int
    sample: 255
    returned: always
job_log:
    description: The job log of the job executes the task.
    returned: always
    type: list
    sample: [
        {
            "FROM_INSTRUCTION": "318F",
            "FROM_LIBRARY": "QSYS",
            "FROM_MODULE": "",
            "FROM_PROCEDURE": "",
            "FROM_PROGRAM": "QWTCHGJB",
            "FROM_USER": "CHANGLE",
            "MESSAGE_FILE": "QCPFMSG",
            "MESSAGE_ID": "CPD0912",
            "MESSAGE_LIBRARY": "QSYS",
            "MESSAGE_SECOND_LEVEL_TEXT": "Cause . . . . . :   This message is used by application programs as a general escape message.",
            "MESSAGE_SUBTYPE": "",
            "MESSAGE_TEXT": "Printer device PRT01 not found.",
            "MESSAGE_TIMESTAMP": "2020-05-20-21.41.40.845897",
            "MESSAGE_TYPE": "DIAGNOSTIC",
            "ORDINAL_POSITION": "5",
            "SEVERITY": "20",
            "TO_INSTRUCTION": "9369",
            "TO_LIBRARY": "QSYS",
            "TO_MODULE": "QSQSRVR",
            "TO_PROCEDURE": "QSQSRVR",
            "TO_PROGRAM": "QSQSRVR"
        }
    ]
stdout_lines:
    description: The task standard output split in lines
    type: list
    sample: [
        "CPC2102: Library TESTLIB created."
    ]
    returned: When error occurs.
stderr_lines:
    description: The task standard error split in lines
    type: list
    sample: [
        "CPF2111:Library TESTLIB already exists."
    ]
    returned: When error occurs.
ptf_not_on_system_list:
    description: The PTF identifiers requested but not found on the system.
                 Always an empty list for apply_only (post-apply query is skipped).
    type: list
    sample: [
        "MF98212"
    ]
    returned: When rc is zero. Always empty for apply_only.
ptf_list:
    description: >
        The PTF detail records returned by the post-operation QSYS2.PTF_INFO query.
        Populated for query, load_and_apply, load_only, and remove.
        Always an empty list for apply_only: the post-apply query is unconditionally
        skipped to prevent an SSH channel buffer overflow that may occur when product_id
        and fix_list are both *ALL (their defaults for that operation).
        Use a separate query operation if post-apply PTF status is needed.
    type: list
    sample: [
        {
            "PTF_ACTION_PENDING": "NO",
            "PTF_ACTION_REQUIRED": "NONE",
            "PTF_CREATION_TIMESTAMP": null,
            "PTF_IDENTIFIER": "SI70819",
            "PTF_IPL_ACTION": "NONE",
            "PTF_IPL_REQUIRED": "UNKNOWN",
            "PTF_LOADED_STATUS": "SUPERSEDED",
            "PTF_PRODUCT_ID": "5733SC1",
            "PTF_SAVE_FILE": "NO",
            "PTF_STATUS_TIMESTAMP": "2020-09-01T01:15:42",
            "PTF_TEMPORARY_APPLY_TIMESTAMP": null
        },
        {
            "PTF_ACTION_PENDING": "NO",
            "PTF_ACTION_REQUIRED": "NONE",
            "PTF_CREATION_TIMESTAMP": null,
            "PTF_IDENTIFIER": "SI72223",
            "PTF_IPL_ACTION": "NONE",
            "PTF_IPL_REQUIRED": "UNKNOWN",
            "PTF_LOADED_STATUS": "SUPERSEDED",
            "PTF_PRODUCT_ID": "5770DBM",
            "PTF_SAVE_FILE": "NO",
            "PTF_STATUS_TIMESTAMP": "2020-09-01T23:01:04",
            "PTF_TEMPORARY_APPLY_TIMESTAMP": null
        }
    ]
    returned: When rc is zero. Always empty for apply_only.
requisite_ptf_list:
    description: The PTF list contains the requisite PTFs of the PTF being applied.
    type: list
    sample: [
        {
            "ptf_id": "SI76012",
            "requisite": "SI76014"
        },
        {
            "ptf_id": "SI76012",
            "requisite": "SI76013"
        }
    ]
    returned: When use option apply_only.
load_fail_dict:
    description: The PTF list contains the PTFs which failed to be loaded and the reason.
                 When the PTF list to be loaded is *ALL, the result is empty.
    type: list
    sample: [
        {"SI73543": "OPTION_NOT_INSTALLED"}
    ]
    returned: When use option load_and_apply or load_only.
'''

HAS_ITOOLKIT = True

import datetime
from ansible.module_utils.basic import AnsibleModule
from ansible_collections.ibm.power_ibmi.plugins.module_utils.ibmi import db2i_tools
from ansible_collections.ibm.power_ibmi.plugins.module_utils.ibmi import ibmi_module as imodule

__ibmi_module_version__ = "3.6.0"

IBMi_COMMAND_RC_SUCCESS = 0
IBMi_COMMAND_RC_UNEXPECTED = 999
IBMi_COMMAND_RC_ERROR = 255
IBMi_COMMAND_RC_ITOOLKIT_NO_KEY_JOBLOG = 256
IBMi_COMMAND_RC_ITOOLKIT_NO_KEY_ERROR = 257
IBMi_JOB_STATUS_NOT_EXPECTED = 258


def itoolkit_run_command(ibmi_module, command):
    rc, out, err = ibmi_module.itoolkit_run_command(command)
    return rc, out, err


def remove_ptf(ibmi_module, module, product_id, ptf_selected_list, ptf_omit_list, temp_or_perm="*TEMP",
               delayed_option="*NO"):
    cl_rmv_ptf_map = {"LICPGM": product_id, "RMV": temp_or_perm, "SELECT": "", "OMIT": "", "DELAYED": delayed_option}

    if ptf_selected_list is not None:
        ptf_str_to_select = ' '.join(ptf_selected_list)
        cl_rmv_ptf_map["SELECT"] = ptf_str_to_select

    if ptf_omit_list is not None:
        ptf_str_to_omit = ' '.join(ptf_omit_list)
        cl_rmv_ptf_map["OMIT"] = ptf_str_to_omit

    cl_rmv_ptf = "QSYS/RMVPTF"
    for key, value in cl_rmv_ptf_map.items():
        cl_rmv_ptf = cl_rmv_ptf + " " + key + "(" + value + ") "

    module.log("Run CL Command: " + cl_rmv_ptf)

    rc, out, err = itoolkit_run_command(ibmi_module, cl_rmv_ptf)

    return rc, out, err


def install_ptf(ibmi_module, module, product_id, ptf_list_to_select, ptf_list_to_omit,
                device, save_file, delayed_option="*NO", temp_or_perm="*TEMP", load_ptf_only=False, apy_ptf_only=False):

    cl_load_ptf_map = {"LICPGM": product_id,
                       "DEV": "*SAVF",
                       "SELECT": "", "OMIT": "",
                       "SAVF": ""}

    cl_apply_ptf_map = {"LICPGM": product_id, "SELECT": "", "OMIT": "",
                        "APY": temp_or_perm, "DELAYED": delayed_option}

    if ptf_list_to_select is not None:
        ptf_str_to_select = ' '.join(ptf_list_to_select)
        cl_load_ptf_map["SELECT"] = ptf_str_to_select
        cl_apply_ptf_map["SELECT"] = ptf_str_to_select

    if ptf_list_to_omit is not None:
        ptf_str_to_omit = ' '.join(ptf_list_to_omit)
        cl_load_ptf_map["OMIT"] = ptf_str_to_omit
        cl_apply_ptf_map["OMIT"] = ptf_str_to_omit

    if device == "*SAVF":
        cl_load_ptf_map["SAVF"] = save_file

    cl_load_ptf = "QSYS/LODPTF"
    for key, value in cl_load_ptf_map.items():
        cl_load_ptf = cl_load_ptf + " " + key + "(" + value + ") "

    cl_apply_ptf = "QSYS/APYPTF"
    for key, value in cl_apply_ptf_map.items():
        cl_apply_ptf = cl_apply_ptf + " " + key + "(" + value + ") "

    if apy_ptf_only:
        pass
    else:
        module.log("Running CL: " + cl_load_ptf)
        rc, out, err = itoolkit_run_command(ibmi_module, cl_load_ptf)
        if rc > 0:
            return rc, out, err

    if load_ptf_only:
        pass
    else:
        module.log("Running CL: " + cl_apply_ptf)
        rc, out, err = itoolkit_run_command(ibmi_module, cl_apply_ptf)

    return rc, out, err


def return_fix_information(db_connection, product_id, ptf_list):
    if ptf_list is None:
        return None, "PTF list contains no PTF."

    # get the version and release info
    release_info, err = db2i_tools.get_ibmi_release(db_connection)

    if release_info["version_release"] < 7.3:
        ptf_temp_apply_time_label = "'NOT SUPPORT'"
    else:
        ptf_temp_apply_time_label = "PTF_TEMPORARY_APPLY_TIMESTAMP"

    str_ptf_list = "','".join(ptf_list)
    str_ptf_list = str_ptf_list.upper()
    sql = "SELECT PTF_PRODUCT_ID, PTF_IDENTIFIER, PTF_LOADED_STATUS, PTF_SAVE_FILE, PTF_IPL_ACTION," \
          " PTF_ACTION_PENDING, PTF_ACTION_REQUIRED, PTF_IPL_REQUIRED,  " \
          " PTF_STATUS_TIMESTAMP, PTF_CREATION_TIMESTAMP, " \
          " " + ptf_temp_apply_time_label + " FROM QSYS2.PTF_INFO " \
          " WHERE 1 = 1 "

    if (ptf_list is None) or ([x.upper() for x in ptf_list] == ["*ALL"]):
        where_ptf_list = ""
    else:
        where_ptf_list = " AND UPPER(PTF_IDENTIFIER) IN ('" + str_ptf_list + "')"

    if (product_id is None) or (product_id.upper() == "*ALL"):
        where_product_id = ""
    else:
        where_product_id = " AND UPPER(PTF_PRODUCT_ID) = UPPER('" + product_id + "') "

    sql = sql + where_ptf_list + where_product_id
    out_result_set, err = db2i_tools.db2_sql_query(db_connection, sql)

    out = []
    not_on_system = []
    on_system = []
    if out_result_set is not None:
        for result in out_result_set:
            result_map = {"PTF_PRODUCT_ID": result[0], "PTF_IDENTIFIER": result[1],
                          "PTF_LOADED_STATUS": result[2], "PTF_SAVE_FILE": result[3],
                          "PTF_IPL_ACTION": result[4], "PTF_ACTION_PENDING": result[5],
                          "PTF_ACTION_REQUIRED": result[6], "PTF_IPL_REQUIRED": result[7],
                          "PTF_STATUS_TIMESTAMP": str(result[8]) if result[8] is not None else None,
                          "PTF_CREATION_TIMESTAMP": str(result[9]) if result[9] is not None else None,
                          "PTF_TEMPORARY_APPLY_TIMESTAMP": str(result[10]) if result[10] is not None else None
                          }
            on_system.append(result[1])
            out.append(result_map)
    not_on_system = list(set(ptf_list) ^ set(on_system))
    return out, err, not_on_system


def main():
    module = AnsibleModule(
        argument_spec=dict(
            product_id=dict(type='str'),
            fix_list=dict(type='list', elements='str', default=['*ALL']),
            fix_omit_list=dict(type='list', elements='str'),
            save_file_object=dict(type='str'),
            save_file_lib=dict(type='str', default='QGPL'),
            delayed_option=dict(type='str', default='*NO', choices=['*YES', '*NO', '*IMMDLY']),
            temp_or_perm=dict(type='str', default='*TEMP', choices=['*TEMP', '*PERM']),
            joblog=dict(type='bool', default=False),
            operation=dict(type='str', default='load_and_apply', choices=['load_and_apply',
                                                                          'load_only', 'apply_only',
                                                                          'remove',
                                                                          'query']),
            become_user=dict(type='str'),
            become_user_password=dict(type='str', no_log=True),
        ),
        required_if=[
            ["operation", "apply_only", ["product_id"]],
            ["operation", "remove", ["product_id"]],
            ["operation", "load_and_apply", ["product_id", "save_file_object"]],
            ["operation", "load_only", ["product_id", "save_file_object"]]
        ],
        supports_check_mode=True,
    )

    product_id = module.params['product_id']
    ptf_list_to_select = module.params['fix_list']
    ptf_list_to_omit = module.params['fix_omit_list']
    save_file_object = module.params['save_file_object']
    save_file_lib = module.params['save_file_lib']
    delayed_option = module.params['delayed_option']
    temp_or_perm = module.params['temp_or_perm']
    operation = module.params['operation']
    joblog = module.params['joblog']
    become_user = module.params['become_user']
    become_user_password = module.params['become_user_password']

    if operation in ['load_and_apply', 'load_only', 'remove']:
        if product_id == '*ALL':
            module.fail_json(msg="product_id cannot be *ALL when operation is remove, load_and_apply and load_only.")

    startd = datetime.datetime.now()
    out = ''
    err = ''
    ibmi_module = imodule.IBMiModule(become_user_name=become_user,
                                     become_user_password=become_user_password)

    db_conn = ibmi_module.get_connection()
    if db_conn is None:
        conn_err = getattr(ibmi_module, 'conn_error', None)
        module.fail_json(msg='No database connection available'
                         + (': ' + conn_err if conn_err else ''))

    if operation in ['load_and_apply', 'load_only', 'apply_only']:
        operation_bool_map = {'load_and_apply': [False, False], 'load_only': [True, False], 'apply_only': [False, True]}
        # install single or a list of PTFs

        savf_obj = "" if operation == 'apply_only' else (save_file_lib + "/" + save_file_object)

        rc, out, err = install_ptf(ibmi_module, module, product_id, ptf_list_to_select,
                                   ptf_list_to_omit, "*SAVF", savf_obj, delayed_option, temp_or_perm,
                                   operation_bool_map[operation][0], operation_bool_map[operation][1])

    elif operation in ['remove']:
        rc, out, err = remove_ptf(ibmi_module, module, product_id, ptf_list_to_select, ptf_list_to_omit,
                                  temp_or_perm=temp_or_perm, delayed_option=delayed_option)

    # return the status of the ptf
    # For apply_only, skip the post-operation query entirely: with product_id="*ALL" and the
    # default fix_list=["*ALL"], return_fix_information queries every PTF on the system, which
    # produces a JSON response too large for the SSH channel on systems with many PTFs.
    # apply_only callers (apply_all_loaded_ptfs role) do not use ptf_list in the result.
    if operation == 'apply_only':
        ptf_list = []
        query_err = None
        ptf_not_on_system = []
    elif ptf_list_to_select is not None:
        ptf_list, query_err, ptf_not_on_system = return_fix_information(db_conn, product_id, ptf_list_to_select)
    else:
        module.fail_json(msg="PTF list contains no PTF.")

    if operation == "query":
        if query_err is not None:
            rc = IBMi_COMMAND_RC_ERROR
            err = query_err
        else:
            rc = IBMi_COMMAND_RC_SUCCESS

    requisite_ptf_list = []
    load_fail_dict = []
    if joblog or (rc != IBMi_COMMAND_RC_SUCCESS):
        # get message_token for 'apply_only'
        if operation == 'apply_only':
            job_log = ibmi_module.itoolkit_get_job_log_NLS(startd)
            # if message CPF3632 or CPD35B1, construct requisite_ptf_list dict
            for joblog_var in job_log:
                if joblog_var.get('MESSAGE_ID') in ['CPF3632', 'CPD35B1']:
                    message_token = joblog_var.get('MESSAGE_TOKENS')
                    requisite_ptf = {"ptf_id": message_token[21:28],
                                     "requiste": message_token[7:14]
                                     }
                    requisite_ptf_list.append(requisite_ptf)
        elif (operation == 'load_only' or operation == 'load_and_apply') and ptf_list_to_select[0] != '*ALL':
            job_log = ibmi_module.itoolkit_get_job_log_NLS(startd)
            for joblog_var in job_log:
                if joblog_var.get('MESSAGE_ID') in ['CPF3606']:
                    load_fail = {ptf_list_to_select[0]: "PRODUCT_NOT_INSTALLED"}
                    load_fail_dict.append(load_fail)
                if joblog_var.get('MESSAGE_ID') in ['CPF3616']:
                    load_fail = {ptf_list_to_select[0]: "OPTION_NOT_INSTALLED"}
                    load_fail_dict.append(load_fail)
                if joblog_var.get('MESSAGE_ID') in ['CPF3619']:
                    load_fail = {ptf_list_to_select[0]: "RELEASE_NOT_MATCH"}
                    load_fail_dict.append(load_fail)
        else:
            job_log = ibmi_module.itoolkit_get_job_log(startd)
    else:
        job_log = []

    endd = datetime.datetime.now()
    delta = endd - startd

    if rc > 0:
        if operation == 'apply_only':
            result_failed = dict(
                start=str(startd),
                end=str(endd),
                delta=str(delta),
                stdout=out,
                stderr=err,
                rc=rc,
                job_log=job_log,
                requisite_ptf_list=requisite_ptf_list,
                # changed=True,
            )
        elif operation == 'load_only' or operation == 'load_and_apply':
            result_failed = dict(
                start=str(startd),
                end=str(endd),
                delta=str(delta),
                stdout=out,
                stderr=err,
                rc=rc,
                job_log=job_log,
                load_fail_dict=load_fail_dict,
                # changed=True,
            )
        else:
            result_failed = dict(
                start=str(startd),
                end=str(endd),
                delta=str(delta),
                stdout=out,
                stderr=err,
                rc=rc,
                job_log=job_log,
            )

        module.fail_json(msg='non-zero return code', **result_failed)
    else:
        result_success = dict(
            start=str(startd),
            end=str(endd),
            delta=str(delta),
            ptf_list=ptf_list,
            ptf_not_on_system_list=ptf_not_on_system,
            rc=rc,
            job_log=job_log,
            # changed=True,
        )
        module.exit_json(**result_success)


if __name__ == '__main__':
    main()
