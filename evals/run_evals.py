"""Evals for the FHIR tools.

Two modes:
  python evals/run_evals.py           # oracle: runs each case's expected tool call and checks the
                                      # facts the answer needs are in the tool output (no API key needed)
  python evals/run_evals.py --agent   # agent: Claude answers each question using the tools on its own;
                                      # checks the tool it chose and the facts in its final answer
                                      # (needs ANTHROPIC_API_KEY and `pip install anthropic`)
"""
from __future__ import annotations

import argparse
import inspect
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fhir_mcp import tools  # noqa: E402
from fhir_mcp.store import LocalStore  # noqa: E402

STORE = LocalStore(ROOT / "data" / "sample_bundle.json")
TOOLS = {
    "search_patients": lambda **a: tools.search_patients(STORE, **a),
    "get_vitals": lambda **a: tools.get_vitals(STORE, **a),
    "find_abnormal_vitals": lambda **a: tools.find_abnormal_vitals(STORE, **a),
    "get_medications": lambda **a: tools.get_medications(STORE, **a),
    "hl7_to_fhir": lambda **a: tools.hl7_to_fhir(**a),
}


def _resolve(args: dict) -> dict:
    if args.get("message") == "@sample_oru":
        return {**args, "message": (ROOT / "data" / "sample_oru.hl7").read_text()}
    return args


def _check(text: str, case: dict) -> list[str]:
    low = text.lower()
    errs = [f"missing '{s}'" for s in case.get("must_contain", []) if s.lower() not in low]
    errs += [f"should not mention '{s}'" for s in case.get("must_not_contain", []) if s.lower() in low]
    return errs


def run_oracle(cases: list[dict]) -> list[tuple[str, bool, str]]:
    out = []
    for c in cases:
        result = TOOLS[c["expected_tool"]](**_resolve(c["tool_args"]))
        errs = _check(json.dumps(result, ensure_ascii=False), c)
        out.append((c["id"], not errs, "; ".join(errs)))
    return out


def _tool_schemas() -> list[dict]:
    from fhir_mcp import server  # reuse the MCP server's own docstrings as tool descriptions

    schemas = []
    for name in TOOLS:
        fn = getattr(server, name)
        props, required = {}, []
        for p in inspect.signature(fn).parameters.values():
            typ = {str: "string", bool: "boolean"}.get(p.annotation if not isinstance(p.annotation, str) else eval(p.annotation), "string")
            props[p.name] = {"type": typ}
            if p.default is inspect.Parameter.empty:
                required.append(p.name)
        schemas.append({"name": name, "description": inspect.getdoc(fn),
                        "input_schema": {"type": "object", "properties": props, "required": required}})
    return schemas


def run_agent(cases: list[dict], model: str) -> list[tuple[str, bool, str]]:
    import anthropic

    client = anthropic.Anthropic()
    schemas = _tool_schemas()
    out = []
    for c in cases:
        messages = [{"role": "user", "content": c["question"]}]
        used = []
        for _ in range(6):
            resp = client.messages.create(model=model, max_tokens=1024, tools=schemas, messages=messages,
                                          system="You answer clinical data questions using only the tools. Be brief.")
            messages.append({"role": "assistant", "content": resp.content})
            calls = [b for b in resp.content if b.type == "tool_use"]
            if not calls:
                break
            results = []
            for b in calls:
                used.append(b.name)
                try:
                    res = TOOLS[b.name](**b.input)
                except Exception as e:  # report tool errors back to the model, like an MCP server would
                    res = {"error": str(e)}
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(res, ensure_ascii=False)})
            messages.append({"role": "user", "content": results})
        answer = " ".join(b.text for b in resp.content if b.type == "text")
        errs = _check(answer, c)
        if c["expected_tool"] not in used:
            errs.append(f"expected tool {c['expected_tool']}, used {used or 'none'}")
        out.append((c["id"], not errs, "; ".join(errs)))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", action="store_true", help="let Claude answer with the tools (needs ANTHROPIC_API_KEY)")
    ap.add_argument("--model", default=os.environ.get("EVAL_MODEL", "claude-sonnet-5-5"))
    args = ap.parse_args()
    cases = json.loads((ROOT / "evals" / "cases.json").read_text(encoding="utf-8"))
    results = run_agent(cases, args.model) if args.agent else run_oracle(cases)
    for cid, ok, why in results:
        print(f"{'PASS' if ok else 'FAIL'}  {cid:<16} {why}")
    passed = sum(ok for _, ok, _ in results)
    print(f"\n{passed}/{len(results)} passed ({'agent: ' + args.model if args.agent else 'oracle'})")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
