import logging

from pathlib import Path

import pandas as pd
from vyservices import vy_sql, vy_s3, vy_redshift
from vyservices.vy_utils import LOGGER_NAME, get_data_file_path, create_folder

from utils import CONFIG_FILE

logger = logging.getLogger(LOGGER_NAME)

def gather_data() -> pd.DataFrame:
    """
    Gather  DIM_FEE_TYPE from ODS.
    :return: Dataframe that contains all the data gathered.
    """
    try:
        return vy_sql.execute_query(config_file=CONFIG_FILE.get('sync_dim_fee_type'),
                                    config_section='GATHER_DATA')
    except Exception as ex:
        logger.error(ex)
        raise

def copy_data(df: pd.DataFrame, filename: str = 'sync_dim_fee_type.gzip'):
    """
    Copy the data to stage and final table.
    :param df:
    :param filename: The name of the file that we saved the data.
    :return:
    """
    try:
        filename = f"{filename}.gzip"

        create_folder(get_data_file_path(''))
        df.to_csv(get_data_file_path(filename), compression='gzip', sep='|', index=False)

        logger.info("The Redshift connection has been created successfully.")

        # Load local data to S3
        vy_s3.copy_from_local_to_s3(config_file=CONFIG_FILE.get('sync_dim_fee_type'),
                                    config_section='LOCAL_TO_S3',
                                    data_files=filename)

        # Create connection
        conn = vy_redshift.get_connection()

        # Create TMP table and copy the data from S3
        vy_redshift.copy_from_s3(config_file=CONFIG_FILE.get('sync_dim_fee_type'),
                                 config_section='COPY_DATA_TO_TMP',
                                 params=[filename], conn=conn, keep_conn=True)

        # Truncate final table
        vy_redshift.execute_query(config_file=CONFIG_FILE.get('sync_dim_fee_type'),
                                  config_section='TRUNCATE_DIM_FEE_TYPE',
                                  conn=conn, keep_conn=True)

        # Insert data from temporal table
        vy_redshift.execute_query(config_file=CONFIG_FILE.get('sync_dim_fee_type'),
                                  config_section='INSERT_DIM_FEE_TYPE',
                                  conn=conn)
    except Exception as ex:
        logger.error(ex)
        raise

def main():
    data = gather_data()

    if not data.empty:
        copy_data(df=data)