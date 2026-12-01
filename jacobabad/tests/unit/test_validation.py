import numpy as np
import pytest
from src.pipeline.validate import compute_metrics


def test_compute_metrics_perfect_prediction():
    pred = np.array([[1, 1, 0], [0, 1, 0]], dtype=np.uint8)
    ref = pred.copy()
    m = compute_metrics(pred, ref)
    assert m["iou"] == 1.0
    assert m["precision"] == 1.0
    assert m["recall"] == 1.0
    assert m["f1"] == 1.0


def test_compute_metrics_no_overlap():
    pred = np.array([[1, 0], [0, 0]], dtype=np.uint8)
    ref = np.array([[0, 1], [0, 0]], dtype=np.uint8)
    m = compute_metrics(pred, ref)
    assert m["iou"] == 0.0
    assert m["precision"] == 0.0
    assert m["recall"] == 0.0


def test_compute_metrics_known_values():
    # TP=1 (top-left), FP=1 (top-right), FN=1 (bottom-left)
    pred = np.array([[1, 1], [0, 0]], dtype=np.uint8)
    ref = np.array([[1, 0], [1, 0]], dtype=np.uint8)
    m = compute_metrics(pred, ref)
    assert m["iou"] == pytest.approx(1 / 3, abs=0.001)
    assert m["precision"] == pytest.approx(0.5, abs=0.001)
    assert m["recall"] == pytest.approx(0.5, abs=0.001)
    assert m["f1"] == pytest.approx(0.5, abs=0.001)
    assert m["tp"] == 1
    assert m["fp"] == 1
    assert m["fn"] == 1


def test_compute_metrics_empty_prediction():
    pred = np.zeros((10, 10), dtype=np.uint8)
    ref = np.ones((10, 10), dtype=np.uint8)
    m = compute_metrics(pred, ref)
    assert m["iou"] == 0.0
    assert m["recall"] == 0.0
    assert m["precision"] == 0.0


def test_compute_metrics_empty_reference():
    pred = np.ones((10, 10), dtype=np.uint8)
    ref = np.zeros((10, 10), dtype=np.uint8)
    m = compute_metrics(pred, ref)
    assert m["iou"] == 0.0
    assert m["precision"] == 0.0


def test_compute_metrics_area_ha():
    # 20m pixels → 400m² = 0.04 ha each
    pred = np.zeros((5, 5), dtype=np.uint8)
    ref = np.zeros((5, 5), dtype=np.uint8)
    pred[0, :] = 1  # 5 FP
    pred[1, :] = 1  # 5 TP
    ref[1, :] = 1   # 5 TP
    ref[2, :] = 1   # 5 FN
    m = compute_metrics(pred, ref)
    # detected = TP + FP = 10 pixels × 0.04 ha = 0.4 ha
    assert m["detected_area_ha"] == pytest.approx(0.4, abs=0.001)
    # reference = TP + FN = 10 pixels × 0.04 ha = 0.4 ha
    assert m["reference_area_ha"] == pytest.approx(0.4, abs=0.001)


def test_compute_metrics_respects_evaluation_mask():
    # FP outside the evaluation mask must not be counted
    pred = np.array([[1, 1, 1]], dtype=np.uint8)
    ref = np.array([[1, 0, 0]], dtype=np.uint8)
    mask = np.array([[True, True, False]])
    m = compute_metrics(pred, ref, eval_mask=mask)
    assert m["tp"] == 1 and m["fp"] == 1
    assert m["iou"] == pytest.approx(0.5, abs=0.001)


def test_otsu_threshold_separates_two_populations():
    from src.pipeline.validate import otsu_threshold
    rng = np.random.default_rng(0)
    low, high = rng.normal(1.0, 0.5, 5000), rng.normal(9.0, 1.0, 2000)
    t = otsu_threshold(np.concatenate([low, high]))
    # Any value in the gap between the populations is a valid Otsu split
    assert np.mean(low > t) < 0.01
    assert np.mean(high < t) < 0.01


def test_load_reference_drops_flood_traces(tmp_path):
    import geopandas as gpd
    from shapely.geometry import box
    from src.pipeline.validate import load_reference
    gdf = gpd.GeoDataFrame(
        {"event_type": ["5-Flood", "5-Flood"], "notation": ["Flooded area", "Flood trace"]},
        geometry=[box(0, 0, 1, 1), box(2, 2, 3, 3)], crs="EPSG:4326")
    path = tmp_path / "ref.gpkg"
    gdf.to_file(path)
    out = load_reference(str(path), "EPSG:32632")
    assert len(out) == 1
    assert out.iloc[0]["notation"] == "Flooded area"


def test_update_config_threshold_preserves_rest_of_file(tmp_path):
    from src.pipeline.validate import update_config_threshold
    cfg = tmp_path / "cfg.yaml"
    original = "# comment kept\nchange_detection:\n  threshold_db: 1.5\n  mode: directional_decrease\n"
    cfg.write_text(original, encoding="utf-8")
    update_config_threshold(7.2934, str(cfg))
    text = cfg.read_text(encoding="utf-8")
    assert "threshold_db: 7.293" in text
    assert text.replace("7.293", "1.5") == original
