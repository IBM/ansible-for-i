from __future__ import (absolute_import, division, print_function)
__metaclass__ = type


import datetime
import binascii
import sys
from decimal import Decimal

HAS_ITOOLKIT = True
HAS_PYODBC = True
HAS_DIRECT_TRANSPORT = False

try:
    from itoolkit import iToolKit
    from itoolkit import iSqlFree
    from itoolkit import iSqlQuery
    from itoolkit import iCmd
    from itoolkit import iCmd5250
    from itoolkit import iPgm
    from itoolkit import iData
    from itoolkit import iDS
    from itoolkit.transport import DatabaseTransport as BaseDatabaseTransport
    from itoolkit.transport import DirectTransport

    class DatabaseTransport(BaseDatabaseTransport):
        def _close(self):
            """Don't close connection, we'll manage it ourselves"""
            pass

    HAS_DIRECT_TRANSPORT = True

except ImportError:
    HAS_ITOOLKIT = False

try:
    import pyodbc
    HAS_PYODBC = True
except ImportError:
    HAS_PYODBC = False

# Map pyodbc SQL type constants to match prior ibm_db_dbi behavior
# pyodbc uses different type constants, so we create compatibility mappings
if HAS_PYODBC:
    # String types
    STRING = str
    TEXT = str
    XML = str
    BINARY = bytes
    # Numeric types
    NUMBER = int
    FLOAT = float
    DECIMAL = float
    # Date/Time types
    DATE = str
    TIME = str
    DATETIME = str

from ansible_collections.ibm.power_ibmi.plugins.module_utils.ibmi import ibmi_util


class IBMiLogon(object):
    def __init__(self, conn, name, pwd):
        self.name = name
        self.pwd = pwd
        self.conn = conn
        self.handle = None

    def __del__(self):
        if self.handle and self.conn:
            # self.release_profile_handle(self.conn, self.handle)
            pass

    def get_handle(self):
        return self.handle

    def qsygetph(self):
        special_value = False
        if self.pwd in ['*NOPWD', '*NOPWDCHK', '*NOPWDSTS']:
            self.pwd = ibmi_util.fmtTo10(self.pwd)
            special_value = True

        len_of_password = len(self.pwd)
        # Chang Le: the user name should be converted to upper case
        input_user = self.name.ljust(10).upper()
        input_password_len = str(len_of_password) + 'A'

        itransport = DatabaseTransport(self.conn)
        itool = iToolKit()
        if not special_value:
            itool.add(
                iPgm('qsygetph', 'qsygetph')
                .addParm(iData('userId', '10A', input_user))
                .addParm(iData('pwd', input_password_len, self.pwd))
                .addParm(iData('handle', '12A', '', {'hex': 'on'}))
                .addParm(
                    iDS('ERRC0100_t', {'len': 'errlen'})
                    .addData(iData('errRet', '10i0', ''))
                    .addData(iData('errAvl', '10i0', ''))
                    .addData(iData('errExp', '7A', '', {'setlen': 'errlen'}))
                    .addData(iData('errRsv', '1A', ''))
                )
                .addParm(iData('len', '10i0', str(len_of_password)))
                .addParm(iData('ccsid', '10i0', '37'))
            )
        else:
            itool.add(
                iPgm('qsygetph', 'qsygetph')
                .addParm(iData('userId', '10A', input_user))
                .addParm(iData('pwd', '10A', self.pwd))
                .addParm(iData('handle', '12A', '', {'hex': 'on'}))
                .addParm(
                    iDS('ERRC0100_t', {'len': 'errlen'})
                    .addData(iData('errRet', '10i0', ''))
                    .addData(iData('errAvl', '10i0', ''))
                    .addData(iData('errExp', '7A', '', {'setlen': 'errlen'}))
                    .addData(iData('errRsv', '1A', ''))
                )
            )
        itool.call(itransport)
        qsygetph = itool.dict_out('qsygetph')
        if 'success' in qsygetph:
            return qsygetph['handle']
        else:
            return None

    def qwtsetp(self):
        itransport = DatabaseTransport(self.conn)
        itool = iToolKit()
        itool.add(
            iPgm('qwtsetp', 'QWTSETP')
            .addParm(iData('handle', '12A', self.handle, {'hex': 'on'}))
            .addParm(
                iDS('ERRC0100_t', {'len': 'errlen'})
                .addData(iData('errRet', '10i0', ''))
                .addData(iData('errAvl', '10i0', ''))
                .addData(iData('errExp', '7A', '', {'setlen': 'errlen'}))
                .addData(iData('errRsv', '1A', ''))
            )
        )
        itool.call(itransport)
        qwtsetp = itool.dict_out('qwtsetp')
        ibmi_util.log_info(str(qwtsetp), 'qwtsetp')
        if 'success' in qwtsetp:
            return True
        else:
            return False

    def switch(self):
        self.handle = self.qsygetph()
        if self.handle:
            return self.qwtsetp()
        else:
            return False

    def release_profile_handle(self):
        if not self.handle:
            return True
        itransport = DatabaseTransport(self.conn)
        itool = iToolKit()
        itool.add(
            iPgm('qsyrlsph', 'QSYRLSPH')
            .addParm(iData('handle', '12A', self.handle, {'hex': 'on'}))
            .addParm(
                iDS('ERRC0100_t', {'len': 'errlen'})
                .addData(iData('errRet', '10i0', ''))
                .addData(iData('errAvl', '10i0', ''))
                .addData(iData('errExp', '7A', '', {'setlen': 'errlen'}))
                .addData(iData('errRsv', '1A', ''))
            )
        )
        itool.call(itransport)
        qsyrlsph = itool.dict_out('qsyrlsph')
        ibmi_util.log_info(str(qsyrlsph), 'qsyrlsph')
        if 'success' in qsyrlsph:
            return True
        else:
            return False


