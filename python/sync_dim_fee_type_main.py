from etl.sync_dim_fee_type import main
import os
from vyservices.vy_utils import get_logger, LOGGER_NAME

logger = get_logger(LOGGER_NAME)

if __name__ == '__main__':
    try:
        logger.info(f"ENV: env:{os.getenv('env')}, local:{os.getenv('local')}, aws_profile:{os.getenv('AWS_PROFILE')}")
        logger.info("START : SYNC DIM FEE TYPE")
        main()
        logger.info("END: SYNC DIM FEE TYPE")
    except Exception as ex:
        logger.error(ex)
        raise