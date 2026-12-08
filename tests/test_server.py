"""End-to-end: start the MCP server over stdio, list its tools and call one, like an MCP client does."""
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def _run():
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "fhir_mcp.server"],
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            names = {t.name for t in (await session.list_tools()).tools}
            result = await session.call_tool("find_abnormal_vitals", {"vital": "spo2"})
            return names, result


def test_server_end_to_end():
    names, result = asyncio.run(_run())
    assert names == {"search_patients", "get_vitals", "find_abnormal_vitals", "get_medications", "hl7_to_fhir"}
    assert not result.is_error
    payload = json.loads(result.content[0].text)
    assert payload["patient"]["id"] == "p001"
