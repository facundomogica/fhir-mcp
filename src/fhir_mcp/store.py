"""Data access for FHIR resources.

Two backends with the same interface:
- LocalStore: reads a FHIR Bundle from disk (synthetic data, works offline, used by tests and evals).
- RemoteFHIR: talks to any FHIR R4 server over REST (e.g. https://hapi.fhir.org/baseR4).
"""
from __future__ import annotations

import json
import os
import unicodedata
from pathlib import Path
from typing import Protocol

import httpx

DEFAULT_BUNDLE = Path(__file__).resolve().parents[2] / "data" / "sample_bundle.json"


class FHIRStore(Protocol):
    def search(self, resource_type: str, **params: str) -> list[dict]: ...
    def read(self, resource_type: str, resource_id: str) -> dict | None: ...


class LocalStore:
    def __init__(self, bundle_path: Path | str = DEFAULT_BUNDLE):
        bundle = json.loads(Path(bundle_path).read_text(encoding="utf-8"))
        self._resources = [e["resource"] for e in bundle.get("entry", [])]

    def read(self, resource_type: str, resource_id: str) -> dict | None:
        for r in self._resources:
            if r["resourceType"] == resource_type and r["id"] == resource_id:
                return r
        return None

    def search(self, resource_type: str, **params: str) -> list[dict]:
        out = [r for r in self._resources if r["resourceType"] == resource_type]
        if "subject" in params:
            out = [r for r in out if r.get("subject", {}).get("reference") == params["subject"]]
        if "name" in params:
            q = _fold(params["name"])
            out = [r for r in out if q in _fold(_patient_name(r))]
        if "code" in params:
            code = params["code"].split("|")[-1]
            out = [r for r in out if any(c.get("code") == code for c in r.get("code", {}).get("coding", []))]
        if "status" in params:
            out = [r for r in out if r.get("status") == params["status"]]
        return out


class RemoteFHIR:
    def __init__(self, base_url: str, timeout: float = 20.0):
        self.base_url = base_url.rstrip("/")
        self.client = httpx.Client(timeout=timeout, headers={"Accept": "application/fhir+json"})

    def read(self, resource_type: str, resource_id: str) -> dict | None:
        r = self.client.get(f"{self.base_url}/{resource_type}/{resource_id}")
        return r.json() if r.status_code == 200 else None

    def search(self, resource_type: str, **params: str) -> list[dict]:
        params = {**params, "_count": params.get("_count", "50")}
        r = self.client.get(f"{self.base_url}/{resource_type}", params=params)
        r.raise_for_status()
        return [e["resource"] for e in r.json().get("entry", [])]


def _fold(text: str) -> str:
    """Lowercase and strip accents so 'gomez' matches 'Gómez'."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).lower()


def _patient_name(p: dict) -> str:
    n = (p.get("name") or [{}])[0]
    return " ".join(n.get("given", []) + [n.get("family", "")]).strip()


def patient_name(p: dict) -> str:
    return _patient_name(p)


def get_store() -> FHIRStore:
    """FHIR_BASE_URL set -> remote server; otherwise the bundled synthetic data."""
    base = os.environ.get("FHIR_BASE_URL")
    return RemoteFHIR(base) if base else LocalStore(os.environ.get("FHIR_BUNDLE", DEFAULT_BUNDLE))
