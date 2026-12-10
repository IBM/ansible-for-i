#!/usr/bin/python
# -*- coding: utf-8 -*-

# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
# Author, Chang Le <changle@cn.ibm.com>


from __future__ import absolute_import, division, print_function

__metaclass__ = type

ANSIBLE_METADATA = {'metadata_version': '1.1',
                    'status': ['preview'],
                    'supported_by': 'community'}

DOCUMENTATION = r'''
---
module: ibmi_user_and_group
short_description: Create, change or display a user(or group) profile
version_added: '1.0.0'
description:
  - The C(ibmi_user_and_group) module can do the user(or group) profile management(create, change, delete and display).
  - A user profile contain a user's passwords, the list of special authorities assigned to a user, and the objects the user owns.
  - A group profile is a special type of user profile that provides the same authority to a group of users.
  - You create group profiles in the same way that you create individual profiles.
  - The system recognizes a group profile when you add the first member to it.
  - At that point, the system sets information in the profile indicating that it is a group profile.
options:
  operation:
    description:
      - The user or group profile operation.
      - Operation create to create user(group) profile.
      - Operation change to change user(group) profile.
      - Operation display to display user(group) profile information.
      - Operation display_group_menbers to display the members of a group profile.
    choices: ['create', 'change', 'delete', 'display', 'display_group_members']
    type: str
    required: yes
  user:
    description:
      - Specifies the user profile to be operated. A numeric user profile can be specified.
      - If the user profile begins with a numeric, it must be prefixed with a Q.
      - If you want to create, display, display group members of a group, this parameter is the group profile name.
    type: str
    required: yes
  password:
    description:
      - Specifies the password that allows the user to sign on the system.
      - If not specify, operation create will use the user name as the password, operation change will not change the password.
      - The password is passed to the system enclosed in single quotes, so it may contain special characters such as C(!) and its case is preserved.
        Previously it was not quoted, which caused passwords with special characters to be rejected and, depending on the
        system password level, caused the password to be folded to upper case.
      - The values C(*USRPRF), C(*NONE) and C(*SAME) are keywords and are not quoted.
      - Valid only for operation create and change.
    type: str
    default: '*SAME'
  expire:
    description:
      - Specifies whether the password for this user is set to expired.
      - If the password is set to expired, the user is required to change the password to sign on the system.
      - If not specify, C(*NO) will be used for operation create, C(*SAME) will be used for operation change.
      - Valid only for operation create and change.
    type: str
    choices: ['*NO', '*YES', '*SAME']
    default: '*SAME'
  status:
    description:
      - Specifies the status of the user profile.
      - If not specify, C(*ENABLED) will be used for operation create, C(*SAME) will be used for operation change.
      - Valid only for operation create and change.
    type: str
    choices: ['*ENABLED', '*DISABLED', '*SAME']
    default: '*SAME'
  user_class:
    description:
      - Specifies the type of user associated with this user profile, security officer, security administrator, programmer, system operator, or user.
      - If not specify, C(*USER) will be used for operation create, C(*SAME) will be used for operation change.
      - Valid only for operation create and change.
    type: str
    choices: ['*USER', '*SYSOPR', '*PGMR','*SECADM', '*SECOFR', '*SAME']
    default: '*SAME'
  special_authority:
    description:
      - Specifies the special authorities given to a user.
      - If not specify, C(*USRCLS) will be used for operation create, C(*SAME) will be used for operation change.
      - Valid only for operation create and change.
    type: list
    elements: str
    choices: ['*USRCLS', '*NONE', '*SAME',
        '*ALLOBJ', '*AUDIT', '*JOBCTL', '*SAVSYS', '*IOSYSCFG', '*SECADM', '*SERVICE', '*SPLCTL']
    default: ['*SAME']
  user_group:
    description:
      - Specifies the user's group profile name whose authority is used if no specific authority is given for the user.
      - If not specify, operation create is to create an individual user, or else, the new created user will be a member of the group.
      - If not specify, operation change does nothing on the user, or else, the new changed user will be added as a member of the group.
      - Valid only for operation create and change.
    type: str
    default: '*SAME'
  owner:
    description:
      - Specifies the user that is to be the owner of objects created by this user.
      - If not specify, C(*USRPRF) will be used for operation create, C(*SAME) will be used for operation change.
      - Valid only for operation create and change.
    type: str
    choices: ['*USRPRF', '*GRPPRF', '*SAME']
    default: '*SAME'
  text:
    description:
      - Specifies the text that briefly describes the user or group profile.
      - If not specify, 'Create by Ansible' will be used for operation create, C(*SAME) will be used for operation change.
      - Valid only for operation create and change.
    type: str
    default: '*SAME'
  parameters:
    description:
      - The parameters that CRTUSRPRF or CHGUSRPRF or DLTUSRPRF command will take.
      - Other than options above, all other parameters need to be specified here.
      - The default values of parameters for CRTUSRPRF or CHGUSRPRF or DLTUSRPRF will be taken if not specified.
      - Supported parameters contain
        ASTLVL, CURLIB, INLPGM, INLMNU, LMTCPB, TEXT, SPCENV, DSPSGNINF, PWDEXPITV, PWDCHGBLK, LCLPWDMGT, LMTDEVSSN, KBDBUF, MAXSTGLRG, MAXSTG, PTYLMT,
        GRPAUT, GRPAUTTYP, SUPGRPPRF, ACGCDE, DOCPWD, MSGQ, DLVRY, SEV, PRTDEV, OUTQ, ATNPGM, SRTSEQ, LANGID, CNTRYID, CCSID, CHRIDCTL, SETJOBATR,
        LOCALE, USROPT, UID, GID, HOMEDIR, EIMASSOC, USREXPDATE, USREXPITV, AUT, JOBD when the operation is create or change
        Or OWNOBJOPT, PGPOPT, EIMASSOC when the operation is delete.
      - Refer to https://www.ibm.com/support/knowledgecenter/ssw_ibm_i_74/cl/crtusrprf.htm.
        and https://www.ibm.com/support/knowledgecenter/ssw_ibm_i_74/cl/dltusrprf.htm for detail.
    type: str
    default: ' '
  joblog:
    description:
      - If set to C(true), output the available job log even the rc is 0(success).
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

seealso:
  - module: ibm.power_ibmi.ibmi_cl_command

author:
  - Chang Le(@changlexc)
'''

