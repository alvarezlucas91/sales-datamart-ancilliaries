BEGIN
TRANSACTION;

LOCK TABLE salesdatamart.replication_exec_config;

DELETE
FROM stg_replication_exec_config USING salesdatamart.replication_exec_config
WHERE stg_replication_exec_config.id = salesdatamart.replication_exec_config.id
  AND stg_replication_exec_config.start_date =salesdatamart.replication_exec_config.start_date
  AND stg_replication_exec_config.end_date = salesdatamart.replication_exec_config.end_date;

INSERT
INTO salesdatamart.replication_exec_config
SELECT *
FROM stg_replication_exec_config;

END
TRANSACTION;