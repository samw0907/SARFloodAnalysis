# src/utils/config.py
import os
import yaml
from dotenv import load_dotenv

# Load environment variables (CDSE / AWS credentials) from config/.env if present
load_dotenv(dotenv_path="config/.env")

# Config entries that hold local filesystem paths and may use "~"
_EXPAND_PATHS = [("terrain", "srtm_dir"), ("paths", "snap_aux")]


def load_config(path="config/pipeline_config.yaml"):
    """Load the pipeline config as a dictionary, expanding '~' in local tool paths."""
    with open(path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    for section, key in _EXPAND_PATHS:
        value = config.get(section, {}).get(key)
        if isinstance(value, str):
            config[section][key] = os.path.expanduser(value)
    return config


def get_cdse_credentials():
    """Return CDSE credentials from environment."""
    user = os.getenv("CDSE_USER")
    password = os.getenv("CDSE_PASSWORD")
    if not user or not password:
        raise EnvironmentError("CDSE_USER or CDSE_PASSWORD not set in environment")
    return user, password


def get_aws_credentials():
    """Return AWS credentials from environment."""
    key = os.getenv("AWS_ACCESS_KEY_ID")
    secret = os.getenv("AWS_SECRET_ACCESS_KEY")
    region = os.getenv("AWS_DEFAULT_REGION")
    if not key or not secret:
        raise EnvironmentError("AWS credentials not set in environment")
    return key, secret, region
