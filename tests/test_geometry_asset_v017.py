
import json
from pathlib import Path

def _asset():
    p=Path(__file__).parents[1]/"src"/"fuelpricesau"/"data"/"au_states_abs_asgs2026_100m.geojson"
    return json.loads(p.read_text())

def test_abs_geometry_asset_has_eight_primary_jurisdictions():
    d=_asset(); codes={f["properties"]["code"] for f in d["features"]}
    assert codes==set("12345678")

def test_abs_geometry_asset_records_provenance():
    m=_asset()["fpa_metadata"]
    assert "ABS" in m["source"] or "Australian Bureau of Statistics" in m["source"]
    assert m["source_file"]=="STE_2026_AUST_SHP_GDA2020.zip"
    assert "100 metres" in m["simplification"]

def test_geometry_asset_is_compact_enough_for_local_packaging():
    p=Path(__file__).parents[1]/"src"/"fuelpricesau"/"data"/"au_states_abs_asgs2026_100m.geojson"
    assert p.stat().st_size < 5_000_000
