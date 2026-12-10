
:github_url: https://github.com/IBM/ansible-for-i/tree/devel/plugins/modules/ibmi_download_fix_from_cloud.py

.. _ibmi_download_fix_from_cloud_module:


ibmi_download_fix_from_cloud -- Download fix using the cloud API to Electronic Fix Delivery (EFD).
==================================================================================================



.. contents::
   :local:
   :depth: 1


Synopsis
--------
- The \ :literal:`ibmi\_download\_fix\_from\_cloud`\  module downloads fixes using a cloud API to Electronic Fix Delivery (EFD). This allows fixes to be downloaded to a Linux server for those environments where it is not possible to download to an IBM i server, e.g., due to network restrictions. Users can continue to use module ibmi\_download\_fix (based on the SNDPTFORD CL command) for downloading fixes to an IBM i server.
- Individual PTFs can be downloaded as save files (\ :literal:`delivery\_format='\*SAVF'`\ ), and also as image files (\ :literal:`delivery\_format='\*IMAGE'`\ ).
- PTF groups, TRs, and cumulative packages can be downloaded as virtual images (\ :literal:`delivery\_format='\*IMAGE'`\ ).
- The downloaded save files and cover letters will have sym links created in the download directory to follow naming protocols for these files on the IBM i server in the QGPL library. The PTF file link is "Q\<ptf\_id\>.FILE" and the cover letter file link is "Q\<pfd\_id\>.MBR".
- Image format downloads will include a .TXT file with the order information and one or more .BIN ISO image files.





Parameters
----------


     
clean_directory
  Clean out contents of specified directory prior to download.


  | **required**: False
  | **type**: bool


     
credentials
  Machine credentials used to validate entitlement for the requested fix.

  Includes fields for 'machine\_model', 'machine\_type', 'serial\_number', and 'country'. This information can be determined from the ibmi\_facts module output.


  | **required**: True
  | **type**: dict


     
database
  Path to the SQLite3 repository database file used to record download results.

  Only used when \ :literal:`use\_repo\_db=true`\ .

  Defaults to \ :literal:`~/ibmi\_ansible/fix\_management/repo.sqlite3`\ , which is always writable by the Ansible control-node user without elevated permissions.


  | **required**: False
  | **type**: path
  | **default**: ~/ibmi_ansible/fix_management/repo.sqlite3


     
delivery_format
  Specifies the delivery format for the downloaded fix.

  \ :literal:`'\*SAVF'`\  downloads individual PTFs as save files. This is the default and matches the behaviour of \ :literal:`ibmi\_download\_fix`\ .

  \ :literal:`'\*IMAGE'`\  downloads PTF groups, cumulative packages, or individual PTFs with requisites as virtual image (\ :literal:`.BIN`\ ) volumes. The \ :literal:`sync\_apply\_ptf\_group`\  role can be used to apply.


  | **required**: False
  | **type**: str
  | **default**: \*SAVF
  | **choices**: \*SAVF, \*IMAGE


     
directory
  Directory to download the fix files to. The directory is created if it does not already exist. The full or absolute directory path must be specified.


  | **required**: True
  | **type**: str


     
include_requisites
  Specifies if requisite PTFs should be included with the ordered PTFs.

  Applies only to individual PTFs (non-SF-prefixed IDs such as \ :literal:`SJ08024`\ , \ :literal:`SI73543`\ ).

  With \ :literal:`delivery\_format='\*SAVF'`\ , requisite save files are included in the download alongside the primary PTF save file.

  With \ :literal:`delivery\_format='\*IMAGE'`\ , requisite PTFs are bundled in the virtual image alongside the primary PTF.


  | **required**: False
  | **type**: bool


     
operation
  The various operations include

  Download the fix (includes validating fix entitlement based on the provided credentials).

  Validate machine entitlement for the fix based on credentials provided. No download occurs.

  Preview the fix. Useful for viewing the pre/co-requisite fixes. No download occurs. Only applies to \ :literal:`delivery\_format='\*SAVF'`\ .


  | **required**: False
  | **type**: str
  | **default**: download
  | **choices**: download, validate, preview


     
ptf_id
  Specify the identifier of the PTF information being ordered.


  | **required**: True
  | **type**: str


     
time_out
  The max time that the module waits for the download to complete.

  The unit can be 's', 'm', 'h', 'd' and 'w'.

  Future parameter to enforce. Currently we only enforce the recommended 2 minute timeout for cloud API handshake and do not time out for the PTF image download, but we plan to incorporate an enforced time out that factors in the image download time in a future release.


  | **required**: False
  | **type**: str
  | **default**: 15m


     
