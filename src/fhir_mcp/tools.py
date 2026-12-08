"""Tool logic, kept separate from the MCP layer so it can be unit-tested and evaluated directly."""
from __future__ import annotations

from .clinical import NAME_TO_LOINC, VITALS, flag, obs_loinc
from .hl7 import parse_oru
from .store import FHIRStore, patient_name


def _age(birth_date: str, today: str = "2026-12-01") -> int | None:
    try:
        by, bm, bd = map(int, birth_date.split("-"))
        ty, tm, td = map(int, today.split("-"))
    except (ValueError, AttributeError):
        return None
    return ty - by - ((tm, td) < (bm, bd))


def search_patients(store: FHIRStore, name: str = "") -> list[dict]:
    params = {"name": name} if name else {}
    return [
        {"id": p["id"], "name": patient_name(p), "gender": p.get("gender"), "birth_date": p.get("birthDate"), "age": _age(p.get("birthDate", ""))}
        for p in store.search("Patient", **params)
    ]


def _vitals_for(store: FHIRStore, patient_id: str) -> list[dict]:
    rows = []
    for o in store.search("Observation", subject=f"Patient/{patient_id}"):
        code = obs_loinc(o)
        q = o.get("valueQuantity") or {}
        if code is None or "value" not in q:
            continue
        name, low, high, unit = VITALS[code]
        rows.append({"vital": name, "value": q["value"], "unit": unit, "time": o.get("effectiveDateTime"),
                     "flag": flag(code, q["value"]), "normal_range": f"{low}-{high}"})
    return sorted(rows, key=lambda r: (r["vital"], r["time"] or ""))


def get_vitals(store: FHIRStore, patient_id: str, latest_only: bool = True) -> dict:
    p = store.read("Patient", patient_id)
    if p is None:
        return {"error": f"Patient {patient_id} not found"}
    rows = _vitals_for(store, patient_id)
    if latest_only:
        latest: dict[str, dict] = {}
        for r in rows:
            latest[r["vital"]] = r  # rows sorted by time, so the last one wins
        rows = list(latest.values())
    return {"patient": {"id": patient_id, "name": patient_name(p)}, "vitals": rows,
            "abnormal": [r["vital"] for r in rows if r["flag"] != "normal"]}


def find_abnormal_vitals(store: FHIRStore, vital: str = "", latest_only: bool = True) -> list[dict]:
    """Patients whose vitals are outside the reference range. `vital` filters to one sign (e.g. 'spo2')."""
    if vital and vital not in NAME_TO_LOINC:
        raise ValueError(f"Unknown vital '{vital}'. Use one of: {', '.join(NAME_TO_LOINC)}")
    out = []
    for p in store.search("Patient"):
        res = get_vitals(store, p["id"], latest_only=latest_only)
        hits = [r for r in res["vitals"] if r["flag"] != "normal" and (not vital or r["vital"] == vital)]
        if hits:
            out.append({"patient": res["patient"], "abnormal": hits})
    return out


def get_medications(store: FHIRStore, patient_id: str, status: str = "active") -> dict:
    if store.read("Patient", patient_id) is None:
        return {"error": f"Patient {patient_id} not found"}
    params = {"subject": f"Patient/{patient_id}"}
    if status != "all":
        params["status"] = status
    meds = [{"medication": m.get("medicationCodeableConcept", {}).get("text"), "status": m.get("status")}
            for m in store.search("MedicationRequest", **params)]
    return {"patient_id": patient_id, "medications": meds}


def hl7_to_fhir(message: str) -> dict:
    result = parse_oru(message)
    for o in result["observations"]:
        code = obs_loinc(o)
        if code:
            o["interpretation_flag"] = flag(code, o["valueQuantity"]["value"])
    return result
