# ETL Airline Ancillary Revenue — Sales Data Mart

Python ETL pipeline that replicates ancillary revenue dimension data from an airline's ODS (Navitaire reservation system) into an Amazon Redshift data warehouse. Also includes a generic replication framework for incremental table sync from MSSQL sources. Orchestrated via Apache Airflow on Kubernetes.

---

## Architecture Overview

```
  ┌──────────────────────────────────────────────────────┐
  │  ODS Source (Navitaire MSSQL)                        │
  │  - DIM_FEE_TYPE table                               │
  │  - Treatment / TreatmentDistinctRanked tables       │
  │  - TreatmentProductRanked / InputParameterPivot     │
  └──────────────────────────────────────────────────────┘
                    │
                    │  SQL extract → pandas DataFrame
                    ▼
  ┌──────────────────────────────────────────────────────┐
  │  Python ETL (pandas)                                 │
  │  - Type casting & null handling                      │
  │  - gzip CSV serialization                            │
  └──────────────────────────────────────────────────────┘
                    │
                    │  boto3 upload
                    ▼
  ┌──────────────────────────────────────────────────────┐
  │  AWS S3 Data Lake (staging area)                     │
  │  s3://company-data-lake-{env}/commercial/            │
  │  salesdatamart/ancillaries-k8s/                      │
  └──────────────────────────────────────────────────────┘
                    │
                    │  Redshift COPY (IAM role)
                    ▼
  ┌──────────────────────────────────────────────────────┐
  │  Amazon Redshift                                     │
  │  ├── ancillary_revenue.tmp_dim_feetype  (staging)   │
  │  ├── ancillary_revenue.dim_feetype      (final)     │
  │  └── navitaire.*                        (replicated) │
  └──────────────────────────────────────────────────────┘

  Orchestration: Apache Airflow → KubernetesPodOperator → EKS
  Monitoring:    Datadog + Elasticsearch
```

---

## Step-by-step execution

### Step 1 — DIM_FEE_TYPE sync (`python/etl/sync_dim_fee_type.py`)

Entry point: `python/sync_dim_fee_type_main.py`

Syncs the fee-type dimension from the ODS to Redshift. This dimension classifies ancillary fees (seat upgrades, baggage, meals, priority boarding, etc.) by type and treatment.

**Flow:**

1. **Extract** — Query ODS MSSQL using `query/sql/execute/dim_fee_type.sql`
   - Pulls from `Vueling_data_master.dbo.DIM_FEE_TYPE`
   - Returns all active fee types with their attributes

2. **Upload to S3** — Serialize DataFrame as gzip CSV, upload to:
   `s3://company-data-lake-{env}/commercial/salesdatamart/ancillaries-k8s/sync_dim_fee_type/`

3. **COPY into Redshift temp table** — Run `query/redshift/copy/copy_tmp_dim_feetype.sql`:
   ```sql
   COPY ancillary_revenue.tmp_dim_feetype
   FROM 's3://company-data-lake-{env}/.../{file}.csv.gz'
   IAM_ROLE 'arn:aws:iam::${account}:role/company-redshift-role'
   FORMAT AS CSV GZIP IGNOREHEADER 1;
   ```

4. **Truncate + Insert final table** — Runs `query/redshift/truncate/truncate_dim_feetype.sql` then `query/redshift/insert/insert_dim_feetype.sql` to swap staging → production table atomically.

**Configuration** (`config/sync_dim_fee_type.cfg`):
```ini
[QUERY]
ODS_SQL = sql/execute/dim_fee_type.sql
[REDSHIFT]
TMP_TABLE = ancillary_revenue.tmp_dim_feetype
FINAL_TABLE = ancillary_revenue.dim_feetype
[S3]
PATH = commercial/salesdatamart/ancillaries-k8s/sync_dim_fee_type/
```

---

### Step 2 — Generic replication framework (`python/etl/replication.py`)

Entry point: `python/main_replication.py`

A reusable incremental replication engine that syncs any MSSQL table to Redshift, tracking execution state in a control table.