EXAMPLES = r'''
- name: create user profile
  ibm.power_ibmi.ibmi_user_and_group:
    operation: 'create'
    user: 'changle'

- name: create user profile with become user
  ibm.power_ibmi.ibmi_user_and_group:
    operation: 'create'
    user: 'changle'
    become_user: 'USER1'
    become_user_password: 'yourpassword'

- name: display user profile
  ibm.power_ibmi.ibmi_user_and_group:
    operation: 'display'
    user: 'changle'

- name: display group members
  ibm.power_ibmi.ibmi_user_and_group:
    operation: 'display_group_members'
    user: 'group1'
'''

RETURN = r'''
stdout:
    description: The standard output.
    returned: when rc as 0(success) and the operation is not display or display_group_members
    type: str
    sample: "CPC2205: User profile CHANGLE changed."
stderr:
    description: The standard error
    returned: when rc as no-zero(failure)
    type: str
    sample: 'CPF22CF: User profile not allowed to be a group profile'
rc:
    description: The return code (0 means success, non-zero means failure)
    returned: always
    type: int
    sample: 255
stdout_lines:
    description: The command standard output split in lines.
    returned: when rc as 0(success) and the operation is not display or display_group_members
    type: list
    sample: [
        "CPC2205: User profile CHANGLE changed."
    ]
stderr_lines:
    description: The command standard error split in lines.
    returned: when rc as no-zero(failure)
    type: list
    sample: [
        "CPF2204: User profile CHANGL1 not found."
    ]
result_set:
    description: The result set of user information or group members.
    returned: When rc as 0(success) and operation is display or display_group_members
    type: list
    sample: [
        {
            "GROUP_PROFILE_NAME": "GROUP1",
            "USER_PROFILE_NAME": "USERG1",
            "USER_TEXT": ""
        },
        {
            "GROUP_PROFILE_NAME": "GROUP1",
            "USER_PROFILE_NAME": "USER2G1",
            "USER_TEXT": ""
        }
    ]
job_log:
    description: The IBM i job log of the task executed.
    type: list
    sample: [{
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
        }]
    returned: always
'''

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.ibm.power_ibmi.plugins.module_utils.ibmi import ibmi_util
from ansible_collections.ibm.power_ibmi.plugins.module_utils.ibmi import ibmi_module as imodule

__ibmi_module_version__ = "3.6.0"

# Placeholder for the password while the command is assembled and its whitespace collapsed,
# so that whitespace inside a password is never altered.
PASSWORD_PLACEHOLDER = '@@PASSWORD@@'
# Password special values that are keywords and must not be quoted.
PASSWORD_SPECIAL_VALUES = ('*USRPRF', '*NONE', '*SAME')


def cl_password(password):
    '''Return the password as it must appear in the CL command.

    Special values (*USRPRF, *NONE, *SAME) are keywords and are returned as is, as is an
    empty value. Anything else is enclosed in single quotes, with embedded single quotes
    doubled, so characters such as ! are accepted and the case of the password is preserved.
    '''
    if password == '' or password.strip().upper() in PASSWORD_SPECIAL_VALUES:
        return password
    return "'" + password.replace("'", "''") + "'"


