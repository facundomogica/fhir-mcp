# fhir-mcp — clinical data tools for LLM agents

An [MCP](https://modelcontextprotocol.io) server that lets an AI agent (Claude Desktop, Claude Code or any MCP client) query patient data in **FHIR R4** and convert **HL7 v2** messages from patient monitors into FHIR, with vital signs flagged against reference ranges.

It comes with synthetic patients so it runs offline, and can point at any real FHIR R4 server instead.

> Demo project with synthetic data. Not a medical device and not for clinical decisions.

## Why

Hospitals still move most bedside data as HL7 v2 (monitors, central stations), while new systems speak FHIR. Agents need both behind a small set of reliable tools. I built this after working on an ICU project that connected multi-brand monitors to a central station over HL7, to explore how an LLM agent could answer questions like *"which patients are desaturating right now?"* safely and verifiably.

## Tools

| Tool | What it does |
| --- | --- |
| `search_patients(name)` | Finds patients by partial name, accent-insensitive (`gomez` → Gómez), with age |
| `get_vitals(patient_id, latest_only)` | Heart rate, SpO2, blood pressure, temperature, respiratory rate, each flagged LOW / HIGH / normal |
| `find_abnormal_vitals(vital)` | Patients currently out of range, optionally for one vital sign |
| `get_medications(patient_id, status)` | Active, stopped or all medication orders |
| `hl7_to_fhir(message)` | Converts an HL7 v2 ORU^R01 monitor message into FHIR Observations (LOINC-coded), with flags and parse warnings |

## Run it

```bash
pip install -e ".[dev]"
python -m fhir_mcp.server            # stdio MCP server
```

Use it from Claude Desktop (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "fhir-health": {
      "command": "python",
      "args": ["-m", "fhir_mcp.server"],
      "env": { "PYTHONPATH": "/path/to/fhir-mcp/src" }
    }
  }
}
```

Then ask: *"Which patients have low SpO2?"* or paste an HL7 message and ask what is abnormal.

**Real FHIR server:** set `FHIR_BASE_URL` (for example `https://hapi.fhir.org/baseR4`) and the same tools query it over REST.

## Quality

- **Unit tests** for every tool, including the HL7 parser and edge cases (unknown patient, non-numeric OBX, non-HL7 input).
- **End-to-end test** that starts the server over stdio and calls it like an MCP client.
- **Evals** (`evals/cases.json`): 10 clinical questions with the facts a correct answer must contain.
  - `python evals/run_evals.py` checks the tools return those facts (no API key needed).
  - `python evals/run_evals.py --agent` lets Claude answer each question on its own using the tools and checks both the tool it chose and its final answer (needs `ANTHROPIC_API_KEY`, `pip install -e ".[agent-evals]"`).

```bash
pytest -q
python evals/run_evals.py
```

## Layout

```
src/fhir_mcp/
  server.py     MCP server (tool definitions)
  tools.py      tool logic, testable without MCP
  store.py      FHIR access: bundled synthetic data or a remote FHIR R4 server
  hl7.py        HL7 v2 ORU^R01 -> FHIR Observation
  clinical.py   LOINC codes and vital-sign reference ranges
data/           synthetic FHIR bundle (4 patients) and a sample HL7 message
tests/          unit + end-to-end tests
evals/          clinical question set and runner
```

## Author

Facundo Mogica, Biomedical Engineer (Universidad Favaloro). Background in hospital technology, HL7 device integration and health-data dashboards.
