# Healthy-Routine Coach: one agent, two harnesses

A gym, run and walk plus healthy-eating coach (with a daily eating cutoff), built twice:
on the raw Messages API (`API/`, harness written by hand) and on the Claude Agent SDK
(`SDK/`, Claude Code is the harness). The analysis is in **[REPORT.md](REPORT.md)**.

```
shared/        domain code used by both: tools (domain.py), tool specs + system prompt (specs.py),
               storage (store.py), clock, config (model/effort/prices), checks + scenario runner
API/           main.py  agent.py  harness/{loop,tools,history,memory,context,compaction,caching,tokens}.py
SDK/           main.py  agent.py  tools.py          (lines marked  # replaces: <file>)
tests/         offline tests with a fake client (no API key, no network)
scenario.json  7 turns, 2 sessions, 12 pass/fail checks
results/       api.json  sdk.json  api-offline.json (API harness, scripted fake model)
compare.py     writes the comparison tables into REPORT.md
run_offline.py the whole scenario through the API harness with a fake model (no key, no cost)
```

## Setup (Windows, Python 3.12)

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.lock.txt
```
Versions are pinned in `requirements.lock.txt` (anthropic 2.16.0, claude-agent-sdk 0.2.189, pytest 9.2.0).

## Run

```powershell
# offline tests: no key needed
.venv\Scripts\python -m pytest -q

# SDK version: uses your Claude Code login. ANTHROPIC_API_KEY must NOT be set
# (SDK/main.py removes it from its own environment, so the run is never billed to a key).
.venv\Scripts\python SDK/main.py --scenario scenario.json --out results/sdk.json

# API version: needs a Claude Console key, set ONLY in the terminal, never in code or Git
$env:ANTHROPIC_API_KEY = "sk-ant-..."
.venv\Scripts\python API/main.py --scenario scenario.json --out results/api.json
Remove-Item Env:ANTHROPIC_API_KEY

# API harness on the whole scenario with a scripted fake model: no key, no cost
.venv\Scripts\python run_offline.py

# update the tables in REPORT.md
.venv\Scripts\python compare.py
```
Without `--scenario`, either `main.py` starts an interactive chat.

Each scenario run deletes `data/<api|sdk>/` first, so it starts from a clean state.
The API harness prints every action with the file that did it, e.g. `[loop.py] model call #2 -> stop_reason=tool_use`.
Compaction threshold: `COACH_COMPACT_AT` (default 8000 prompt tokens).