class IBMiModule(object):
    def __init__(self, db_name=ibmi_util.SYSBAS, become_user_name=None, become_user_password=None):
        self.ibmi_logon = None
        self.conn = None
        self.conn_error = None
        self.direct_transport = None
        self.db_name = db_name
        self.startd = datetime.datetime.now()

        if not HAS_ITOOLKIT:
            raise ImportError("itoolkit package is required.")
        if not HAS_PYODBC:
            raise ImportError("pyodbc package is required.")
        re_raise = False  # workaround to pass the raise-missing-from pylint issue
        exp_msg = ''
        try:
            ssh_client, ssh_connection, user, login = ibmi_util.get_ssh_client_and_user_info()
            ibmi_util.log_info(
                f"ssh client: {ssh_client}, ssh connection: {ssh_connection}, login name: {user}, user: {login}")
            # Build the connection string using the default local DSN.
            # For IASP, Database= sets the ASP context for SQL queries at connect time
            # (before the SQL thread is active); it does not affect CL command execution.
            conn_str = "DSN=*LOCAL;CCSID=1208;"
            if db_name != ibmi_util.SYSBAS:
                conn_str = f"DSN=*LOCAL;CCSID=1208;Database={db_name};"
            self.conn = pyodbc.connect(conn_str)
            job_name_info = self.get_current_job_name()
            ibmi_util.log_info(
                f"Job of the connection to execute the task: {job_name_info}", "Connection Initialization")
        except Exception as inst:
            ibmi_util.log_info("Exception occured during IBMiModule _init_: " + str(inst))
            self.close_db_connection()
            # Fall back to DirectTransport when pyodbc.connect() fails, so that CL
            # commands still work when the *DATABASE host server is unavailable.
            # - For *SYSBAS: runs CL commands with no ASP group (normal *SYSBAS context).
            # - For IASP: runs CL commands with SETASPGRP prepended in the same call,
            #   providing the same IASP context as Database= would have given.
            # become_user always requires DatabaseTransport (QSYGETPH/QWTSETP), so that
            # case still raises regardless of db_name.
            if (not become_user_name
                    and HAS_DIRECT_TRANSPORT):
                self.direct_transport = DirectTransport()
                self.conn_error = str(inst)
                ibmi_util.log_info(
                    "pyodbc connect failed; using DirectTransport fallback: " + str(inst))
            else:
                re_raise = True
                exp_msg = f"Fail to connect to database {db_name}: {inst}."
                if db_name != ibmi_util.SYSBAS:
                    exp_msg = exp_msg + f" Check if IASP {db_name} is exist and varied on."
                else:
                    if 'CWBNL0203' in str(inst):
                        # CWBNL0203 means the IBM i Access ODBC Driver could not load its
                        # message library. A stale or corrupted QZDASOINIT prestart job in
                        # the *DATABASE host server pool may be the cause — for example
                        # after a failed NLS initialisation or a stuck resource.
                        # Recycling the prestart jobs may resolve it:
                        #   ENDPJ SBS(QSERVER) PGM(QSYS/QZDASOINIT) OPTION(*IMMED)
                        # or restart the host server:
                        #   ENDHOSTSVR SERVER(*DATABASE)
                        #   STRHOSTSVR SERVER(*DATABASE)
                        exp_msg = exp_msg + \
                            " CWBNL0203 indicates the IBM i Access ODBC Driver message library" \
                            " could not be loaded. A stale or corrupted QZDASOINIT prestart" \
                            " job in the *DATABASE host server pool may be the cause." \
                            " To resolve: end the prestart jobs with" \
                            " 'ENDPJ SBS(QSERVER) PGM(QSYS/QZDASOINIT) OPTION(*IMMED)'" \
                            " or restart the host server with" \
                            " 'ENDHOSTSVR SERVER(*DATABASE)' then 'STRHOSTSVR SERVER(*DATABASE)'."
                    else:
                        exp_msg = exp_msg + \
                            " Possible reasons and solutions are:" \
                            " 1. The *DATABASE host server is unavailable. Start up with:" \
                            " 'STRHOSTSVR SERVER(*DATABASE)'" \
                            " 2. If the *LOCAL Relational Database Directory Entry(RDBDIRE)" \
                            " does not exist, create it." \
                            " 3. Apply the latest Cumulative PTF packages." \
                            " 4. Upgrade the Open Source package pyodbc to latest version."
        if re_raise:
            raise Exception(exp_msg)

        if become_user_name and self.conn:
            self.ibmi_logon = IBMiLogon(
                self.conn, become_user_name, "*NOPWD" if (become_user_password is None) else become_user_password)
            become_result = self.ibmi_logon.switch()
            if not become_result:
                exp_msg = f"Failed to become user {become_user_name} to excute the task. Invaild user or password or user is disabled"
                raise Exception(exp_msg)

    def __del__(self):
        self.itoolkit_close_connection()

    def get_connection(self):
        return self.conn

    def get_ibmi_logon(self):
        return self.ibmi_logon

    def release_ibmi_logon_handler(self):
        if self.ibmi_logon:
            self.ibmi_logon.release_profile_handle()

    def close_db_connection(self):
        if self.conn:
            re_raise = False  # workaround to pass the raise-missing-from pylint issue
            exp_msg = ''
            try:
                self.conn.close()
            except Exception as inst:
                re_raise = True
                exp_msg = f"Failed to close connect from database: {inst}"
            finally:
                self.conn = None
                if re_raise:
                    raise Exception(exp_msg)

    def itoolkit_close_connection(self):
        self.release_ibmi_logon_handler()
        self.close_db_connection()

    def itoolkit_get_job_log(self, time):
        if not self.conn:
            return []
        return self.get_job_log('*', str(time))

    def itoolkit_get_job_log_NLS(self, time):
        if not self.conn:
            return []
        # retreive current job ccsid
        rc, out, error = self.itoolkit_run_rtv_command('RTVJOBA', {'CCSID': 'number', 'DFTCCSID': 'number'})
        if rc:
            cast_ccsid = 37
        else:
            cast_ccsid = out['CCSID']
            if cast_ccsid == 65535:
                cast_ccsid = out['DFTCCSID']
        return self.get_job_log_NLS('*', str(cast_ccsid), str(time))

    def itoolkit_run_sql(self, sql, hex_convert_columns=None):
        return self.db_get_result_list(sql, hex_convert_columns)

    def itoolkit_run_sql_once(self, sql, hex_convert_columns=None):
        '''This method equals to itoolkit_run_sql and itoolkit_get_job_log'''
        rc, out_list, error = self.itoolkit_run_sql(sql, hex_convert_columns)
        job_log = self.get_job_log('*', self.startd)
        return rc, out_list, error, job_log

    def itoolkit_sql_callproc(self, sql):
        sql = sql.rstrip('; \t\n\r')
        if self.conn is None:
            err = 'No database connection available'
            if self.conn_error:
                err = err + ': ' + self.conn_error
            return ibmi_util.IBMi_SQL_RC_ERROR, '', err
        itransport = DatabaseTransport(self.conn)
        itool = iToolKit(iparm=1)
        itool.add(iSqlQuery('query', sql))
        itool.add(iSqlFree('free'))
        itool.call(itransport)
        command_output = itool.dict_out('query')
        ibmi_util.log_debug("sql to run: " + str(sql))

        out = ''
        err = ''

        if 'success' in command_output:
            rc = ibmi_util.IBMi_COMMAND_RC_SUCCESS
            out = str(command_output)
        else:
            rc = ibmi_util.IBMi_COMMAND_RC_ERROR
            err = str(command_output)
        return rc, out, err

    def itoolkit_sql_callproc_once(self, sql):
        '''This method equals to itoolkit_sql_callproc and itoolkit_get_job_log'''
        rc, out_list, error = self.itoolkit_sql_callproc(sql)
        job_log = self.get_job_log('*', self.startd)
        return rc, out_list, error, job_log

    def _itoolkit_run_cl_with_direct(self, command, asp_name=None, iopt=None):
        '''Run a CL command via DirectTransport (DB-server-down fallback).

        Used when self.conn is None because the *DATABASE host server was unavailable
        at init time.  When a SQL connection is available, DatabaseTransport is always
        preferred — for IASP, Database= at connect time already sets ASPGRP correctly.

        Uses a single stateless XMLSERVICE call containing:
          1. RTVJOBA JOB(?) USER(?) NBR(?) — captures the execution job name
          2. SETASPGRP ASPGRP({asp_name})  — only when asp_name is provided (IASP fallback)
          3. The user CL command

        With ipc='*na' (stateless), SETASPGRP and the command must be in the same
        tk.call() — ASP group state does not persist between calls.

        If SETASPGRP fails (e.g. IASP not varied on), the whole call is treated as an
        error rather than running the command in the wrong ASP context.

        Returns (rc, out, err, xmlsvc_job_name) where xmlsvc_job_name is the
        number/user/name triple of the job that ran the command, or None.
        '''
        itool = iToolKit(iparm=0, iret=0, ids=1, irow=0)
        itransport = self.direct_transport

        # Capture the execution job identity in this same call so the caller can
        # query the correct job log afterward (job log unavailable when conn is None,
        # but the name is captured in case a future path has a SQL connection).
        itool.add(iCmd('rtvjoba', 'RTVJOBA JOB(?) USER(?) NBR(?)'))

        if asp_name:
            itool.add(iCmd('setaspgrp', f'SETASPGRP ASPGRP({asp_name})'))

        itool.add(iCmd('command', command, iopt) if iopt else iCmd('command', command))
        itool.call(itransport)

        # Parse execution job name
        rtvjoba = itool.dict_out('rtvjoba')
        xmlsvc_job_name = None
        if 'success' in rtvjoba:
            nbr = rtvjoba.get('NBR', '').strip()
            user = rtvjoba.get('USER', '').strip()
            job = rtvjoba.get('JOB', '').strip()
            if nbr and user and job:
                xmlsvc_job_name = f'{nbr}/{user}/{job}'

        # If SETASPGRP was requested but failed, the command ran without the correct
        # ASP context — treat the whole call as an error.
        if asp_name:
            setasp_out = itool.dict_out('setaspgrp')
            if 'success' not in setasp_out:
                ibmi_util.log_debug("SETASPGRP failed: " + str(setasp_out))
                return (ibmi_util.IBMi_COMMAND_RC_ERROR, '',
                        f'SETASPGRP ASPGRP({asp_name}) failed: {setasp_out}',
                        xmlsvc_job_name)

        command_output = itool.dict_out('command')
        ibmi_util.log_debug("command to run: " + str(command))
        if 'success' in command_output:
            return ibmi_util.IBMi_COMMAND_RC_SUCCESS, str(command_output), '', xmlsvc_job_name
        else:
            return ibmi_util.IBMi_COMMAND_RC_ERROR, '', str(command_output), xmlsvc_job_name

    def itoolkit_run_command(self, command, iopt=None):
        '''IBM i XMLSERVICE call *CMD not returning *OUTPUT

        iopt: optional iCmd options, e.g. {'exec': 'cmd'} to stop the toolkit from switching to REXX
        when the command contains a '?' (such as inside a password). None keeps the default behavior.
        '''
        # When self.conn is None the *DATABASE host server was down at init time.
        # Use DirectTransport fallback:
        # - *SYSBAS: no SETASPGRP needed.
        # - IASP: prepend SETASPGRP so commands run in the correct ASP context.
        # When self.conn is live, always use DatabaseTransport — for IASP the
        # Database= keyword at connect time already set the correct ASPGRP on
        # QZDASOINIT, so no SETASPGRP is needed there either.
        if self.conn is None:
            asp_name = self.db_name if self.db_name != ibmi_util.SYSBAS else None
            rc, out, err, _unused = self._itoolkit_run_cl_with_direct(command, asp_name=asp_name, iopt=iopt)
            return rc, out, err

        itool = iToolKit()
        itransport = DatabaseTransport(self.conn)
        itool.add(iCmd('command', command, iopt) if iopt else iCmd('command', command))
        itool.call(itransport)
        command_output = itool.dict_out('command')
        ibmi_util.log_debug("command to run: " + str(command))

        out = ''
        err = ''

        if 'success' in command_output:
            rc = ibmi_util.IBMi_COMMAND_RC_SUCCESS
            out = str(command_output)
        else:
            rc = ibmi_util.IBMi_COMMAND_RC_ERROR
            err = str(command_output)
        return rc, out, err

    def itoolkit_run_command_once(self, command, iopt=None):
        '''This method equals to itoolkit_run_command and itoolkit_get_job_log (iopt: see itoolkit_run_command)'''
        if self.conn is None:
            asp_name = self.db_name if self.db_name != ibmi_util.SYSBAS else None
            rc, out, error, _unused = self._itoolkit_run_cl_with_direct(command, asp_name=asp_name, iopt=iopt)
            # No SQL connection available — return empty job log rather than raising.
            job_log = []
            return rc, out, error, job_log

        rc, out, error = self.itoolkit_run_command(command, iopt)
        job_log = self.get_job_log('*', self.startd)
        return rc, out, error, job_log

    def itoolkit_run_command5250(self, command):
        '''IBM i XMLSERVICE call 5250 *CMD returning *OUTPUT'''
        # iCmd5250 uses the 5250 emulation path which requires DatabaseTransport.
        # If only DirectTransport is available (DB server down), fall back to plain iCmd.
        if self.conn is None:
            rc, out, err, _unused = self._itoolkit_run_cl_with_direct(command)
            return rc, out, err

        itool = iToolKit()
        itransport = DatabaseTransport(self.conn)
        if command:
            command = command.upper().replace('OUTPUT(*)', '')
        ibmi_util.log_debug("command to run: " + str(command))
        itool.add(iCmd5250('command', command))
        itool.call(itransport)
        command_output = itool.dict_out('command')
        ibmi_util.log_debug("command_output " + str(command_output), sys._getframe().f_code.co_name)

        out = ''
        err = ''

        if 'error' in command_output:
            rc = ibmi_util.IBMi_COMMAND_RC_ERROR
            err = str(command_output)
        else:
            rc = ibmi_util.IBMi_COMMAND_RC_SUCCESS
            out = str(command_output['command'])
        return rc, out, err

    def itoolkit_run_command5250_once(self, command):
        '''This method equals to itoolkit_run_command5250 and itoolkit_get_job_log'''
        rc, out, error = self.itoolkit_run_command5250(command)
        if not self.conn:
            return rc, out, error, []
        job_log = self.get_job_log('*', self.startd)
        return rc, out, error, job_log

    def itoolkit_run_rtv_command(self, command, args_dict):
        '''IBM i XMLSERVICE call *CMD with REXX'''
        # Use DirectTransport only when DB server is down (self.conn is None).
        # The REXX-style (?) retrieve syntax is supported by DirectTransport.
        itool = iToolKit(iparm=0, iret=0, ids=1, irow=0)
        itransport = self.direct_transport if self.conn is None else DatabaseTransport(self.conn)
        args = ' '
        for (k, v) in args_dict.items():
            parm = '(?) '
            if v == 'number':
                parm = '(?N) '
            args = args + k + parm
        itool.add(iCmd('rtv_command', command + args))
        itool.call(itransport)
        rtv_command = itool.dict_out('rtv_command')
        ibmi_util.log_debug("rtv_command to run: " + str(rtv_command), sys._getframe().f_code.co_name)
        if 'error' in rtv_command:
            rc = ibmi_util.IBMi_COMMAND_RC_ERROR
            out_dict = {}
            error = str(rtv_command)
        else:
            # remove the key 'success' and its value, just left the result
            del rtv_command['success']
            rc = ibmi_util.IBMi_COMMAND_RC_SUCCESS
            out_dict = rtv_command
            error = ''
        return rc, out_dict, error

    def itoolkit_run_rtv_command_once(self, command, args_dict):
        '''This method equals to itoolkit_run_rtv_command and itoolkit_get_job_log'''
        rc, out, error = self.itoolkit_run_rtv_command(command, args_dict)
        if not self.conn:
            return rc, out, error, []
        job_log = self.get_job_log('*', self.startd)
        return rc, out, error, job_log

    def db_get_result_list(self, sql, hex_convert_columns):
        '''returns the result list containing maps with column name as key, column value as value'''
        result_list = []
        ibmi_util.log_debug("sql to run: " + str(sql))
        if self.conn is None:
            err = 'No database connection available'
            if self.conn_error:
                err = err + ': ' + self.conn_error
            return ibmi_util.IBMi_SQL_RC_ERROR, result_list, err
        try:
            # Already known hex column names
            known_hex_convert_columns = ['MESSAGE_KEY', 'ASSOCIATED_MESSAGE_KEY', 'INTERNAL_JOB_ID']
            if not hex_convert_columns:
                hex_convert_columns = []
            hex_convert_columns.extend(known_hex_convert_columns)
            cur = self.conn.cursor()
            cur.execute(sql.rstrip('; \t\n\r'))
            field_map = self.db_get_fields_from_cursor(cur)

            for row in cur:
                row_map = {}
                for (k, v) in field_map.items():
                    col_num = v[0]
                    # wy: convert the db data type to python data type
                    # do not do changes to those types we cannot find a python type to convert
                    col_type = v[1]
                    # if not row[col_num]:
                    if row[col_num] is None:
                        row_map[str(k)] = ''
                    elif col_type in [STRING, TEXT, XML]:
                        try:
                            # Chang Le: convert the string which actually store a hex, like MESSAGE_KEY
                            if str(k) in hex_convert_columns:
                                raw = row[col_num].encode() if isinstance(row[col_num], str) else row[col_num]
                                row_map[str(k)] = binascii.b2a_hex(raw).decode('utf-8').upper()
                            else:
                                row_map[str(k)] = str(row[col_num])
                        except TypeError:
                            row_map[str(k)] = str(row[col_num])
                    elif col_type == BINARY or isinstance(row[col_num], bytes):
                        try:
                            # Handle binary data (like MESSAGE_KEY)
                            if str(k) in hex_convert_columns:
                                row_map[str(k)] = binascii.b2a_hex(row[col_num]).decode('utf-8').upper()
                            else:
                                row_map[str(k)] = str(row[col_num])
                        except TypeError:
                            row_map[str(k)] = str(row[col_num])
                    elif col_type in [NUMBER] or isinstance(row[col_num], int):
                        row_map[str(k)] = int(row[col_num])
                    # elif col_type in [BIGINT]:
                    #     row_map[str(k)] = long(row[col_num])
                    elif col_type in [FLOAT, DECIMAL] or isinstance(row[col_num], (float, Decimal)):
                        row_map[str(k)] = float(row[col_num])
                    elif col_type in [DATE, TIME, DATETIME]:
                        row_map[str(k)] = str(row[col_num])
                    else:
                        # Unknown pyodbc column type — convert to str so Ansible's JSON
                        # serializer never receives a raw non-serializable object.
                        row_map[str(k)] = str(row[col_num])
                result_list.append(row_map)
            cur.close()
            rc = ibmi_util.IBMi_COMMAND_RC_SUCCESS
            error = None
        except Exception as inst:
            rc = ibmi_util.IBMi_SQL_RC_ERROR
            error = str(inst)
        return rc, result_list, error

    def db_get_fields_from_cursor(self, cursor):
        results = {}
        column = 0
        for d in cursor.description:
            # wy: d[0] is the name of the column, d[1] is the type of the column.
            cur_result_val = [column, d[1]]
            results[d[0]] = cur_result_val
            column = column + 1
        return results

    def db2_sql_query(self, sql):
        out = ''
        err = ''
        ibmi_util.log_debug("sql to run: " + str(sql))
        try:
            cursor_id = self.conn.cursor()

            # pyodbc.execute() returns the cursor object (always truthy); do not check it.
            cursor_id.execute(sql)

            result_set = cursor_id.fetchall()
            # fetchall() returns [] for zero rows (valid), and None only on a driver error.
            if result_set is None:
                err = "Failed to fetch the result set."
                ibmi_util.log_debug("sql fetch into error: " + str(err))
                return out, err

            out = result_set
        except Exception as inst:
            err = str(inst)
            ibmi_util.log_debug("sql run into exception " + str(err))
            return out, err

        return out, err

    def get_job_log(self, job_name, time=None):
        ibmi_util.log_info("get_job_log: job_name is " + job_name + ", time is " + str(time))
        if time:
            sql = "SELECT ORDINAL_POSITION, MESSAGE_ID, MESSAGE_TYPE, MESSAGE_SUBTYPE, SEVERITY, " + \
                  "MESSAGE_TIMESTAMP, FROM_LIBRARY, FROM_PROGRAM, FROM_MODULE, FROM_PROCEDURE, FROM_INSTRUCTION, " + \
                  "TO_LIBRARY, TO_PROGRAM, TO_MODULE, TO_PROCEDURE, TO_INSTRUCTION, FROM_USER, MESSAGE_FILE, " + \
                  "MESSAGE_LIBRARY, MESSAGE_TEXT, MESSAGE_SECOND_LEVEL_TEXT " + \
                  "FROM TABLE(QSYS2.JOBLOG_INFO('" + job_name + "')) A WHERE MESSAGE_TIMESTAMP >= '" + str(time) + "' " + \
                  "ORDER BY ORDINAL_POSITION DESC"
        else:
            sql = "SELECT ORDINAL_POSITION, MESSAGE_ID, MESSAGE_TYPE, MESSAGE_SUBTYPE, SEVERITY, " + \
                  "MESSAGE_TIMESTAMP, FROM_LIBRARY, FROM_PROGRAM, FROM_MODULE, FROM_PROCEDURE, FROM_INSTRUCTION, " + \
                  "TO_LIBRARY, TO_PROGRAM, TO_MODULE, TO_PROCEDURE, TO_INSTRUCTION, FROM_USER, MESSAGE_FILE, " + \
                  "MESSAGE_LIBRARY, MESSAGE_TEXT, MESSAGE_SECOND_LEVEL_TEXT " + \
                  "FROM TABLE(QSYS2.JOBLOG_INFO('" + job_name + \
                "')) A ORDER BY ORDINAL_POSITION DESC"
        out_result_set, err = self.db2_sql_query(sql)

        out = []
        if (not out_result_set) and (not err):
            err = {"FATAL": "Job not found."}
            out.append(err)
        else:
            for result in out_result_set:
                result_map = {"ORDINAL_POSITION": result[0],
                              "MESSAGE_ID": result[1],
                              "MESSAGE_TYPE": result[2],
                              "MESSAGE_SUBTYPE": result[3],
                              "SEVERITY": result[4],
                              "MESSAGE_TIMESTAMP": str(result[5]),
                              "FROM_LIBRARY": result[6],
                              "FROM_PROGRAM": result[7],
                              "FROM_MODULE": result[8],
                              "FROM_PROCEDURE": result[9],
                              "FROM_INSTRUCTION": result[10],
                              "TO_LIBRARY": result[11],
                              "TO_PROGRAM": result[12],
                              "TO_MODULE": result[13],
                              "TO_PROCEDURE": result[14],
                              "TO_INSTRUCTION": result[15],
                              "FROM_USER": result[16],
                              "MESSAGE_FILE": result[17],
                              "MESSAGE_LIBRARY": result[18],
                              "MESSAGE_TEXT": result[19],
                              "MESSAGE_SECOND_LEVEL_TEXT": result[20],
                              }
                out.append(result_map)
        return out

    def get_job_log_NLS(self, job_name, cast_ccsid, time=None):
        if time:
            sql = "SELECT ORDINAL_POSITION, MESSAGE_ID, MESSAGE_TYPE, MESSAGE_SUBTYPE, SEVERITY, " + \
                  "MESSAGE_TIMESTAMP, FROM_LIBRARY, FROM_PROGRAM, FROM_MODULE, FROM_PROCEDURE, FROM_INSTRUCTION, " + \
                  "TO_LIBRARY, TO_PROGRAM, TO_MODULE, TO_PROCEDURE, TO_INSTRUCTION, FROM_USER, MESSAGE_FILE, " + \
                  "MESSAGE_LIBRARY, MESSAGE_TOKEN_LENGTH, " + \
                  "cast(MESSAGE_TOKENS as varchar(2048) CCSID " + str(cast_ccsid) + ") as MESSAGE_TOKENS, " + \
                  "MESSAGE_TEXT, MESSAGE_SECOND_LEVEL_TEXT, MESSAGE_KEY " + \
                  "FROM TABLE(QSYS2.JOBLOG_INFO('" + job_name + "')) A WHERE MESSAGE_TIMESTAMP >= '" + str(time) + "' " + \
                  "ORDER BY ORDINAL_POSITION DESC"
        else:
            sql = "SELECT ORDINAL_POSITION, MESSAGE_ID, MESSAGE_TYPE, MESSAGE_SUBTYPE, SEVERITY, " + \
                  "MESSAGE_TIMESTAMP, FROM_LIBRARY, FROM_PROGRAM, FROM_MODULE, FROM_PROCEDURE, FROM_INSTRUCTION, " + \
                  "TO_LIBRARY, TO_PROGRAM, TO_MODULE, TO_PROCEDURE, TO_INSTRUCTION, FROM_USER, MESSAGE_FILE, " + \
                  "MESSAGE_LIBRARY, MESSAGE_TOKEN_LENGTH, " + \
                  "cast(MESSAGE_TOKENS as varchar(2048) CCSID " + str(cast_ccsid) + ")  as MESSAGE_TOKENS, " + \
                  "MESSAGE_TEXT, MESSAGE_SECOND_LEVEL_TEXT, MESSAGE_KEY " + \
                  "FROM TABLE(QSYS2.JOBLOG_INFO('" + job_name + \
                  "')) A ORDER BY ORDINAL_POSITION DESC"
        # MESSAGE_KEY: binary
        hex_convert_columns = ['MESSAGE_KEY']
        rc, out, error = self.itoolkit_run_sql(sql, hex_convert_columns)

        if (not out) and (not error):
            err = {"FATAL": "Job not found."}
            out.append(err)
        return out

    def get_current_job_info(self):
        sql = "SELECT SUBSTR(JOB_NAME,1,6) AS JOB_NUMBER, " \
              "SUBSTR(JOB_NAME,8,POSSTR(SUBSTR(JOB_NAME,8),'/')-1) AS JOB_USER, " \
              "SUBSTR(SUBSTR(JOB_NAME,8),POSSTR(SUBSTR(JOB_NAME,8),'/')+1)  AS JOB_NAME, " \
              "JOB_NAME AS FULL_JOB_NAME " \
              "FROM TABLE (QSYS2.ACTIVE_JOB_INFO(JOB_NAME_FILTER => '*')) AS X"

        out_result_set, err = self.db2_sql_query(sql)

        out = []
        if (not out_result_set) and (not err):
            err = {"FATAL": "Job not found."}
            out.append(err)
        else:
            for result in out_result_set:
                result_map = {"JOB_NUMBER": result[0],
                              "JOB_USER": result[1],
                              "JOB_NAME": result[2],
                              "FULL_JOB_NAME": result[3]
                              }
                out.append(result_map)
        return out

    def get_current_job_name(self):
        out = self.get_current_job_info()
        if len(out) == 0:
            return "Job name not available. "
        else:
            return out[0]["FULL_JOB_NAME"]

    def get_ibmi_release(self):
        sql = "SELECT OS_VERSION, OS_RELEASE FROM SYSIBMADM.ENV_SYS_INFO"
        out_result_set, err = self.db2_sql_query(sql)
        release_info = {"version": 7, "release": 0, "version_release": 7.0}
        if (not out_result_set) and (not err):
            err = "Nothing returned for OS version and release."
        else:
            for result in out_result_set:
                release_info["version"] = int(result[0])
                release_info["release"] = int(result[1])
                release_info["version_release"] = float(result[0]) + float(result[1]) / 10.0

        return release_info, err