use_repo_db
  Whether to record download results in the SQLite repository database.

  For any async path (\ :literal:`wait=false`\ , either delivery format), this defaults to \ :literal:`true`\  because the database is required to track the download through its in-progress states (\ :literal:`PREPARING`\  for \ :literal:`\*IMAGE`\  async; \ :literal:`DOWNLOADING`\  for \ :literal:`\*SAVF`\  async) until \ :literal:`ibmi\_download\_fix\_from\_cloud\_status`\  transitions it to \ :literal:`DOWNLOADED`\ . Setting \ :literal:`use\_repo\_db=false`\  together with \ :literal:`wait=false`\  is rejected with an error.

  For synchronous paths (\ :literal:`wait=true`\ , either delivery format) this defaults to \ :literal:`false`\  but can be explicitly set to \ :literal:`true`\ . When \ :literal:`true`\  for a completed synchronous download, a \ :literal:`download\_status`\  record with \ :literal:`download\_status='DOWNLOADED'`\  is written to the database, plus a \ :literal:`single\_ptf\_info`\  record for each downloaded PTF (including requisites), or, for a PTF group \ :literal:`\*IMAGE`\  download, a \ :literal:`ptf\_group\_image\_info`\  record (group level, PTF list, image file names and checksums). This is the recommended setting when building a fix repository for use in repo-server workflows.

  For an asynchronous \ :literal:`\*SAVF`\  download, \ :literal:`ibmi\_download\_fix\_from\_cloud\_status`\  writes the \ :literal:`single\_ptf\_info`\  records on completion. For an asynchronous \ :literal:`\*IMAGE`\  download only the \ :literal:`download\_status`\  record is tracked; the calling playbook adds the catalog record on completion, with role \ :literal:`fix\_repo\_extract\_ptf\_group\_info`\  for a PTF group or role \ :literal:`fix\_repo\_extract\_single\_ptf\_image\_info`\  for an individual PTF.

  Requires SQLite3 on the host running the module.


  | **required**: False
  | **type**: bool


     
wait
  Controls whether the module blocks until the download is complete.

  For \ :literal:`delivery\_format='\*SAVF'`\  this parameter defaults to \ :literal:`true`\  (synchronous). Applies to individual PTFs and also to group PTF IDs (though save-file download of group PTFs is not the recommended path — use \ :literal:`delivery\_format='\*IMAGE'`\  for groups). When \ :literal:`false`\ , the module completes the full EFD handshake synchronously to obtain download URLs, immediately launches a background file transfer subprocess, writes a \ :literal:`DOWNLOADING`\  record to the repository database, and returns without waiting for the transfer to finish. \ :literal:`use\_repo\_db=true`\  is required for this path and is enforced automatically when not set. Use \ :literal:`ibmi\_download\_fix\_from\_cloud\_status`\  to check for completion.

  For \ :literal:`delivery\_format='\*IMAGE'`\  this parameter defaults to \ :literal:`false`\ . Applies to individual PTFs (with or without \ :literal:`include\_requisites`\ ) and to PTF groups, cumulative packages, and Technology Refreshes (SF-prefixed IDs). When \ :literal:`false`\ , the module sends the ISO order to EFD (steps 1-3) and returns immediately with \ :literal:`download\_status='PREPARING'`\  and the \ :literal:`efd\_transaction\_id`\  needed to check progress later via \ :literal:`ibmi\_download\_fix\_from\_cloud\_status`\ . The ISO is built by EFD asynchronously; \ :literal:`ibmi\_download\_fix\_from\_cloud\_status`\  polls for readiness and then starts the file transfer in the background. When \ :literal:`true`\ , the module blocks until all image volumes are downloaded (synchronous).


  | **required**: False
  | **type**: bool




Examples
--------

.. code-block:: yaml+jinja

   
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








  

