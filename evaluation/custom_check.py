#!/usr/bin/env python3
# Copyright (C) 2026 Intel Corporation
# SPDX-License-Identifier: Apache-2.0

"""Example of publishing a custom check's evidence to the command harness."""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fixture.clients import cli_control, require_release


def main(output):
    try:
        actual, _ = cli_control()
        require_release(actual, "cli")
    except (OSError, subprocess.SubprocessError) as exc:
        (output / "evidence.json").write_text(json.dumps({"status": "unavailable"}) + "\n", encoding="utf-8")
        print(f"catalog dependency unavailable: {exc}", file=sys.stderr)
        return 127
    except ValueError as exc:
        verdict = {"pass": False, "reason": str(exc)}
    else:
        verdict = {"pass": True, "release": actual}
    (output / "evidence.json").write_text(json.dumps(verdict, indent=2) + "\n", encoding="utf-8")
    (output / "reward.txt").write_text("1\n" if verdict["pass"] else "0\n", encoding="utf-8")
    print('DOKIMI_OP {"type":"tool","name":"catalog-release-check"}')
    return 0 if verdict["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
