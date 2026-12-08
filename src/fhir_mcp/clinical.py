"""Vital-sign reference ranges (adult, at rest) and flagging.

Ranges are simple screening thresholds for a demo, not clinical decision support.
"""
from __future__ import annotations

# LOINC code -> (short name, low, high, unit)
VITALS = {
    "8867-4": ("heart_rate", 50, 100, "/min"),
    "59408-5": ("spo2", 92, 100, "%"),
    "8480-6": ("systolic_bp", 90, 140, "mm[Hg]"),
    "8462-4": ("diastolic_bp", 60, 90, "mm[Hg]"),
    "8310-5": ("temperature", 36.0, 38.0, "Cel"),
    "9279-1": ("respiratory_rate", 12, 20, "/min"),
}
NAME_TO_LOINC = {v[0]: k for k, v in VITALS.items()}


def flag(loinc: str, value: float) -> str:
    _, low, high, _ = VITALS[loinc]
    if value < low:
        return "LOW"
    if value > high:
        return "HIGH"
    return "normal"


def obs_loinc(obs: dict) -> str | None:
    for c in obs.get("code", {}).get("coding", []):
        if c.get("code") in VITALS:
            return c["code"]
    return None