**Key design: `replication_exec_config` control table**

Each source table has a config row with:
- `last_loaded_id` — the highest primary key successfully loaded
- `table_name`, `schema`, `source_connection`
- `status` — `RUNNING` / `SUCCESS` / `FAILED`

**Flow per table:**

```
1. Read config from salesdatamart.replication_exec_config
        │
        ▼
2. Get new max ID from source (query/replication/get_new_max_id.sql)
   → SELECT MAX(id) WHERE id > last_loaded_id
        │
        ▼
3. Extract new rows from MSSQL
   → query/sql/sql_navitaire/ANAVYDW01/AnalyticsDW/*.sql
        │
        ▼
4. Upload gzip CSV to S3
   → s3://company-data-lake-{env}/.../replication/{table}/{date}.csv.gz
        │
        ▼
5. COPY into Redshift temp table (query/redshift/generic/copy_data_to_temp_table.sql)
        │
        ▼
6. Insert from temp into final table
        │
        ▼
7. Update replication_exec_config: last_loaded_id = new_max_id, status = SUCCESS
```

**Tables replicated** (configured in `config/replication.cfg`):

| Source table | Redshift target |
|---|---|
| `AnalyticsDW.Treatment` | `navitaire.treatment` |
| `AnalyticsDW.TreatmentDistinctRanked` | `navitaire.new_treatmentdistinctranked` |
| `AnalyticsDW.TreatmentProductRanked` | `navitaire.new_treatmentproductranked` |
| `AnalyticsDW.TreatmentInputParameterPivot` | `navitaire.treatment_input_parameter_pivot` |

**Error handling:** On failure, status is set to `FAILED` and the control record is preserved so the next run can resume from the last successful `last_loaded_id`.

---

### Step 3 — Navitaire treatment views (`query/redshift/navitaire/`)

After replication, pre-built SQL views materialize derived treatment dimension tables in Redshift. These run as separate Airflow tasks after the raw replication completes:

- `treatment.sql` — Base treatment classification
- `new_TreatmentDistinctRanked.sql` — Deduped treatment ranking (one row per treatment type)
- `new_TreatmentProductRanked.sql` — Treatment ranking by product
- `treatment_input_parameter_pivot.sql` — Pivoted treatment parameters

Each has a corresponding `create_tmp.sql` that builds a temp staging table before the final swap.

---

## Airflow DAGs (`deploy/dags/`)

| DAG | Schedule | Description |
|---|---|---|
| `...-sync-dim-fee-type` | Daily 07:00 UTC | Dimension sync: DIM_FEE_TYPE ODS → Redshift |
| `...-replication` | Scheduled | Incremental replication: Navitaire tables → Redshift |
| `...-daily-replication` | Daily | Full daily replication cycle with all Navitaire tables |

All DAGs use `KubernetesPodOperator` pattern:
```python
KubernetesPodOperator(
    namespace="airflow-commercial",
    image=f"{account}.dkr.ecr.eu-west-1.amazonaws.com/commercial-salesdatamart-ancillaries-k8s:{environment}",
    service_account_name="commercial-salesdatamart-ancillaries-k8s-sa",
    container_resources=define_capacity("XS_container_resources"),
)
```

Custom semaphore operators (`StartSemaphoreOperator`, `FinishSemaphoreOperator`, `KOSemaphoreOperator`) wrap each DAG to track execution state.

---

## Configuration system

```
config/
├── project.cfg                    # team_name, product_name, project_name
├── secret.cfg                     # AWS Secrets Manager key names
├── sync_dim_fee_type.cfg          # DIM_FEE_TYPE sync config
├── replication.cfg                # Incremental replication table configs
└── mailing.cfg                    # Error notification lists
```