def main():
    module = AnsibleModule(
        argument_spec=dict(
            operation=dict(type='str',
                           choices=['create', 'change', 'display', 'delete', 'display_group_members'],
                           required=True),
            user=dict(type='str', required=True),
            password=dict(type='str', default='*SAME', no_log=True),
            expire=dict(type='str', choices=['*YES', '*NO', '*SAME'], default='*SAME'),
            status=dict(type='str', choices=['*ENABLED', '*DISABLED', '*SAME'], default='*SAME'),
            user_class=dict(type='str', choices=['*USER', '*SYSOPR', '*PGMR', '*SECADM', '*SECOFR', '*SAME'], default='*SAME'),
            special_authority=dict(type='list',
                                   choices=['*USRCLS', '*NONE', '*SAME',
                                            '*ALLOBJ', '*AUDIT', '*JOBCTL', '*SAVSYS', '*IOSYSCFG', '*SECADM', '*SERVICE', '*SPLCTL'],
                                   default=['*SAME'],
                                   elements='str'),
            user_group=dict(type='str', default='*SAME'),
            owner=dict(type='str', choices=['*USRPRF', '*GRPPRF', '*SAME'], default='*SAME'),
            text=dict(type='str', default='*SAME'),
            parameters=dict(type='str', default=' '),
            joblog=dict(type='bool', default=False),
            become_user=dict(type='str'),
            become_user_password=dict(type='str', no_log=True),
        ),
        supports_check_mode=True,
    )

    ibmi_util.log_info("version: " + __ibmi_module_version__, module._name)

    operation = module.params['operation'].strip()
    user = module.params['user'].strip().upper()
    if len(user) > 10:
        module.fail_json(rc=ibmi_util.IBMi_PARAM_NOT_VALID, msg="Value of user exceeds 10 characters")
    password = module.params['password']
    expire = module.params['expire'].strip().upper()
    status = module.params['status'].strip().upper()
    user_class = module.params['user_class'].strip().upper()
    special_authority = module.params['special_authority']
    special_authority = [item.strip().upper() for item in special_authority]
    user_group = module.params['user_group'].strip().upper()
    if len(user_group) > 10:
        module.fail_json(rc=ibmi_util.IBMi_PARAM_NOT_VALID, msg="Value of user_group exceeds 10 characters")
    owner = module.params['owner'].strip().upper()
    text = module.params['text'].strip().upper()
    parameters = module.params['parameters'].strip().upper()
    joblog = module.params['joblog']
    become_user = module.params['become_user']
    become_user_password = module.params['become_user_password']

    # Idempotent case: note when the operation was already performed, e.g, a delete operation on a user profile that doesn't exist.
    operation_done = False

    # handle value for special_authority
    if isinstance(special_authority, list) and len(special_authority) > 1:
        single_value = ['*USRCLS', '*NONE', '*SAME']
        for item in single_value:
            if item in special_authority:
                module.fail_json(rc=ibmi_util.IBMi_PARAM_NOT_VALID,
                                 msg=f"{item} must be only value for parameter special_authority")

    # handle parameter special_authority
    authorities = ''
    for item in special_authority:
        authorities = authorities + ' ' + item
    authorities = authorities.strip().upper()

    try:
        ibmi_module = imodule.IBMiModule(
            become_user_name=become_user, become_user_password=become_user_password)
    except Exception as inst:
        message = f'Exception occurred: {inst}'
        module.fail_json(rc=999, msg=message)

    # Check to see if the user exists
    chkobj_cmd = f'QSYS/CHKOBJ OBJ(QSYS/{user}) OBJTYPE(*USRPRF)'
    ibmi_util.log_info("Command to run: " + chkobj_cmd, module._name)
    rc, out, err, job_log = ibmi_module.itoolkit_run_command_once(chkobj_cmd)
    if rc != 0:
        user_exist = False
    else:
        user_exist = True

    # If the user exists, then a create operation is executed as a change operation for idempotency (instead of returning an error).
    if (operation == 'create') and user_exist:
        ibmi_util.log_info("A create operation on an existing user profile is executed as a change operation for idempotency" , module._name)
        operation = 'change'

    # convert default value for operation create
    if operation == 'create':
        if password == '' or password.strip().upper() == '*SAME':
            password = '*USRPRF'
        if expire == '' or expire == '*SAME':
            expire = '*NO'
        if status == '' or status == '*SAME':
            status = '*ENABLED'
        if user_class == '' or user_class == '*SAME':
            user_class = '*USER'
        if authorities == '' or authorities == '*SAME':
            authorities = '*USRCLS'
        if user_group == '' or user_group == '*SAME':
            user_group = '*NONE'
        if owner == '' or owner == '*SAME':
            owner = '*USRPRF'
        if text == '' or text == '*SAME':
            text = 'Create by Ansible'

    # Check to see if the group exists
    chkobj_cmd = f'QSYS/CHKOBJ OBJ(QSYS/{user_group}) OBJTYPE(*USRPRF)'
    ibmi_util.log_info("Command to run: " + chkobj_cmd, module._name)
    rc, out, err, job_log = ibmi_module.itoolkit_run_command_once(chkobj_cmd)
    if rc != 0:
        group_exist = False
    else:
        group_exist = True

    if operation == 'create':
        if user_exist:
            # Case should not occur because treating as a change operation
            module.fail_json(rc=256, msg=f"Unexpected case where user profile {user} already exists")
        if (user_group != '*NONE') and (not group_exist):
            module.fail_json(rc=256, msg=f"Group profile {user_group} not found")

        command = f"QSYS/CRTUSRPRF USRPRF({user}) PASSWORD({PASSWORD_PLACEHOLDER}) PWDEXP({expire}) STATUS({status})\
            USRCLS({user_class}) SPCAUT({authorities}) GRPPRF({user_group}) OWNER({owner}) TEXT('{text}') {parameters}"

    elif operation == 'change':
        if not user_exist:
            module.fail_json(rc=256, msg=f"User profile {user} not found")
        if (user_group != '*NONE') and (user_group != '*SAME') and (not group_exist):
            module.fail_json(rc=256, msg=f"Group profile {user_group} not found")

        command = f"QSYS/CHGUSRPRF USRPRF({user}) PASSWORD({PASSWORD_PLACEHOLDER}) PWDEXP({expire}) STATUS({status})\
            USRCLS({user_class}) SPCAUT({authorities}) GRPPRF({user_group}) OWNER({owner}) TEXT('{text}') {parameters}"

    elif operation == 'delete':
        command = f'QSYS/DLTUSRPRF USRPRF({user}) {parameters}'
        # Idempotency case if user profile does not exist
        if not user_exist:
            operation_done = True

    elif operation == 'display':
        if not user_exist:
            module.fail_json(rc=256, msg=f"User {user} not found")
        command = f"SELECT * FROM QSYS2.USER_INFO WHERE AUTHORIZATION_NAME = '{user}'"

    else:
        # operation == 'display_group_members'
        if not user_exist:
            module.fail_json(rc=256, msg=f"Group profile {user} not found")
        command = f"SELECT * FROM QSYS2.GROUP_PROFILE_ENTRIES WHERE GROUP_PROFILE_NAME = '{user}'"

    if operation == 'display' or operation == 'display_group_members':
        rc, out, err, job_log = ibmi_module.itoolkit_run_sql_once(command)
    else:
        command = ' '.join(command.split())  # keep only one space between adjacent strings
        # Insert the quoted password after the whitespace collapse (first occurrence is the PASSWORD parameter).
        command = command.replace(PASSWORD_PLACEHOLDER, cl_password(password), 1)
        if operation_done:
            rc = 0
        else:
            # The toolkit runs a command containing '?' through REXX (for return values), which breaks
            # a password containing '?'. Force the plain command path for those commands only.
            iopt = {'exec': 'cmd'} if '?' in command else None
            rc, out, err, job_log = ibmi_module.itoolkit_run_command_once(command, iopt)

    if operation == 'display' or operation == 'display_group_members':
        if rc:
            result_failed = dict(
                stdout=out,
                stderr=err,
                command=command,
                job_log=job_log,
                rc=rc,
            )
            message = f'non-zero return code:{rc}'
            module.fail_json(msg=message, **result_failed)
        else:
            result_success = dict(
                result_set=out,
                command=command,
                job_log=job_log,
                rc=rc,
            )
            if not joblog:
                empty_list = []
                result_success.update({'job_log': empty_list})
            module.exit_json(**result_success)
    else:
        if rc:
            result_failed = dict(
                command=command,
                stderr=err,
                job_log=job_log,
                rc=rc,
            )
            message = f'non-zero return code:{rc}'
            module.fail_json(msg=message, **result_failed)
        else:
            if operation_done:
                result_success = dict(
                    command=command,
                    stdout='',
                    rc=rc,
                    job_log='',
                    changed=False,
                )
            else:
                result_success = dict(
                    command=command,
                    stdout=out,
                    rc=rc,
                    job_log=job_log,
                    changed=True,
                )
            if not joblog:
                empty_list = []
                result_success.update({'job_log': empty_list})
            module.exit_json(**result_success)


if __name__ == '__main__':
    main()
