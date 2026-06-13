DROP TABLE IF EXISTS {0};

CREATE TEMPORARY TABLE {0}
(
    id_fee_type                     integer distkey,
    at_cd_service_type              varchar(10),
    at_cd_subservice_type           varchar(25),
    at_ds_revenue_concept_1         varchar(200),
    at_ds_revenue_concept_2         varchar(200),
    at_ds_revenue_concept_3         varchar(200),
    at_ds_revenue_concept_4         varchar(200),
    ot_ts_creation_date             timestamp encode az64,
    ot_ts_modification_date         timestamp encode az64,
    at_cd_cuenta_volado             varchar(50),
    at_ds_revenue_concept_3_grouped varchar(100)
);

COPY
{0}
        (ID_FEE_TYPE, AT_CD_SERVICE_TYPE, AT_CD_SUBSERVICE_TYPE, AT_DS_REVENUE_CONCEPT_1, AT_DS_REVENUE_CONCEPT_2,
        AT_DS_REVENUE_CONCEPT_3, AT_DS_REVENUE_CONCEPT_4, OT_TS_CREATION_DATE, OT_TS_MODIFICATION_DATE,
        AT_CD_CUENTA_VOLADO, AT_DS_REVENUE_CONCEPT_3_GROUPED)
    FROM '{1}{4}'
    iam_role 'arn:aws:iam::123456789012:role/company-redshift-role'
    region 'eu-west-1'
    DELIMITER '|' GZIP
    DATEFORMAT 'auto'
    TIMEFORMAT 'auto'
    IGNOREHEADER 1
    REMOVEQUOTES
    NULL AS ''
;