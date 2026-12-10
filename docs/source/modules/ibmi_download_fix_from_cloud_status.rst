
:github_url: https://github.com/IBM/ansible-for-i/tree/devel/plugins/modules/ibmi_download_fix_from_cloud_status.py

.. _ibmi_download_fix_from_cloud_status_module:


ibmi_download_fix_from_cloud_status -- Check or advance the status of an asynchronous EFD cloud download.
=========================================================================================================



.. contents::
   :local:
   :depth: 1


Synopsis
--------
- The \ :literal:`ibmi\_download\_fix\_from\_cloud\_status`\  module checks and advances the status of one or more downloads that were started asynchronously by \ :literal:`ibmi\_download\_fix\_from\_cloud`\  with \ :literal:`wait=false`\ . It handles both delivery formats, \ :literal:`\*SAVF`\  save files and \ :literal:`\*IMAGE`\  virtual image volumes, for individual PTFs and for PTF groups.
- The module operates in up to two passes per transaction. Both passes run in a single module invocation, so the caller does not need to distinguish between them.
- \ :strong:`Pass A - PREPARING to DOWNLOADING.`\  Applies to \ :literal:`\*IMAGE`\  records only. Queries EFD for ISO readiness (steps 4-6 of the virtual image protocol). When the state is \ :literal:`complete.available`\  the module launches a background file-transfer subprocess and updates the database record to \ :literal:`DOWNLOADING`\ .
- \ :strong:`Pass B - DOWNLOADING to DOWNLOADED or FAILED.`\  Applies to both formats. Checks the sentinel written by the background download subprocess. When the download has completed the module updates the database record to \ :literal:`DOWNLOADED`\ . If the subprocess reported an error the record is updated to \ :literal:`FAILED`\ .
- For \ :literal:`\*SAVF`\  records, \ :literal:`\*SAVF`\  downloads start directly in \ :literal:`DOWNLOADING`\  (there is no Pass A). When Pass B finds the download complete the module also verifies the SHA checksums, creates the \ :literal:`Q\*.FILE`\  and \ :literal:`Q\*.MBR`\  symlinks in the download directory, and writes the \ :literal:`single\_ptf\_info`\  records to the repository database.





Parameters
----------


     
credentials
  Machine credentials used to validate entitlement, same format as \ :literal:`ibmi\_download\_fix\_from\_cloud`\ .

  Used by Pass A (PREPARING to DOWNLOADING) so EFD can confirm entitlement. Pass A applies to \ :literal:`\*IMAGE`\  records only.


  | **required**: True
  | **type**: dict


     
database
  Path to the SQLite3 repository database file used to track async downloads.

  Defaults to \ :literal:`~/ibmi\_ansible/fix\_management/repo.sqlite3`\ , which is always writable by the user running the module without elevated permissions.


  | **required**: False
  | **type**: path
  | **default**: ~/ibmi_ansible/fix_management/repo.sqlite3


     
directory
  Destination directory for the downloaded files, on the host where the module runs.

  Required when \ :literal:`transaction\_list`\  is specified and no database record exists yet (rare, recovery scenario).  Otherwise the directory is read from the database.


  | **required**: False
  | **type**: str


     
strict_size
  Controls how a downloaded file whose size differs from the size reported by EFD is treated.

  When \ :literal:`true`\  a size mismatch on a \ :literal:`.BIN`\  image volume is a fatal error.

  When \ :literal:`false`\  a size mismatch is logged as a warning only.

  Files other than \ :literal:`.BIN`\ , for example the \ :literal:`.TXT`\  readme, are always warn-only because the sizes reported by EFD for those files are known to differ from the actual sizes.

  Applies to \ :literal:`\*IMAGE`\  downloads.


  | **required**: False
  | **type**: bool


     
transaction_list
  List of transaction IDs to process. These are the \ :literal:`efd\_transaction\_id`\  values from the \ :literal:`download\_list`\  returned by \ :literal:`ibmi\_download\_fix\_from\_cloud`\  with \ :literal:`wait=false`\  (for both \ :literal:`\*IMAGE`\  and \ :literal:`\*SAVF`\  formats).

  If not specified, all \ :literal:`PREPARING`\  and \ :literal:`DOWNLOADING`\  records with \ :literal:`source='cloud'`\  are read from the repository database.


  | **required**: False
  | **type**: list
  | **elements**: str




Examples
--------

.. code-block:: yaml+jinja

   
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








  

Return Values
-------------


   
                              
       status_list
        | Status of each transaction processed by the module.
      
        | **returned**: always
        | **type**: list      
        | **sample**:

              .. code-block::

                       [{"complete_time": "2025-06-01 14:32:00", "download_status": "DOWNLOADED", "efd_transaction_id": "H55664587", "file_path": "/home/ansible/ptf_repo/SF99740/", "ptf_id": "SF99740"}, {"complete_time": "", "download_status": "DOWNLOADING", "efd_transaction_id": "SI12345", "file_path": "/home/ansible/ptf_repo/", "ptf_id": "SI12345"}]
            
      
      
                              
       msg
        | Execution message.
      
        | **returned**: always
        | **type**: str
      
      
                              
       changed
        | Whether any database records were updated.
      
        | **returned**: always
        | **type**: bool
      
        
