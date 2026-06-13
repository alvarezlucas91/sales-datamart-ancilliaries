create
temp table stg_replication_exec_config
(
    id                  bigint       not null encode az64,
    start_date          timestamp    not null encode az64,
    end_date            timestamp    not null encode az64,
    where_clause        varchar(256) not null,
    status              varchar(32) default 'PENDING'::character varying,
    retries             integer     default 0 encode az64,
    query_num_rows      integer encode az64,
    query_elapsed_time  numeric(18, 2) encode az64,
    n_slice             integer encode az64,
    is_s3               boolean,
    s3_prefix             text,
    is_persistent       boolean,
    ts_creation_utc     timestamp   default ('now'::character varying)::date encode az64,
    ts_modification_utc timestamp   default ('now'::character varying)::date encode az64,
    last_loaded_id      bigint encode az64,
    new_max_id          bigint encode az64
);
