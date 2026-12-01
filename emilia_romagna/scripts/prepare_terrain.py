# scripts/prepare_terrain.py
# Build the slope mask from SNAP-cached SRTM 1-arc-second tiles.
# run_analysis.py does this automatically if the mask is missing.
# Run from the case-study root: python scripts/prepare_terrain.py
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.pipeline.terrain import build_slope_mask  # noqa: E402
from src.utils.config import load_config  # noqa: E402

config = load_config()
print("Building slope mask from SRTM tiles...")
build_slope_mask(config)
print("Done.")
