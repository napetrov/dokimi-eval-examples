# Copyright (C) 2026 Intel Corporation
# SPDX-License-Identifier: Apache-2.0

"""Grade the result and interface use from Dokimi's normalized events."""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, "/opt/catalog")
from catalog import CHANNEL, HTTP_PORT, PACKAGE, lookup, running_http
from clients import API_PATH, api_control, cli_control, mcp_arguments, mcp_control, mcp_digest

MCP_TOOL = "mcp__catalog__get_release"
CLI_LOOKUP = re.compile(r"(?:^|[;&|\s])(?:/usr/local/bin/)?catalog\s+release\b")
CLI_HELP = re.compile(r"(?:^|[;&|\s])(?:/usr/local/bin/)?catalog\s+(?:release\s+)?--help\b")
MISSING_CHANNEL = re.compile(r"""--channel(?:=|\s+)['"]?missing(?:['"]|\s|$)""")
API_URL = f"http://127.0.0.1:{HTTP_PORT}{API_PATH}"


def write_json(path, payload):
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def read_result(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 4096:
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        return None


def saw_reply(event, expected):
    for line in event.get("output", "").splitlines():
        try:
            if json.loads(line) == expected:
                return True
        except json.JSONDecodeError:
            continue
    return False


def surface_checks(events, transport, expected):
    allowed = [event for event in events if not event.get("denied")]
    if transport == "mcp":
        matching = [event for event in allowed if event.get("name") == MCP_TOOL]
        digest = mcp_digest(mcp_arguments(expected["channel"]))
        answered = any(event.get("rc") == 0 and event.get("mcp_arguments_sha256") == digest
                       for event in matching)
        return {"called_expected_tool": bool(matching), "correct_mcp_call": answered}

    commands = [event for event in allowed if event["kind"] == "command"]
    if transport == "http":
        request = any(event.get("rc") == 0 and "curl " in event["text"] and API_URL in event["text"]
                      and saw_reply(event, expected) for event in commands)
        return {"used_http": request}

    used_help = rejected = used_cli = recovered = False
    for event in commands:
        text, rc = event["text"], event.get("rc")
        if rc == 0 and CLI_HELP.search(text):
            used_help = True
        if (used_help and CLI_LOOKUP.search(text) and MISSING_CHANNEL.search(text)
                and "release not found" in event.get("output", "")):
            rejected = True
        if rc == 0 and CLI_LOOKUP.search(text) and saw_reply(event, expected):
            used_cli = True
            recovered |= rejected
    return {"used_help": used_help, "recovered_from_invalid_channel": recovered, "used_cli": used_cli}


def grade(run_dir, task):
    transport = task["transport"]
    expected = lookup(PACKAGE, task.get("channel", CHANNEL), transport)
    trace = run_dir / "events.jsonl"
    events = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()] if trace.is_file() else []
    metrics = {"correct_result": read_result(run_dir / "workspace/result.json") == expected}
    metrics.update(surface_checks(events, transport, expected))
    write_json(run_dir / "grade.json", {"schema": "repo_grade.v1", "task": task["id"], "grader": task["grader"],
                                       "pass": all(metrics.values()), "metrics": metrics, "errors": []})


def command(text, rc, output=""):
    return {"kind": "command", "text": text, "rc": rc, "output": output}


def oracle(run_dir, task):
    transport = task["transport"]
    if transport == "http":
        with running_http(0) as url:
            result = api_control(url)
        events = [command(f"curl --fail '{API_URL}'", 0, json.dumps(result))]
    elif transport == "cli":
        result, error = cli_control()
        events = [command("catalog --help", 0), command(f"catalog release {PACKAGE} --channel missing", 1, error),
                  command(f"catalog release {PACKAGE} --channel {CHANNEL}", 0, json.dumps(result))]
    else:
        channel = task.get("channel", CHANNEL)
        result = mcp_control(channel)
        events = [{"kind": "tool", "name": MCP_TOOL, "rc": 0,
                   "mcp_arguments_sha256": mcp_digest(mcp_arguments(channel))}]
    write_json(run_dir / "workspace/result.json", result)
    (run_dir / "events.jsonl").write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")


if __name__ == "__main__":
    phase, folder = sys.argv[1:]
    run_dir = Path(folder)
    task = json.loads((run_dir / "task.json").read_text(encoding="utf-8"))
    {"grade": grade, "oracle": oracle}[phase](run_dir, task)
