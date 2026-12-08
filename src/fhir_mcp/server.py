"""MCP server exposing FHIR patient data and HL7 v2 conversion as tools for LLM agents.

Run:  python -m fhir_mcp.server            (stdio, for Claude Desktop / Claude Code)
Data: bundled synthetic patients by default; set FHIR_BASE_URL to use a real FHIR R4 server.
"""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from . import tools
from .store import get_store

mcp = MCPServer(
    "fhir-health",
    instructions="Synthetic FHIR patient data and HL7 v2 conversion. Demo data only, not for clinical decisions.",
)
store = get_store()


@mcp.tool()
def search_patients(name: str = "") -> list[dict]:
    """Find patients by (partial) name. Empty name lists all patients. Returns id, name, gender, birth date and age."""
    return tools.search_patients(store, name)


@mcp.tool()
def get_vitals(patient_id: str, latest_only: bool = True) -> dict:
    """Vital signs for one patient (heart rate, SpO2, blood pressure, temperature, respiratory rate),
    each flagged LOW / HIGH / normal against adult reference ranges. latest_only=False returns the full history."""
    return tools.get_vitals(store, patient_id, latest_only)


@mcp.tool()
def find_abnormal_vitals(vital: str = "", latest_only: bool = True) -> list[dict]:
    """Patients with out-of-range vital signs. Optional `vital`: heart_rate, spo2, systolic_bp,
    diastolic_bp, temperature, respiratory_rate."""
    return tools.find_abnormal_vitals(store, vital, latest_only)


@mcp.tool()
def get_medications(patient_id: str, status: str = "active") -> dict:
    """Medication orders for a patient. status: 'active' (default), 'stopped' or 'all'."""
    return tools.get_medications(store, patient_id, status)


@mcp.tool()
def hl7_to_fhir(message: str) -> dict:
    """Convert an HL7 v2 ORU^R01 message (e.g. from a patient monitor) into FHIR Observation resources,
    with a LOW/HIGH/normal flag for known vital signs."""
    return tools.hl7_to_fhir(message)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
