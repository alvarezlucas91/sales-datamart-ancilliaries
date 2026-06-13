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
from airflow.models.param import Param
from airflow.operators.python_operator import BranchPythonOperator
from airflow.operators.empty import EmptyOperator
from airflow.utils.task_group import TaskGroup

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

def enable_gather(gather_param):
    if eval(gather_param):
        return "gather_continue"
    else:
        return "dummy_gather"

def enable_meta(meta_param):
    if eval(meta_param):
        return "salesdatamart-ancillaries-task-generate-metadata" # Added task_id
    else:
        return "dummy_meta"


environment = Variable.get("env")
account = Variable.get("account")

schedule = '10 9 * * *'
N_PODS = Variable.get('SALES_PERFORMANCE_CONCURRENCY_PODS')

with models.DAG(
        dag_id=Path(__file__).stem,
        max_active_runs=1,
        default_args=default_args,
        schedule_interval=None if environment == "dev" else schedule,
        tags=["commercial", "salesdatamart", "ancillaries-k8s", "ods-nav"],
        catchup=False,
        params={"generate_metadata": Param('True', enum=['True', 'False']), # Added params generate_metadata and gather_data to decide workflow
                "gather_data": Param('True', enum=['True', 'False'])
}
) as dag:
    start = StartSemaphoreOperator(task_id="start", dag=dag)

    enable_meta = BranchPythonOperator(
        task_id="enable_meta",
        python_callable=enable_meta,
        dag=dag,
        op_args=['{{params.generate_metadata}}'],
        provide_context=True
    )

    enable_gather = BranchPythonOperator(
        task_id="enable_gather",
        python_callable=enable_gather,
        dag=dag,
        op_args=['{{params.gather_data}}'],
        provide_context=True,
        trigger_rule="none_failed" # added trigger rule
    )

    dummy_meta = EmptyOperator(
        task_id='dummy_meta',
        dag=dag
    )

    gather_continue = EmptyOperator(
        task_id='gather_continue',
        dag=dag
    )

    dummy_gather = EmptyOperator(
        task_id='dummy_gather',
        dag=dag
    )

    generate_metadata = KubernetesPodOperator(
        task_id="salesdatamart-ancillaries-task-generate-metadata",
        name=Path(__file__).stem,
        namespace="airflow-commercial",
        image=f"{account}.dkr.ecr.eu-west-1.amazonaws.com/commercial-salesdatamart-ancillaries-k8s:{environment}",
        image_pull_secrets=[k8s_models.V1LocalObjectReference("ecr-auth")],
        image_pull_policy="Always",
        arguments=["main_replication.py", "-t", 'generate_metadata', '-s', '0', '-sh', f'{schedule}', '-ts',
                   str(N_PODS)],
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
        trigger_rule='none_failed' # All parents executions are finished or skipped
    )

    start >> enable_meta >> generate_metadata >> enable_gather >> dummy_gather >> [finish, ko]
    start >> enable_meta >> dummy_meta >> enable_gather

    with TaskGroup(group_id="concurrent_gather") as gather_group:
        for i in range(int(N_PODS)):
            gather_data = KubernetesPodOperator(
                task_id=f"salesdatamart-ancillaries-gather-data-{i}",
                name=Path(__file__).stem,
                namespace="airflow-commercial",
                image=f"{account}.dkr.ecr.eu-west-1.amazonaws.com/commercial-salesdatamart-ancillaries-k8s:{environment}",
                image_pull_secrets=[k8s_models.V1LocalObjectReference("ecr-auth")],
                image_pull_policy="Always",
                arguments=["main_replication.py", "-t", 'gather_data', '-s', str(i), '-sh', f'{schedule}', '-ts',
                           str(N_PODS)],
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
    enable_gather >> gather_continue >> gather_group >> [finish, ko]