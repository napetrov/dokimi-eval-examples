<!--
Copyright (C) 2026 Intel Corporation
SPDX-License-Identifier: Apache-2.0
-->

# Catalog evals for Dokimi

The suite asks an agent to look up the stable `vector-tools` release. HTTP,
CLI and stdio MCP expose the same version and checksum from one pinned data
file. The skill study also uses the Python compatibility field in catalog
releases. The grader checks `result.json` and evidence from the named interface.

| Eval | Evidence |
|---|---|
| HTTP API | Successful `curl` request with the package and channel, plus the returned JSON |
| CLI | Help, an unknown-channel error, then a successful release lookup |
| MCP | Successful native `get_release` call with the exact package and channel arguments |
| Custom | A wrapper publishes a reward, operation and release evidence to Dokimi |
| Skills | Paired task results with the same agent and model, plus labelled trigger and non-trigger requests |

## Check the dependencies and graders

Use a clean checkout of this Git repository, a Dokimi checkout with Claude
Code MCP argument evidence, Python 3.12 or newer, and a Linux Docker daemon.
The pilot starts a read-only fixture on `127.0.0.1:18765` for each invocation.

```bash
CONTENT=$PWD
DOKIMI=/path/to/dokimi-checkout/dokimi
DOKIMI_PY=/path/to/dokimi-checkout/.venv/bin/python
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r fixture/requirements.txt

.venv/bin/python pilot.py preflight --dokimi "$DOKIMI/cli.py" \
  --dokimi-python "$DOKIMI_PY" --out-dir results/check

cd "$DOKIMI"
"$DOKIMI_PY" cli.py eval check "$CONTENT@$(git -C "$CONTENT" rev-parse HEAD)" \
  --manifest .agent-eval/repo-eval.yaml --out-dir "$CONTENT/results/controls"
```

`preflight.json` contains both revisions, the fixture digest and each dependency
status. A blocked dependency exits 3 before the agent runs. The Docker control
runs the untouched and reference solutions and checks grader isolation. The
reference solution exercises the three real interfaces inside its container.
The HTTP control binds an ephemeral loopback port.

## Run the agent

Use the credentials for your Claude Code route and a native Linux `claude`
executable. The HTTP service stays up for the batch. Dokimi's `host` network
mode lets the agent also reach its configured model provider.

```bash
cd "$CONTENT"
.venv/bin/python pilot.py run --dokimi "$DOKIMI/cli.py" \
  --dokimi-python "$DOKIMI_PY" --out-dir results/paired \
  --harness "$(command -v claude)" --model "$MODEL"

cd "$DOKIMI"
"$DOKIMI_PY" cli.py repo report "$CONTENT/results/paired/catalog"
"$DOKIMI_PY" cli.py repo compare "$CONTENT/results/paired/catalog" \
  --baseline guidance:raw --arm guidance:raw+skill:catalog-lookup
```

The default is one trial per task and arm with a batch cap of $2. Use `--reps`
and `--max-usd` for a larger comparison. One trial is a smoke test. The report
records task pass/fail, skill use and separate run errors. A second HTTP probe
checks whether the fixture remained reachable at the end of the batch.

Add `--mcp-patch` to the run command and choose a fresh output directory to
compare the same MCP task with the server absent and with `install-mcp.diff`
applied. The patch adds `.mcp.json`; look for `uptake.mcp_calls` in the cell
result.

Add `--skill-study --reps 2` and use a fresh output directory to compare three
arms on Python 3.10 and 3.12 deployments. The skill is absent in the baseline,
available for automatic selection in the second arm, and required by a
`CLAUDE.md` instruction in the third. Each arm can inspect compatibility
directly in the MCP release results. Compare the task pass rate and skill
invocations in `repo report`. Count successful catalog calls in each cell's
`events.jsonl` using the `mcp__catalog__` prefix and `rc` 0.

## Run the custom and skill examples

```bash
cd "$DOKIMI"
"$DOKIMI_PY" cli.py tasks run --tasks-root "$CONTENT/evaluation/custom" --all \
  --harness command --command-template 'python3 custom_check.py {output_dir}' \
  --out-dir "$CONTENT/results/custom"

"$DOKIMI_PY" cli.py eval import "$CONTENT/.agent-eval/skills/catalog-lookup/evals/evals.json" \
  -o "$CONTENT/results/skill-questions.json"

"$DOKIMI_PY" cli.py catalog trigger-probe --catalog "$CONTENT/.agent-eval/skills" \
  --trigger-set "$CONTENT/questions/routing.json" --model "$MODEL" --reps 3 --sealed \
  --out "$CONTENT/results/trigger-probe.json"
```

The custom wrapper writes `evidence.json` and `reward.txt` per cell. The skill
import supplies answer-quality checks. The trigger probe measures native
Claude Code selection on two positive and two unrelated requests. The paired
work batch above measures what changes when the skill is available.
