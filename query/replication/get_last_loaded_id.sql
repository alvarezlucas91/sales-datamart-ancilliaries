select max(last_loaded_id) as max_id
from salesdatamart.replication_exec_config
where id = {0}
    and status = 'OK'