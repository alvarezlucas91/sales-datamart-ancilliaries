SELECT *
FROM salesdatamart.replication_config
WHERE is_active
  and schedule = '{0}' LIMIT 100;