# scripts/check_scenes.py
# Check Sentinel-1 scene availability on the Copernicus Data Space catalogue
# for the pre/post dates and orbit direction in config/pipeline_config.yaml.
# Catalogue search needs no credentials.
# Run from the case-study root: python scripts/check_scenes.py

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.utils.config import load_config
from src.pipeline.download import search_scene


def main():
    config = load_config()
    bbox = config["study_area"]["processing_bbox"]
    direction = config["scenes"].get("orbit_direction", "DESCENDING")
    print(f"Checking {direction} Sentinel-1 scenes over {bbox}\n")

    all_found = True
    for role in ("pre", "post"):
        for date_str in config["scenes"][role]:
            product = search_scene(bbox, date_str, direction, config)
            if product:
                size_mb = product.get("ContentLength", 0) / (1024 * 1024)
                print(f"[OK]      {role} {date_str}: {product['Name']} ({size_mb:.0f} MB)")
            else:
                print(f"[MISSING] {role} {date_str}: no {direction} scene found")
                all_found = False

    print("\nAll scenes available." if all_found
          else "\nAdjust dates or orbit direction in the config and retry.")


if __name__ == "__main__":
    main()
