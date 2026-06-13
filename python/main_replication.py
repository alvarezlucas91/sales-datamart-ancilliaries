import argparse
import os
import time

from vyservices.vy_utils import LOGGER_NAME, get_logger

from etl.replication import ReplicationService

logger = get_logger(LOGGER_NAME)

if __name__ == '__main__':
    logger.info(f"Env: {os.getenv('env')} | Local: {os.getenv('local')}")
    t0 = time.time()

    parse = argparse.ArgumentParser()
    parse.add_argument('-t', '--task', choices=['generate_metadata', 'gather_data'], required=True)
    parse.add_argument('-s', '--slice', type=int, default=0)
    parse.add_argument('-sh', '--schedule', required=True)
    parse.add_argument('-ts', '--total_slices', type=int, default=1)
    parse.add_argument('-maxid', '--max_id', type=int, default=-1)

    args = parse.parse_args()
    logger.info(f"Process Arguments: {args.__dict__}")

    try:

        logger.info(f"Start Replication Services. Task: {args.task}")
        r = ReplicationService(args=args)
        r.run()
    except Exception as ex:
        logger.error(ex)
        raise
    finally:
        logger.info(f"End Replication Services. Task: {args.task}. It takes {time.time() - t0}")
