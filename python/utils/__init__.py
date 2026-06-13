import os
from pathlib import Path

from vysession.vy_session import AutoRefreshSession

PROJECT_PATH = Path(__file__).parents[2]

CONFIG_FOLDER = "config"
LOG_FOLDER = "log"
DATA_FOLDER = "data"
QUERY_FOLDER = "query"
JAR_FOLDER = "jar"
MAIL_FOLDER = "mail"

env = os.getenv("env")
if env is None:
    raise ValueError("env must be defined")

local = bool(os.getenv('local', False))

CONFIG_FILE = {'sync_dim_fee_type': "sync_dim_fee_type.cfg"}

if local:
    AutoRefreshSession(
        "arn:aws:iam::123456789012:role/commercial-salesdatamart-ancillaries-k8s-r",
        role_mode=False
    ).Session()
