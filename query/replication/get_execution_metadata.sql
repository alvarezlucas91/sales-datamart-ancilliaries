SELECT rec.id,
       start_date,
       end_date,
       where_clause,
       status,
       retries,
       query_num_rows,
       query_elapsed_time,
       n_slice,
       is_s3,
       s3_prefix,
       is_persistent,
       source_server,
       source_database,
       source_schema,
       source_table,
       source_engine,
       target_server,
       target_database,
       target_schema,
       target_table,
       target_engine,
       is_active,
       filter_fields,
       frequency,
       schedule,
       last_loaded_id,
       new_max_id
FROM salesdatamart.replication_exec_config rec
         JOIN salesdatamart.replication_config rc on rec.id = rc.id
WHERE 1 = 1
  AND (rec.status = 'PENDING' OR (rec.status = 'IN PROGRESS' AND rec.s3_prefix IS NULL AND rec.is_persistent = FALSE))
  AND rec.n_slice ={0}
  AND rc.schedule = '{1}'
  AND rc.is_active
ORDER BY start_date DESC
    LIMIT 10;