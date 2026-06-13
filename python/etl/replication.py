import datetime
import json
import logging
import os.path
import time
import uuid
import math

import numpy as np
import pandas as pd
from vyservices.vy_redshift import execute_raw_query as execute_redshift_query, copy_from_s3, \
    get_connection as get_redshift_connection
from vyservices.vy_s3 import copy_from_local_to_s3
from vyservices.vy_sql import get_connection as get_sql_connection, execute_raw_query as execute_sql_query
from vyservices.vy_utils import get_query_file_path, format_file_with_ordered_params, get_data_file_path, create_folder, \
    LOGGER_NAME, get_config_file_path

from utils.replication_status import ExecutionStatus

logger = logging.getLogger(LOGGER_NAME)


class ReplicationService:
    MAX_RETRIES = 2
    SCHEMA = 'salesdatamart'

    EXEC_CONFIG_TABLE = 'replication_exec_config'
    STG_EXEC_CONFIG_TABLE = 'stg_replication_exec_config'
    CONFIG_FILE = get_config_file_path('replication.cfg')
    DEFAULT_CHUNK_SIZE = 500000

    def __init__(self, args):
        self.TOTAL_SLICES = args.total_slices

        self.task = args.task
        self.current_slice = args.slice
        self.schedule = args.schedule

        self.current_date = datetime.datetime.utcnow()
        self.new_max_id = args.max_id

    def generate_metadata(self):
        # TODO: Change to PostgreSQL
        logger.info("Generating Metadata...")
        metadata_df = self.__get_metadata()
        self.__generate_execution_metadata(metadata=metadata_df)

    def __get_metadata(self):
        query = format_file_with_ordered_params(get_query_file_path('replication/get_metadata.sql'),
                                                params=[self.schedule])
        df = execute_redshift_query(query=query)
        logger.info(f"Metadata gathered: {len(df.index)}")
        return df

    def __get_max_last_loaded_id(self, row):
        query = format_file_with_ordered_params(get_query_file_path('replication/get_new_max_id.sql'),
                                                params=[row.filter_fields, row.target_schema, row.target_table])

        if row.target_engine == 'Redshift':  # Redshift
            df = execute_redshift_query(query=query)
        elif row.source_engine == 'MicrosoftSQLServer':  # MicrosoftSQL
            conn = get_sql_connection(server_name=row.source_server, database=row.source_database.upper())
            df = execute_sql_query(query=query, server_name=row.source_server, conn=conn).convert_dtypes()
        else:
            raise NotImplementedError

        result = df['max_id'].iloc[0] if df['max_id'].iloc[0] else row.starting_id

        return int(result)


    def __get__new_max_id(self, row):

        query = format_file_with_ordered_params(get_query_file_path('replication/get_new_max_id.sql'),
                                                params=[row.filter_fields, row.source_schema, row.source_table])

        if row.source_engine == 'MicrosoftSQLServer':  # MicrosoftSQL
            conn = get_sql_connection(server_name=row.source_server, database=row.source_database.upper())
            df = execute_sql_query(query=query, server_name=row.source_server, conn=conn).convert_dtypes()
            return df['max_id'].iloc[0]
        else:
            raise NotImplementedError



    def __generate_row_execution_metadata(self, row):
        conditions = row.filter_fields.split(',')
        freq = json.loads(row.frequency)

        current_dt = datetime.datetime.utcnow().replace(minute=0, second=0, microsecond=0)

        row['start_date'] = current_dt - datetime.timedelta(**freq)
        row['end_date'] = current_dt
        row['last_loaded_id'] = None
        row['new_max_id'] = None

        if len(conditions) == 1:
            if row['filter_field_type'].lower()=='datetime':
                row['where_clause'] = f"{conditions[0]} BETWEEN '{row['start_date']}' AND '{row['end_date']}'"
            elif row['filter_field_type'].lower()=='integer':
                row['last_loaded_id'] = self.__get_max_last_loaded_id(row)
                row['new_max_id'] = self.new_max_id if self.new_max_id != -1 else self.__get__new_max_id(row)
                row['where_clause'] = f"{conditions[0]} >  {row['last_loaded_id']}"
        elif len(conditions) == 2:
            row['where_clause'] = f"{conditions[0]} >= '{row['start_date']} AND {conditions[1]} <= {row['end_date']}"
        else:
            raise NotImplementedError

        return pd.Series(row)

    def __generate_int_execution_df(self, df):

        # Generate load ranges
        try:
            df['last_loaded_id'] = df.apply(lambda x: np.arange(start=x['last_loaded_id'], stop=x['new_max_id'], step=x['chunk_size']), axis=1)
        except TypeError:
            logger.error("At least one table does not have last_loaded_id, use Starting_ID column in config table")
            return None
        final_meta_table = df.explode('last_loaded_id').reset_index(drop=True)

        # Update last_loaded_id and new_max_id for every interval
        final_meta_table['new_max_id'] = final_meta_table['last_loaded_id'].shift(-1)

        max_last_loaded_id = final_meta_table.groupby('id')['last_loaded_id'].transform('max')
        mask = final_meta_table['last_loaded_id'] == max_last_loaded_id
        final_meta_table.loc[mask, 'new_max_id'] = df['new_max_id'].values
        final_meta_table['new_max_id'] = final_meta_table['new_max_id'].astype(np.int64)

        # Generate where_clause column
        where_clause_fn = lambda x: f"{x['filter_fields']} > {x['last_loaded_id']} AND {x['filter_fields']} < {x['new_max_id']}"
        final_meta_table['where_clause'] = final_meta_table.apply(where_clause_fn, axis=1)

        # Assign Slices
        final_meta_table['n_slice'] = final_meta_table.index % self.TOTAL_SLICES

        return final_meta_table

    def __generate_execution_metadata(self, metadata: pd.DataFrame):
        gen_df = metadata.apply(lambda x: self.__generate_row_execution_metadata(x), axis=1)
        gen_df['n_slice'] = gen_df.index % self.TOTAL_SLICES
        gen_df['is_s3'] = False
        gen_df['s3_prefix'] = None
        gen_df['status'] = ExecutionStatus.PENDING.value
        gen_df['retries'] = 0
        gen_df['ts_creation_utc'] = datetime.datetime.utcnow()
        gen_df['ts_modification_utc'] = datetime.datetime.utcnow()
        gen_df['query_num_rows'] = 0
        gen_df['query_elapsed_time'] = 0.0
        gen_df['is_persistent'] = False

        if gen_df['filter_field_type'].iloc[0] == 'integer':
            gen_df = self.__generate_int_execution_df(gen_df)
            if gen_df is None:
                return
        logger.info(f"Rows Generated: {len(gen_df.index)}")

        u = str(uuid.uuid4())
        create_folder(get_data_file_path(u))
        filename = f"{u}.csv.gz"
        columns = ['id', 'start_date', 'end_date', 'where_clause', 'status', 'retries', 'query_num_rows',
                   'query_elapsed_time', 'n_slice', 'is_s3', 's3_prefix', 'is_persistent', 'ts_creation_utc',
                   'ts_modification_utc', 'last_loaded_id', 'new_max_id']
        gen_df[columns].to_csv(get_data_file_path(f'{u}/{filename}'), compression='gzip', sep='|', index=False)

        copy_from_local_to_s3(config_file=self.CONFIG_FILE,
                              config_section='METADATA_EXEC',
                              data_files=[f'{u}/{filename}'])

        conn = get_redshift_connection()

        execute_redshift_query(conn=conn, keep_conn=True,
                               query=format_file_with_ordered_params(
                                   get_query_file_path('replication/create_tmp_exec_metadata.sql'),
                                   params=[self.SCHEMA, self.STG_EXEC_CONFIG_TABLE]))

        copy_from_s3(config_file=self.CONFIG_FILE,
                     config_section='METADATA_EXEC',
                     conn=conn,
                     keep_conn=True, params=[u])

        execute_redshift_query(conn=conn, keep_conn=True,
                               query=format_file_with_ordered_params(
                                   get_query_file_path('replication/insert_exec_config.sql'),
                                   params=[]))

        logger.info("Metadata has been generated successfully.")

    def get_execution_metadata(self) -> pd.DataFrame:
        # TODO: Gather from postgreSQL
        return execute_redshift_query(
            format_file_with_ordered_params(get_query_file_path('replication/get_execution_metadata.sql'),
                                            params=[self.current_slice, self.schedule]))

    @staticmethod
    def __get_query(row):
        query_path_parent = 'sql' if 'sql' in row.source_engine.lower() else row.source_engine.lower()
        query_path = get_query_file_path(
            f"{query_path_parent}/{row.source_server.lower()}/{row.source_database}/{row.source_schema}/{row.source_table}.sql")
        return format_file_with_ordered_params(filepath=query_path, params=[row.where_clause])

    @staticmethod
    def update_field(final_table: str, set_statement: str, from_statement: str, where_statement: str):
        query = format_file_with_ordered_params(get_query_file_path("replication/update_execution.sql"),
                                                    params=[f"{final_table}", set_statement, from_statement,
                                                        where_statement])
        execute_redshift_query(query=query)

    def __gather_data_from_source(self, row):
        query = self.__get_query(row)

        if row.source_engine == 'MicrosoftSQLServer':  # MicrosoftSQL
            conn = get_sql_connection(server_name=row.source_server, database=row.source_database.upper())
            return execute_sql_query(query=query, server_name=row.source_server, conn=conn).convert_dtypes()
        else:
            raise NotImplementedError

    def load_data_to_target(self, exec_df: pd.DataFrame):

        for index, row in exec_df.iterrows():
            logger.info(
                f"Loading Table ({index}/{len(exec_df.index)})\nMetadata ID: {row.id}"
                f"\nSource: {row.source_server}/{row.source_database}/{row.source_schema}/{row.source_table}"
                f"\nTarget: {row.target_server}/{row.target_database}/{row.target_schema}/{row.target_table}")

            if row.last_loaded_id:
                where_statement = f"id={row.id} AND last_loaded_id='{row.last_loaded_id}' AND new_max_id='{row.new_max_id}'"
            else:
                where_statement = f"id={row.id} AND start_date='{row.start_date}' AND end_date='{row.end_date}'"

            try:
                self.update_field(final_table=f"{self.SCHEMA}.{self.EXEC_CONFIG_TABLE}",
                                  set_statement=f"status='{ExecutionStatus.IN_PROGRESS.value}',ts_modification_utc='{datetime.datetime.utcnow()}'",
                                  from_statement=f"{self.SCHEMA}.{self.EXEC_CONFIG_TABLE}",
                                  where_statement=where_statement)

                # GATHER DATA
                if row.s3_prefix is None:
                    logger.info("Requires gather process.")
                    t0 = time.time()
                    df = self.__gather_data_from_source(row=row)
                    t1 = time.time() - t0
                    # df = pd.read_csv(get_data_file_path('sample.csv'))
                    prefix = f"/{row.source_server}/{row.source_database}/{row.source_schema}/{row.source_table}/" \
                             f"{row.start_date.year}/{row.start_date.month}/{row.start_date.day}" \
                             f"/{row.start_date.hour}"

                    create_folder(get_data_file_path(prefix))

                    if row.last_loaded_id:
                        filename = f"{row.source_table}_{row.last_loaded_id}_{row.new_max_id}.csv.gz"
                    else:
                        filename = f"{row.source_table}.csv.gz"

                    # CREATE FILE
                    df.to_csv(get_data_file_path(os.path.join(prefix, filename)), compression='gzip', sep='|',
                              index=False)

                    # COPY FROM LOCAL TO S3
                    copy_from_local_to_s3(config_file=self.CONFIG_FILE,
                                          config_section=f'{row.target_schema.upper()}_{row.target_table.upper()}',
                                          data_files=[f"{prefix}/{filename}"])

                    row.s3_prefix = prefix

                    set_statement = f"ts_modification_utc='{datetime.datetime.utcnow()}',is_s3=true, s3_prefix='{row.s3_prefix}',query_elapsed_time={t1},query_num_rows={len(df.index)}"

                    if row.target_engine == 'S3':
                        set_statement += f"status='{ExecutionStatus.OK.value}'"

                    self.update_field(final_table=f"{self.SCHEMA}.{self.EXEC_CONFIG_TABLE}",
                                      set_statement=set_statement,
                                      from_statement=f"{self.SCHEMA}.{self.EXEC_CONFIG_TABLE}",
                                      where_statement=where_statement)

                # REDSHIFT
                if row.target_engine == 'Redshift':
                    redshift_conn = get_redshift_connection()

                    # CREATE TMP TABLE
                    execute_redshift_query(conn=redshift_conn, keep_conn=True, query=format_file_with_ordered_params(
                        get_query_file_path(
                            f"{row.target_engine.lower()}/{row.target_schema}/{row.target_table}/create_tmp.sql"),
                        params=[]))

                    # COPY TO TMP TABLE
                    copy_from_s3(config_file=self.CONFIG_FILE,
                                 config_section=f'{row.target_schema.upper()}_{row.target_table.upper()}',
                                 conn=redshift_conn,
                                 keep_conn=True, params=[row.s3_prefix])

                    # INCREMENTAL LOAD
                    execute_redshift_query(conn=redshift_conn, query=format_file_with_ordered_params(
                        get_query_file_path(
                            f"{row.target_engine.lower()}/{row.target_schema}/{row.target_table}/{row.target_table}.sql"),
                        params=[]))

                    self.update_field(final_table=f"{self.SCHEMA}.{self.EXEC_CONFIG_TABLE}",
                                      set_statement=f"status='{ExecutionStatus.OK.value}',ts_modification_utc='{datetime.datetime.utcnow()}',is_persistent=true",
                                      from_statement=f"{self.SCHEMA}.{self.EXEC_CONFIG_TABLE}",
                                      where_statement=where_statement)

            except Exception as ex:
                logger.error(ex)
                self.update_field(final_table=f"{self.SCHEMA}.{self.EXEC_CONFIG_TABLE}",
                                  set_statement=f"status='{ExecutionStatus.PENDING.value if row.retries < self.MAX_RETRIES else ExecutionStatus.FAILED.value}',ts_modification_utc='{datetime.datetime.utcnow()}',retries={row.retries + 1}",
                                  from_statement=f"{self.SCHEMA}.{self.EXEC_CONFIG_TABLE}",
                                  where_statement=where_statement)

    def run(self):
        if self.task == 'generate_metadata':
            self.generate_metadata()

        elif self.task == 'gather_data':
            logger.info(f"Current Slice: {self.current_slice}")
            exec_df = self.get_execution_metadata()
            logger.info(f"Total rows to gather: {len(exec_df.index)}")
            self.load_data_to_target(exec_df=exec_df)
