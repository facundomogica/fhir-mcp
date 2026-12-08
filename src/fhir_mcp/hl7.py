"""Minimal HL7 v2 ORU^R01 -> FHIR Observation conversion.

Patient monitors (e.g. a central station) commonly send vital signs as HL7 v2 ORU^R01
messages: one PID segment for the patient and one OBX segment per measurement.
This parser handles the common NM (numeric) OBX case.
"""
from __future__ import annotations

from datetime import datetime, timezone


def _hl7_time(ts: str) -> str | None:
    ts = (ts or "").strip()
    for fmt in ("%Y%m%d%H%M%S", "%Y%m%d%H%M", "%Y%m%d"):
        try:
            return datetime.strptime(ts[: len(datetime.now().strftime(fmt))], fmt).replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
        except ValueError:
            continue
    return None


def parse_oru(message: str) -> dict:
    """Return {'patient_id', 'patient_name', 'observations': [FHIR Observation, ...], 'warnings': [...]}."""
    segments = [s for s in message.replace("\r\n", "\r").replace("\n", "\r").split("\r") if s.strip()]
    if not segments or not segments[0].startswith("MSH"):
        raise ValueError("Not an HL7 v2 message: first segment must be MSH")
    field_sep = segments[0][3]
    comp_sep = segments[0][4]

    patient_id, patient_name, obs_time = None, None, None
    observations, warnings = [], []
    for seg in segments:
        f = seg.split(field_sep)
        if f[0] == "PID":
            patient_id = (f[3].split(comp_sep)[0] if len(f) > 3 else None) or None
            if len(f) > 5 and f[5]:
                parts = f[5].split(comp_sep)
                patient_name = " ".join(p for p in (parts[1:2] + parts[:1]) if p)
        elif f[0] == "OBR" and len(f) > 7:
            obs_time = _hl7_time(f[7])
        elif f[0] == "OBX":
            if len(f) < 6:
                warnings.append(f"Short OBX skipped: {seg}")
                continue
            value_type, ident, value = f[2], f[3].split(comp_sep), f[5]
            if value_type != "NM":
                warnings.append(f"OBX with type {value_type} skipped (only NM supported)")
                continue
            code = ident[0]
            display = ident[1] if len(ident) > 1 else code
            system = ident[2] if len(ident) > 2 else ""
            unit = f[6].split(comp_sep)[0] if len(f) > 6 else ""
            try:
                num = float(value)
            except ValueError:
                warnings.append(f"Non-numeric value '{value}' for {display}")
                continue
            when = _hl7_time(f[14]) if len(f) > 14 and f[14] else obs_time
            observations.append({
                "resourceType": "Observation",
                "status": "final" if (len(f) <= 11 or f[11] in ("F", "")) else "preliminary",
                "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/observation-category", "code": "vital-signs"}]}],
                "code": {"coding": [{"system": "http://loinc.org" if system.upper() in ("LN", "LOINC") else system, "code": code, "display": display}], "text": display},
                "subject": {"reference": f"Patient/{patient_id}"} if patient_id else {},
                **({"effectiveDateTime": when} if when else {}),
                "valueQuantity": {"value": num, "unit": unit, "system": "http://unitsofmeasure.org", "code": unit},
            })
    if not patient_id:
        warnings.append("No PID-3 patient identifier found")
    return {"patient_id": patient_id, "patient_name": patient_name, "observations": observations, "warnings": warnings}
