from datetime import datetime, timedelta
from pathlib import Path

import pendulum
from airflow import models
from airflow.models import Variable
from airflow.providers.cncf.kubernetes.operators.kubernetes_pod import (
    KubernetesPodOperator,
)
from finishSemaphoreOperator import FinishSemaphoreOperator
from koSemaphoreOperator import KOSemaphoreOperator
from kubernetes.client import models as k8s_models
from startSemaphoreOperator import StartSemaphoreOperator

local_tz = pendulum.timezone("Europe/Madrid")

default_args = {
    "owner": "sales",
    "depends_on_past": False,
    "start_date": datetime.now(tz=local_tz) - timedelta(days=1),
    "email": [],
    "email_on_failure": "",
    "email_on_retry": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=10),
}


def define_capacity(capacity):
    resources = Variable.get(capacity, deserialize_json=True)
    return k8s_models.V1ResourceRequirements(limits=resources["limits"], requests=resources["requests"])


environment = Variable.get("env")
account = Variable.get("account")

schedule = '0 * * * *'
NUM_SLICES = Variable.get('SALES_PERFORMANCE_CONCURRENCY_REPLICATION_HOURLY')

with models.DAG(
        dag_id=Path(__file__).stem,
        max_active_runs=1,
        default_args=default_args,
        schedule_interval=None if environment == "dev" else schedule,
        tags=["commercial", "salesdatamart", "ancillaries-k8s", "ods-nav"],
        catchup=False
) as dag:
    start = StartSemaphoreOperator(task_id="start", dag=dag)

    generate_metadata = KubernetesPodOperator(
        task_id="salesdatamart-ancillaries-task-generate-metadata",
        name=Path(__file__).stem,
        namespace="airflow-commercial",
        image=f"{account}.dkr.ecr.eu-west-1.amazonaws.com/commercial-salesdatamart-ancillaries-k8s:{environment}",
        image_pull_secrets=[k8s_models.V1LocalObjectReference("ecr-auth")],
        image_pull_policy="Always",
        arguments=["main_replication.py", "-t", 'generate_metadata', '-s', '0', '-sh', f'{schedule}', '-ts',
                   str(NUM_SLICES)],
        env_vars={
            "env": Variable.get("env"),
            "id_exec": "{{ ti.xcom_pull('start', key='id_exec') }}",
            "id_job": "{{ ti.xcom_pull('start', key='id_job') }}",
            "id_dag": "{{ dag.dag_id }}",
            "id_task": "{{ task.task_id }}",
        },
        labels={"app.kubernetes.io/component": "{{ task.task_id }}",
                "tags.datadoghq.com/service": "commercial-salesdatamart-ancillaries-k8s",
                "tags.datadoghq.com/env": environment},
        container_resources=define_capacity("S_container_resources"),
        startup_timeout_seconds=1000,
        get_logs=True,
        in_cluster=True,
        service_account_name="commercial-salesdatamart-ancillaries-k8s-sa",
    )

    ko = KOSemaphoreOperator(task_id="ko", dag=dag, trigger_rule="one_failed")
    finish = FinishSemaphoreOperator(
        task_id="finish",
        dag=dag,
    )

    for i in range(int(NUM_SLICES)):
        gather_data = KubernetesPodOperator(
            task_id=f"salesdatamart-ancillaries-gather-data-{i}",
            name=Path(__file__).stem,
            namespace="airflow-commercial",
            image=f"{account}.dkr.ecr.eu-west-1.amazonaws.com/commercial-salesdatamart-ancillaries-k8s:{environment}",
            image_pull_secrets=[k8s_models.V1LocalObjectReference("ecr-auth")],
            image_pull_policy="Always",
            arguments=["main_replication.py", "-t", 'gather_data', '-s', str(i), '-sh', f'{schedule}', '-ts',
                       str(NUM_SLICES)],
            env_vars={
                "env": Variable.get("env"),
                "id_exec": "{{ ti.xcom_pull('start', key='id_exec') }}",
                "id_job": "{{ ti.xcom_pull('start', key='id_job') }}",
                "id_dag": "{{ dag.dag_id }}",
                "id_task": "{{ task.task_id }}",
            },
            labels={"app.kubernetes.io/component": "{{ task.task_id }}",
                    "tags.datadoghq.com/service": "commercial-salesdatamart-ancillaries-k8s",
                    "tags.datadoghq.com/env": environment},
            container_resources=define_capacity("XLplus_container_resources"),  # UPDATE SIZE ERROR = 137 x2
            startup_timeout_seconds=1000,
            get_logs=True,
            in_cluster=True,
            service_account_name="commercial-salesdatamart-ancillaries-k8s-sa",
        )

        start >> generate_metadata >> gather_data >> [finish, ko]