Return Values
-------------


   
                              
       delta
        | The module execution delta time.
      
        | **returned**: always
        | **type**: str
        | **sample**: 0:00:00.307534

            
      
      
                              
       stdout
        | The last command standard output.
      
        | **returned**: always
        | **type**: str
      
      
                              
       stderr
        | The last command standard error.
      
        | **returned**: always
        | **type**: str
      
      
                              
       cmd
        | The last command executed.
      
        | **returned**: always
        | **type**: str
      
      
                              
       rc
        | The last command return code. 0 means success.
      
        | **returned**: always
        | **type**: int
      
      
                              
       entitlement_verified
        | Returns whether the software entitlement for the fix is verified with the provided machine credentials. Returns true if the machine has authorized access to the software fix. This is only applicable for the validation and download operations where credential checking occurs.
      
        | **returned**: always (however, the result is not applicable to the preview operation)
        | **type**: bool      
        | **sample**:

              .. code-block::

                       true
            
      
      
                              
       msg
        | The execution message.
      
        | **returned**: always.
        | **type**: str
      
      
                              
       updates
        | Updates recieved from EFD portal after sending the payload. Includes information on the fixes with the preview operation. Includes information on the downloaded files with the download operation. Provided in JSON format (list of dictionaries).
      
        | **returned**: always
        | **type**: list      
        | **sample**:

              .. code-block::

                       [{"applies_to_version": "V7R6M0", "description": "JDK 80-32 SR8 FP55 IBM Technology for Java", "files": [{"description": "DeploymentDescriptor", "descriptor": "metadata/deployment-descriptor.fix", "hash": "E4AMkam85CBpdYpmhtZra5h3BEagg7UVtuchaGI+YA8=", "hashAlgorithm": "SHA-256", "size": 4924, "url": "https://esupport.ibm.com/eccedge/fix/dhe/delivery04-bld/sar/CMA/ISA/0dmyw/0/SJ08024.dd.xml", "url_type": "edge", "urls": [{"type": "edge", "url": "https://esupport.ibm.com/eccedge/fix/dhe/delivery04-bld/sar/CMA/ISA/0dmyw/0/SJ08024.dd.xml"}, {"type": "edge", "url": "https://esupport.ibm.com/eccedge/fix/dhe/delivery04-mul/sar/CMA/ISA/0dmyw/0/SJ08024.dd.xml"}, {"type": "edge", "url": "https://delivery04.mul.dhe.ibm.com/sar/CMA/ISA/0dmyw/0/SJ08024.dd.xml"}]}, {"description": "PackageDescriptor", "descriptor": "metadata/package-descriptor.fix", "hash": "f2ItcEw3a2jlihlfM+wIPwy/667DNPZ6fxZTHhNg/cw=", "hashAlgorithm": "SHA-256", "size": 2209, "url": "https://esupport.ibm.com/eccedge/fix/dhe/delivery04-bld/sar/CMA/ISA/0dmyw/0/SJ08024.pd.sdd", "url_type": "edge", "urls": [{"type": "edge", "url": "https://esupport.ibm.com/eccedge/fix/dhe/delivery04-bld/sar/CMA/ISA/0dmyw/0/SJ08024.pd.sdd"}, {"type": "edge", "url": "https://esupport.ibm.com/eccedge/fix/dhe/delivery04-mul/sar/CMA/ISA/0dmyw/0/SJ08024.pd.sdd"}, {"type": "edge", "url": "https://delivery04.mul.dhe.ibm.com/sar/CMA/ISA/0dmyw/0/SJ08024.pd.sdd"}]}, {"description": "Savefile", "descriptor": "data/installable-unit.fix", "hash": "tGjPjB+eW0UtF8hA57Epcpd3M4qOn6V/yXiPU1H+Yn4=", "hashAlgorithm": "SHA-256", "size": 149526432, "url": "https://esupport.ibm.com/eccedge/fix/dhe/delivery04-bld/sar/CMA/ISA/0dmyw/0/SJ08024.savf", "url_type": "edge", "urls": [{"type": "edge", "url": "https://esupport.ibm.com/eccedge/fix/dhe/delivery04-bld/sar/CMA/ISA/0dmyw/0/SJ08024.savf"}, {"type": "edge", "url": "https://esupport.ibm.com/eccedge/fix/dhe/delivery04-mul/sar/CMA/ISA/0dmyw/0/SJ08024.savf"}, {"type": "edge", "url": "https://delivery04.mul.dhe.ibm.com/sar/CMA/ISA/0dmyw/0/SJ08024.savf"}]}, {"description": "Upper Case Coverletter", "descriptor": "metadata/readme.fix", "hash": "8FdiMKzxqyceo2WAVaXsNQBMVouacyV4KsJxMJOnxbk=", "hashAlgorithm": "SHA-256", "size": 9440, "url": "https://esupport.ibm.com/eccedge/fix/dhe/delivery04-bld/sar/CMA/ISA/0dmyw/0/SJ08024.50.txt", "url_type": "edge", "urls": [{"type": "edge", "url": "https://esupport.ibm.com/eccedge/fix/dhe/delivery04-bld/sar/CMA/ISA/0dmyw/0/SJ08024.50.txt"}, {"type": "edge", "url": "https://esupport.ibm.com/eccedge/fix/dhe/delivery04-mul/sar/CMA/ISA/0dmyw/0/SJ08024.50.txt"}, {"type": "edge", "url": "https://delivery04.mul.dhe.ibm.com/sar/CMA/ISA/0dmyw/0/SJ08024.50.txt"}]}], "id": "SJ08024", "name": "SJ08024", "release_date": "2025-12-29T16:44:39.000Z", "status": "available", "type": "interim fix", "upgrades_to_version": "V7R6M0"}]
            
      
      
                              
       download_list
        | The successful downloaded fix list including a dictionary entry for each PTF. For \ :literal:`delivery\_format='\*SAVF'`\  a single-item list is returned per PTF. For \ :literal:`delivery\_format='\*IMAGE'`\  with \ :literal:`wait=true`\  one entry per \ :literal:`.BIN`\  volume file is returned, all sharing the same \ :literal:`ptf\_id`\  and \ :literal:`file\_path`\ . For \ :literal:`delivery\_format='\*IMAGE'`\  with \ :literal:`wait=false`\  a single entry is returned with \ :literal:`download\_status='PREPARING'`\  and the \ :literal:`efd\_transaction\_id`\  to use with \ :literal:`ibmi\_download\_fix\_from\_cloud\_status`\  to track progress.
      
        | **returned**: always
        | **type**: list      
        | **sample**:

              .. code-block::

                       [{"delivery_format": "*SAVF", "file_name": "QSJ08213.FILE", "file_path": "/home/gjertsen/ansible/ptf_repo/SJ08213/", "product": "5770JV1", "ptf_id": "SJ08213", "release": "V7R6M0"}]
            
      
        
