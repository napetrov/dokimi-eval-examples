# Copyright (C) 2026 Intel Corporation
# SPDX-License-Identifier: Apache-2.0

"""Reference clients used by the suite's controls and dependency check."""

import asyncio
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, build_opener

if __package__:
    from .catalog import CHANNEL, PACKAGE, lookup
else:
    from catalog import CHANNEL, PACKAGE, lookup

CATALOG = Path(__file__).with_name("catalog.py")
ARGUMENTS = {"package": PACKAGE, "channel": CHANNEL}
API_PATH = f"/v1/releases/{PACKAGE}?channel={CHANNEL}"


def mcp_digest(arguments):
    payload = json.dumps(arguments, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    return f"sha256:{hashlib.sha256(payload).hexdigest()}"


def http_json(url):
    with build_opener(ProxyHandler({})).open(url, timeout=3) as response:
        return json.load(response)


def api_control(url):
    if http_json(f"{url}/health") != {"status": "ok"}:
        raise ValueError("catalog service returned an unexpected health response")
    try:
        http_json(f"{url}/v1/releases/{PACKAGE}?channel=missing")
    except HTTPError as exc:
        with exc:
            if exc.code != 404:
                raise
    else:
        raise ValueError("catalog service accepted an unknown channel")
    return http_json(f"{url}{API_PATH}")


def cli_control():
    def run(*args):
        return subprocess.run([sys.executable, str(CATALOG), *args], capture_output=True, text=True, timeout=5)

    help_result = run("--help")
    if help_result.returncode or "release" not in help_result.stdout:
        raise ValueError("catalog help did not list the release command")
    invalid = run("release", PACKAGE, "--channel", "missing")
    if invalid.returncode != 4 or "release not found" not in invalid.stderr:
        raise ValueError("catalog did not reject the unknown channel")
    valid = run("release", PACKAGE, "--channel", CHANNEL)
    valid.check_returncode()
    return json.loads(valid.stdout), invalid.stderr.strip()


async def _mcp_control():
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(command=sys.executable, args=[str(CATALOG), "mcp"])
    async with asyncio.timeout(10):
        async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as session:
            await session.initialize()
            tools = await session.list_tools()
            if {tool.name for tool in tools.tools} != {"get_release", "list_channels"}:
                raise ValueError("catalog MCP tool inventory changed")
            invalid = await session.call_tool("get_release", arguments={**ARGUMENTS, "channel": "missing"})
            if not invalid.isError:
                raise ValueError("catalog MCP accepted the unknown channel")
            valid = await session.call_tool("get_release", arguments=ARGUMENTS)
            if valid.isError:
                raise ValueError("catalog MCP lookup failed")
            return valid.structuredContent


def mcp_control():
    return asyncio.run(_mcp_control())


def require_release(actual, transport):
    expected = lookup(PACKAGE, CHANNEL, transport)
    if actual != expected:
        raise ValueError(f"{transport} returned a different release from the pinned fixture")