**Secrets** (loaded from AWS Secrets Manager at runtime):
```
ODS_SQLS_HOST, ODS_SQLS_PORT, ODS_SQLS_USER, ODS_SQLS_PASSWORD
NAVITAIRE_SQLS_HOST, NAVITAIRE_SQLS_PORT, NAVITAIRE_SQLS_USER, NAVITAIRE_SQLS_PASSWORD
REDSHIFT_HOST, REDSHIFT_PORT, REDSHIFT_USER, REDSHIFT_PASSWORD, REDSHIFT_DATABASE
S3_AWS_ACCESS_KEY_ID, S3_AWS_SECRET_ACCESS_KEY, AWS_REGION
elastic_log_host, elastic_log_port
```

---

## Infrastructure as code (Terraform)

```
deploy/
├── aws/
│   ├── main.tf                    # IAM policy + role (IRSA) + ECR repository
│   └── permissions/
│       ├── policy.json            # Least-privilege: S3, Secrets Manager, ES
│       └── trust-relationships.json  # EKS OIDC trust
├── kubernetes/
│   └── main.tf                    # ServiceAccount with IRSA annotations
└── datadog/
    ├── main.tf                    # Datadog monitoring dashboard
    └── dashboard.json             # CPU/memory/pod metrics dashboard
```

**IAM policy** (`deploy/aws/permissions/policy.json`) scopes access to:
- S3: `company-data-lake-{env}/commercial/salesdatamart/ancillaries-k8s/*`
- Secrets Manager: `data/commercial/salesdatamart/ancillaries-k8s*`
- Elasticsearch: `company-central-logging` domain

---

## Repository structure

```
python/
├── sync_dim_fee_type_main.py   # Entry point: DIM_FEE_TYPE sync
├── main_replication.py         # Entry point: incremental replication
├── etl/
│   ├── sync_dim_fee_type.py    # DIM_FEE_TYPE ETL logic
│   └── replication.py          # Generic incremental replication engine
└── utils/
    ├── __init__.py             # Config auto-loader + AWS session setup
    └── replication_status.py   # Enum: RUNNING / SUCCESS / FAILED

config/                         # .cfg files per job
query/
├── sql/execute/                # MSSQL source queries
├── sql/sql_navitaire/          # Navitaire-specific source queries
├── redshift/copy/              # Redshift COPY commands (S3 → staging)
├── redshift/insert/            # Insert staging → final table
├── redshift/truncate/          # Truncate queries
├── redshift/generic/           # Reusable templates (copy, truncate)
└── redshift/navitaire/         # Treatment view materialization SQL
    ├── treatment/
    ├── new_TreatmentDistinctRanked/
    ├── new_TreatmentProductRanked/
    └── treatment_input_parameter_pivot/

deploy/
├── dags/                       # Airflow DAGs (3 files)
├── aws/                        # Terraform: IAM + ECR
├── kubernetes/                 # Terraform: K8s RBAC + ServiceAccount
└── datadog/                    # Terraform: monitoring dashboard
```

---

## Running locally

```bash
pip install -r requirements.txt
# vyservices is an internal package — replace with your own AWS client
# pip install --index-url https://${INTERNAL_PYPI_HOST}/simple/ vyservices

export env=dev
export local=true  # uses local AWS credentials instead of IAM role

# Run DIM_FEE_TYPE sync
python python/sync_dim_fee_type_main.py

# Run replication
python python/main_replication.py
```

**Required secrets** (in AWS Secrets Manager at `data/commercial/salesdatamart/ancillaries-k8s`):
```json
{
  "ODS_SQLS_HOST": "...",
  "ODS_SQLS_PORT": "52900",
  "ODS_SQLS_USER": "...",
  "ODS_SQLS_PASSWORD": "...",
  "REDSHIFT_HOST": "...",
  "REDSHIFT_PORT": "5439",
  "REDSHIFT_USER": "...",
  "REDSHIFT_PASSWORD": "...",
  "REDSHIFT_DATABASE": "..."
}
```

---

## Notes

- `vyservices` / `vysession` are internal packages providing AWS Secrets Manager helpers and session management. Replace `from vyservices import ...` with `boto3.client('secretsmanager')` for your own deployment.
- `manifest.json` (IDE database connection metadata) is excluded — it contained internal hostnames, IPs, and database credentials.
- AWS Account IDs and IAM role names have been replaced with placeholder values.
