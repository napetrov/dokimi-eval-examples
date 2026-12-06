#!/usr/bin/env python3
# Copyright (C) 2026 Intel Corporation
# SPDX-License-Identifier: Apache-2.0

"""Check the external catalog dependencies and run the existing Dokimi batch."""

import argparse
import hashlib
import json
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path

from fixture.catalog import DATA, HTTP_PORT, running_http
from fixture.clients import api_control, cli_control, mcp_control, require_release

ROOT = Path(__file__).resolve().parent
MANIFEST = ".agent-eval/repo-eval.yaml"
DOCKERFILE = ROOT / ".agent-eval/Dockerfile"
SURFACES = ("api-lookup", "cli-lookup", "mcp-lookup")
DEPENDENCY_ERRORS = (OSError, ValueError, ImportError, subprocess.SubprocessError, ExceptionGroup)


def git(directory, *args):
    return subprocess.check_output(["git", "-C", str(directory), *args], text=True, timeout=15).strip()


def revision(directory):
    return {"commit": git(directory, "rev-parse", "HEAD"),
            "dirty": bool(git(directory, "status", "--porcelain", "--untracked-files=normal", "--", "."))}


def write_receipt(path, payload):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def check(checks, name, operation):
    try:
        operation()
    except DEPENDENCY_ERRORS as exc:
        checks[name] = {"status": "unavailable", "reason": " ".join(str(exc).split())[:400] or type(exc).__name__}
    else:
        checks[name] = {"status": "ready"}


def catalog_checks(url, checks):
    if url is not None:
        check(checks, "http", lambda: require_release(api_control(url), "http"))
    check(checks, "cli", lambda: require_release(cli_control()[0], "cli"))
    check(checks, "mcp", lambda: require_release(mcp_control(), "mcp"))
    check(checks, "mcp_lts", lambda: require_release(mcp_control("lts"), "mcp", "lts"))


def docker_check(url):
    result = subprocess.run(["docker", "info", "--format", "{{.OSType}}"], capture_output=True, text=True, timeout=15)
    if result.returncode or result.stdout.strip() != "linux":
        raise ValueError("a Linux Docker daemon is required for the host-network pilot")
    if url is None:
        return
    base = next(line.split()[1] for line in DOCKERFILE.read_text(encoding="utf-8").splitlines()
                if line.startswith("FROM "))
    script = ("import json, sys; from urllib.request import ProxyHandler, build_opener; "
              "print(json.load(build_opener(ProxyHandler({})).open(sys.argv[1], timeout=3))['status'])")
    result = subprocess.run(["docker", "run", "--rm", "--network", "host", base,
                             "python", "-c", script, f"{url}/health"], capture_output=True, text=True, timeout=45)
    if result.returncode or result.stdout.strip() != "ok":
        raise ValueError("Docker host network could not reach the HTTP fixture")


def preflight(stack, dokimi, run_command, source):
    checks = {}
    try:
        url = stack.enter_context(running_http(HTTP_PORT))
    except OSError as exc:
        checks["http"] = {"status": "unavailable", "reason": str(exc)}
        url = None
    catalog_checks(url, checks)
    check(checks, "docker", lambda: docker_check(url))
    check(checks, "suite", lambda: check_suite(dokimi, source))
    if run_command:
        check(checks, "harness", lambda: subprocess.run([run_command, "--version"], check=True,
                                                        capture_output=True, timeout=15))
    return url, checks


def check_suite(dokimi, source):
    result = subprocess.run([*dokimi, "eval", "check", source, "--manifest", MANIFEST, "--schema-only", "--fail-on", "fail"],
                            cwd=Path(dokimi[1]).parent, capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise ValueError((result.stderr or result.stdout).strip()[-400:])


def run_batch(args, dokimi, source, output):
    tasks, arms = SURFACES, ["guidance:raw", "guidance:raw+skill:skills/catalog-lookup"]
    if args.mcp_patch:
        tasks, arms = ("mcp-onboarding",), ["guidance:raw", f"patch:{ROOT / '.agent-eval/install-mcp.diff'}"]
    elif args.skill_study:
        tasks = ("mcp-python310", "mcp-python312")
        arms.append(f"patch:{ROOT / '.agent-eval/require-catalog-skill.diff'}+skill:skills/catalog-lookup")
    command = [*dokimi, "repo", "run", source, "--manifest", MANIFEST, "--name", "catalog",
               "--out-dir", str(output), "--model", args.model, "--bin", args.harness,
               "--agent-network", "host", "--tools", "all", "--delegation", "none", "--reps", str(args.reps),
               "--max-turns", "12", "--max-usd-per-cell", "0.25", "--max-usd", str(args.max_usd),
               "--timeout", "solve=120"]
    for task in tasks:
        command.extend(["--task", task])
    for arm in arms:
        command.extend(["--arm", arm])
    return subprocess.run(command, cwd=Path(args.dokimi).resolve().parent).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight", "run"))
    parser.add_argument("--dokimi", type=Path, required=True, help="path to Dokimi's cli.py")
    parser.add_argument("--dokimi-python", default=sys.executable, help="interpreter with Dokimi's dependencies")
    parser.add_argument("--out-dir", type=Path, required=True, help="new directory for this check or run")
    parser.add_argument("--model", help="model passed to Claude Code in run mode")
    parser.add_argument("--harness", help="path to the Claude Code executable")
    parser.add_argument("--reps", type=int, default=1)
    parser.add_argument("--max-usd", type=float, default=2.0)
    experiment = parser.add_mutually_exclusive_group()
    experiment.add_argument("--mcp-patch", action="store_true", help="compare MCP absent against the install patch")
    experiment.add_argument("--skill-study", action="store_true", help="compare native skill use on Python compatibility tasks")
    args = parser.parse_args()
    if args.mode == "run" and not (args.model and args.harness):
        parser.error("run requires --model and --harness")
    if not args.dokimi.is_file():
        parser.error("--dokimi must name cli.py")
    output = args.out_dir.absolute()
    framework = revision(args.dokimi.resolve().parent)
    content = revision(ROOT)
    if content["dirty"]:
        parser.error("commit the content checkout so the fixture and pinned task source match")
    output.mkdir(parents=True, exist_ok=False)
    dokimi = [args.dokimi_python, str(args.dokimi.resolve())]
    source = f"{ROOT}@{content['commit']}"
    receipt = {"schema_version": "catalog_preflight.v1", "content": content, "dokimi": framework,
               "fixture_sha256": hashlib.sha256(DATA.read_bytes()).hexdigest()}
    path = output / "preflight.json"
    with ExitStack() as stack:
        url, checks = preflight(stack, dokimi, args.harness, source)
        receipt["checks"] = checks
        ready = all(check["status"] == "ready" for check in checks.values())
        receipt["status"] = "ready" if ready else "unavailable"
        write_receipt(path, receipt)
        print(f"{receipt['status']}: {path}", flush=True)
        if not ready:
            return 3
        if args.mode == "preflight":
            return 0
        returncode = run_batch(args, dokimi, source, output)
        postflight = {}
        check(postflight, "http", lambda: require_release(api_control(url), "http"))
        receipt["postflight"] = postflight
        receipt["dokimi_exit"] = returncode
        if postflight["http"]["status"] != "ready":
            receipt["status"] = "unavailable"
        write_receipt(path, receipt)
        return 3 if receipt["status"] == "unavailable" else returncode


if __name__ == "__main__":
    raise SystemExit(main())
