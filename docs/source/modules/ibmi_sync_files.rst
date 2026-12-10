
:github_url: https://github.com/IBM/ansible-for-i/tree/devel/plugins/modules/ibmi_sync_files.py

.. _ibmi_sync_files_module:


ibmi_sync_files -- Synchronize a list of files from current node A (IBM i or Linux) to an IBM i node B.
=======================================================================================================



.. contents::
   :local:
   :depth: 1


Synopsis
--------
- The \ :literal:`ibmi\_sync\_files`\  module synchronize a list of files from the current node A to an IBM i node B.
- Node A is typically an IBM i node, but can also be a Linux node (for example, a control node or repository server). The destination node B must be an IBM i node.
- Files under QSYS.LIB are limited to SAVF(.file) and MBR(only supports "database" subtype Physical files(PF-DTA attribute)) format.
- Other files, such as an IFS file or a file on a Linux node, are transferred as is. This includes ISO image (.BIN) files, cover letters and other files, and they can be synchronized to a directory in the IFS of node B.





Parameters
----------


     
accept_hostkey
  If \ :literal:`true`\ , adds the remote host key to the current user's known\_hosts file if it is not already present.

  If \ :literal:`false`\  (default), the connection will be rejected if the remote host is not already in known\_hosts.

  This is equivalent to the \ :literal:`accept\_hostkey`\  option in the \ :ref:`ansible.posix.synchronize <ansible_collections.ansible.posix.synchronize_module>`\  module.

  Only takes effect on first connection to a host. Subsequent connections always validate against known\_hosts.


  | **required**: false
  | **type**: bool


     
dest
  Path on the destination host that will be synchronized from the source.

  The path must be absolute.

  If specify, all the src files will be synchronized to the directory that dest speicified. Individual dest key in src\_list will be ignored.

  If not specify, individual dest will be the dest value inputted in src\_list.

  If both dest and dest key in src\_list are not specify, individual dest will be equal to individual src in src\_list.

  Example '/test/dir/'


  | **required**: false
  | **type**: str


     
private_key
  Specifies SSH private key used to connect to remote IBM i host.

  The path can be absolute or relative.


  | **required**: false
  | **type**: path
  | **default**: ~/.ssh/id_rsa


     
remote_host
  The remote IBM i node address.

  Can be IP or host name.


  | **required**: True
  | **type**: str


     
remote_user
  The user name to connect to the remote IBM i node.


  | **required**: True
  | **type**: str


     
src_list
  src files information list on the source host.

  Evey src\_list element should be a dict. dict can contain 'src' and 'dest'. 'dest' is optional.

  The src key is the path to the src on node A, and must be absolute.

  The dest key is the path on the destination host that will be synchronized from the source.


  | **required**: True
  | **type**: list
  | **elements**: dict




Examples
--------

.. code-block:: yaml+jinja

   
   - name: Synchronize a list of different types of files to host.com.
     ibm.power_ibmi.ibmi_sync_files:
       src_list:
         - {'src': '/tmp/c1.file', 'dest': '/qsys.lib/test.lib/'}
         - {'src': '/qsys.lib/test.lib/test.file', 'dest': '/qsys.lib/test.lib'}
         - {'src': '/tmp/c2.SAVF', 'dest': '/qsys.lib/test.lib/'}
         - {'src': '/tmp/c3.bin', 'dest': '/test/dir'}
         - {'src': '/qsys.lib/c4.file/test.mbr', 'dest': '/qsys.lib/test.lib/c5.file'}
         - {'src': '~/c6.txt', 'dest': '~/testfolder'}
       remote_host: 'host.com'
       remote_user: 'user'
       private_key: '/home/test/id_rsa'




Notes
-----

.. note::
   Need to install paramiko package on node A (the host running this module).

   The paramiko package on node A must be version 2.9.0 or later to authenticate with an RSA key to an IBM i node B running OpenSSH 8.8 or later. Older paramiko versions sign only with ssh-rsa (SHA-1), which those servers reject, and the module fails with "Authentication failed" even though the ssh command works.

   Make sure ssh passwordless login works from node A to IBM i node B.

   private\_key must be a rsa key in the legacy PEM private key format.

   Dependency PTFs 7.2 MF65149 7.3 MF65148

   Doesn't support IASP by now.





  

Return Values
-------------


   
                              
       delta
        | The execution delta time.
      
        | **returned**: always
        | **type**: str
        | **sample**: 0:00:00.307534

            
      
      
                              
       stdout
        | The standard output.
      
        | **returned**: always
        | **type**: str
        | **sample**: Complete synchronize file list to remote host host.com

            
      
      
                              
       stderr
        | The standard error.
      
        | **returned**: always
        | **type**: str
        | **sample**: Exception. not a valid RSA private key file. Use -vvv for more information.

            
      
      
                              
       rc
        | The action return code. 0 means success.
      
        | **returned**: always
        | **type**: int
        | **sample**: 255

            
      
      
                              
       msg
        | The general message returned.
      
        | **returned**: always
        | **type**: str
        | **sample**: No files were successfully transferred.

            
      
      
                              
       success_list
        | The success transferred list.
      
        | **returned**: always
        | **type**: list      
        | **sample**:

              .. code-block::

                       [{"dest": "/qsys.lib/fish.lib/", "src": "/tmp/c1.file"}, {"dest": "/qsys.lib/fish.lib/", "src": "/tmp/c2.SAVF"}, {"src": "/tmp/c3.log"}]
            
      
      
                              
       fail_list
        | The fail transferred list.
      
        | **returned**: always
        | **type**: list      
        | **sample**:

              .. code-block::

                       [{"dest": "/qsys.lib/fish.lib/", "fail_reason": "Can\u0027t sync file to /QSYS.LIB", "src": "/qsys.lib/fish.lib/test.file"}, {"dest": "/qsys.lib/fish.lib/", "fail_reason": "src /qsys.lib/fish.lib/test.file doesn\u0027t exist.", "src": "/tmp/c4.SAVF"}]
            
      
      
                              
       stdout_lines
        | The standard output split in lines.
      
        | **returned**: always
        | **type**: list      
        | **sample**:

              .. code-block::

                       ["Complete synchronize file list to remote host host.com"]
            
      
      
                              
       stderr_lines
        | The standard error split in lines.
      
        | **returned**: always
        | **type**: list      
        | **sample**:

              .. code-block::

                       ["Exception. not a valid RSA private key file. Use -vvv for more information."]
            
      
        
