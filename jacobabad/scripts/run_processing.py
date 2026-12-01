# scripts/run_processing.py
# Download the configured Sentinel-1 scenes from CDSE and process them to
# gamma-naught RTC with pyroSAR/SNAP. Requires SNAP and CDSE credentials
# (CDSE_USER / CDSE_PASSWORD in config/.env).
# Run from the case-study root: python scripts/run_processing.py
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.utils.config import load_config  # noqa: E402
from src.pipeline.download import run_download  # noqa: E402
from src.pipeline.process import run_processing  # noqa: E402

config = load_config()
inventory = run_download(config)
run_processing(inventory, config)
