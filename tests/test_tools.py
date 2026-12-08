from pathlib import Path

import pytest

from fhir_mcp import tools
from fhir_mcp.store import LocalStore

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def store():
    return LocalStore(ROOT / "data" / "sample_bundle.json")


def test_search_patients_by_partial_name(store):
    res = tools.search_patients(store, "gom")
    assert [p["id"] for p in res] == ["p002"]
    assert res[0]["age"] == 54


def test_search_all_patients(store):
    assert len(tools.search_patients(store)) == 4


def test_latest_vitals_flags_abnormal(store):
    res = tools.get_vitals(store, "p001")
    by_name = {v["vital"]: v for v in res["vitals"]}
    assert by_name["spo2"]["value"] == 88 and by_name["spo2"]["flag"] == "LOW"
    assert by_name["temperature"]["flag"] == "HIGH"
    assert set(res["abnormal"]) == {"heart_rate", "spo2", "systolic_bp", "diastolic_bp", "temperature", "respiratory_rate"}


def test_vitals_history(store):
    res = tools.get_vitals(store, "p002", latest_only=False)
    assert len(res["vitals"]) == 18
    assert res["abnormal"] == []


def test_unknown_patient(store):
    assert "error" in tools.get_vitals(store, "nope")
    assert "error" in tools.get_medications(store, "nope")


def test_find_abnormal_spo2(store):
    res = tools.find_abnormal_vitals(store, "spo2")
    assert [r["patient"]["id"] for r in res] == ["p001"]


def test_find_abnormal_heart_rate_low(store):
    res = tools.find_abnormal_vitals(store, "heart_rate")
    ids = {r["patient"]["id"]: r["abnormal"][0]["flag"] for r in res}
    assert ids == {"p001": "HIGH", "p004": "LOW"}


def test_find_abnormal_rejects_unknown_vital(store):
    with pytest.raises(ValueError):
        tools.find_abnormal_vitals(store, "glucose")


def test_medications_active_vs_all(store):
    active = tools.get_medications(store, "p004")["medications"]
    assert [m["medication"] for m in active] == ["Atenolol 50 mg PO daily"]
    all_meds = tools.get_medications(store, "p004", status="all")["medications"]
    assert len(all_meds) == 2


def test_hl7_to_fhir():
    msg = (ROOT / "data" / "sample_oru.hl7").read_text()
    res = tools.hl7_to_fhir(msg)
    assert res["patient_id"] == "p005"
    assert res["patient_name"] == "Ana Castro"
    assert len(res["observations"]) == 4  # the ST alarm OBX is skipped with a warning
    assert any("ST" in w for w in res["warnings"])
    spo2 = next(o for o in res["observations"] if o["code"]["coding"][0]["code"] == "59408-5")
    assert spo2["valueQuantity"]["value"] == 89
    assert spo2["interpretation_flag"] == "LOW"
    assert spo2["effectiveDateTime"] == "2026-12-01T14:30:00Z"
    assert spo2["code"]["coding"][0]["system"] == "http://loinc.org"


def test_hl7_rejects_non_hl7():
    with pytest.raises(ValueError):
        tools.hl7_to_fhir("hello")
