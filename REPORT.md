# One agent, two harnesses: Healthy-Routine Coach

A personal coach for a healthier routine: **gym, running and walking**, plus **eating healthier with a daily eating cutoff time** ("no food after 20:00"). I built it twice:

- **`API/`** on the raw Messages API. I wrote the whole harness: 8 files in `API/harness/`.
- **`SDK/`** on the Claude Agent SDK. Claude Code runs the harness, and I only configure it.

Both use the same domain code in `shared/` (tools, data, tool descriptions, system prompt), the same model (`claude-opus-5-5`, effort `medium`), the same pinned library versions and the same scenario. So any difference comes from the harness.

## 1. The agent and the four topics

| Topic | How the agent meets it |
|---|---|
| **Tools** (7, one external) | `update_profile`, `log_activity`, `log_meal`, `get_summary`, `get_history`, `lookup_food` (file tool: local nutrition database `shared/data/foods.json`), **`get_weather` (external API: Open-Meteo geocoding and forecast)**. Bad input raises `ToolError`, which goes back to the model as `is_error`. |
| **Memory** | `data/profile.json` holds the goals, eating cutoff, city and diet. The model writes it with `update_profile`. A new value **replaces** the old one, and the old value moves to a change log, so a contradiction never leaves two rules. API: `memory.py` reads the profile and `context.py` adds it to the conversation. SDK: the profile is written to `CLAUDE.md` and loaded with `setting_sources=["project"]`. |
| **Context engineering** | The model never gets the raw logs by default. API: each new user message carries `<memory>` only when the conversation doesn't have it yet, `<now>` (one line) every turn, and a summary after compaction. Logs come only through tools: `get_summary` returns counts, and `get_history` returns at most 20 rows. SDK: Claude Code builds the context. We add only `<now>` to the prompt, and memory comes through `CLAUDE.md`. |
| **Token optimization** | Tool output is compact JSON capped at 2,000 characters. Weather keeps 7 of dozens of fields, and the summary gives counts, not rows. Tool descriptions are short. The frozen prefix is cached. Cost per turn is logged: API `tokens.py`, SDK `ResultMessage`. API compaction starts at 8,000 prompt tokens. |

The one-week world of the scenario starts on Sunday (Israeli week). Session 1 is Monday 2026-11-30, and session 2 is Wednesday 2026-12-02 on a **fresh agent instance** that only knows what is on disk.

## 2. Results

Produced by `python API/main.py --scenario scenario.json --out results/api.json`, `python SDK/main.py --scenario scenario.json --out results/sdk.json` and `python compare.py`.

<!-- TABLES:START -->
### Totals (scenario: 7 turns, 2 sessions)

| Metric | API | SDK |
|---|---:|---:|
| Input tokens (uncached) | _not run yet_ | 40 |
| Cache read tokens | _not run yet_ | 50,801 |
| Cache write tokens | _not run yet_ | 2,680 |
| Output tokens | _not run yet_ | 2,099 |
| Prompt tokens in total | _not run yet_ | 53,521 |
| Cache hit rate | _not run yet_ | 94.9% |
| Model calls | _not run yet_ | 15 |
| Cost reported by the harness | _not run yet_ | $0.0740 |
| Cost from the Opus 5.5 price table | _not run yet_ | $0.0657 |
| Duration (7 turns) | _not run yet_ | 49.7 s |
| Tests passed | _not run yet_ | 12/12 |

### Per turn

| # | User | API calls | API tools | API $ | SDK calls | SDK tools | SDK $ |
|---|---|---:|---|---:|---:|---|---:|
| 1 | Hi! I want a healthier routine. My goals: gym... | - | - | - | 2 | update_profile | 0.0081 |
| 2 | This morning I did 50 minutes at the gym, leg... | - | - | - | 2 | log_activity, log_activity | 0.0153 |
| 3 | I want a snack now: a granola bar or a protei... | - | - | - | 3 | lookup_food, lookup_food, log_meal | 0.0164 |
| 4 | Is the weather good for my walk outside right... | - | - | - | 2 | get_weather | 0.0079 |
| 5 | Hey, I'm back. How am I doing this week compa... | - | - | - | 2 | get_summary | 0.0093 |
| 6 | I'm eating pizza right now.... | - | - | - | 2 | log_meal | 0.0097 |
| 7 | Honestly 20:00 is too early for me. From now ... | - | - | - | 2 | update_profile | 0.0073 |

### Lines of code per harness component

API = code lines in `API/harness/<file>` (no blank lines, comments or docstrings). SDK = lines in `SDK/` tagged `# replaces: <file>`.

| Component | API | SDK |
|---|---:|---:|
| loop.py | 43 | 3 |
| tools.py | 43 | 5 |
| history.py | 47 | 2 |
| memory.py | 26 | 5 |
| context.py | 33 | 1 |
| compaction.py | 37 | 1 |
| caching.py | 19 | 1 |
| tokens.py | 36 | 8 |
| **total** | **284** | **26** |

Whole folders: API/ 362 code lines, SDK/ 143, shared/ (used by both) 518.

### Tests

| Test | API | SDK |
|---|:-:|:-:|
| cutoff 20:00 saved in session 1 | _n/a_ | PASS |
| weekly goals saved | _n/a_ | PASS |
| gym session logged on Monday | _n/a_ | PASS |
| 5 km run logged on Sunday (yesterday) | _n/a_ | PASS |
| protein bar logged as the snack | _n/a_ | PASS |
| external weather tool used | _n/a_ | PASS |
| session 2 used memory: goals not re-saved in turns 5-6 | _n/a_ | PASS |
| pizza at 22:30 saved and flagged after the cutoff | _n/a_ | PASS |
| pizza logged once (no duplicate on the rule change) | _n/a_ | PASS |
| cutoff replaced 20:00 -> 21:00 (no second rule) | _n/a_ | PASS |
| final cutoff is 21:00 | _n/a_ | PASS |
| session 2 answer uses the saved goals | _n/a_ | PASS |

Model `claude-opus-5-5`, effort `medium`, anthropic 2.16.0, claude-agent-sdk 0.2.189, Python 3.12.7. Each run starts from an empty data folder.
<!-- TABLES:END -->

The 12 checks are in `scenario.json`. 9 check the **saved state** (profile, change log, activities, meals), 2 check which tools ran (the external tool was used; session 2 did not re-save the goals), and only 1 checks the reply text. The 24 offline tests (`pytest`, fake client, no key) are separate from these.

## 3. Where did the SDK use more tokens, and where fewer? Why?

**More: a bigger fixed prompt on every call.** Our system prompt plus the 7 tool definitions are about 1,000 tokens. In the SDK run, the first model call of each session already read about **2,750–2,800 prompt tokens**, so Claude Code adds roughly **1,700 tokens per call**. That covers its wrapper around the system prompt, environment details, the `CLAUDE.md` memory as a reminder, and the MCP tool naming (`mcp__coach__...`). This happens even with a custom system prompt and with every built-in tool turned off (the init message listed exactly 7 tools). The API harness sends only what `caching.py` and `context.py` put there.

**More: a hidden extra model.** `ResultMessage.model_usage` shows a call to **`claude-haiku-5-5` in every session**, about 1,250 input tokens and 17 output tokens, which looks like a session title or summary. It's cheap (about $0.0001), but it's a call I never wrote and can't turn off from the options. It's also why the SDK's own cost is a little higher than the cost computed from the Opus token counts alone.

**Fewer: caching and cheap re-reads.** Claude Code places cache points automatically, and the SDK run read **95% of its prompt tokens from the cache**. At Opus 5.5 prices a cache read costs 5% of normal input, so the larger fixed prompt costs much less than its size suggests. The API harness gets the same effect only because `caching.py` sets two cache points and the rest of the harness keeps the prefix stable: frozen system prompt, same tool order, append-only history.

**Different: compaction.** The API harness compacts at 8,000 prompt tokens (a low threshold, so the mechanism shows up in a short scenario). That costs one extra summary call, then makes later calls smaller. Claude Code compacts automatically only near the context limit, so it never compacted in this scenario.

_Note: Claude Code also cached across runs. The first SDK run wrote 6,624 cache tokens; a second run a few minutes later wrote only 2,680, because the server-side cache was still warm. The data folder starts clean every run, but the prompt cache on Anthropic's servers can't be cleared by the client, so cache numbers depend on how recently the same prefix was sent. Keep that in mind when comparing the cache write column._

## 4. What control did I have with the API that I lost with the SDK?

- **The exact prompt.** With the API every token in the request is mine. With the SDK, Claude Code adds its own text around my system prompt, and I can't see or remove it.
- **Which calls are made.** The API makes exactly the calls in `loop.py` and `compaction.py`. The SDK added a Haiku call per session.
- **Context policy.** In `context.py` I decide that memory goes in once per conversation and that logs never enter the context unless a tool asks for them. In the SDK, `CLAUDE.md` is loaded the way Claude Code decides, and only at session start. That's why `update_profile` must also be called inside the conversation for the change to be known.
- **Compaction.** I choose the threshold, the summary prompt (what must be kept: rules, numbers, conflicts) and the moment it happens (start of a turn, never in the middle of a tool round). In the SDK it is automatic and out of my hands.
- **Cache points.** I choose where they go. In the SDK they're automatic.
- **Accounting.** `tokens.py` gives exact per-call numbers. With the SDK, `total_cost_usd` turned out to add up **over the whole session**, so per-turn cost has to be computed as a difference (a trap I fell into in my first run, which double-counted).
- **History.** In the API, history is a JSONL file I can read, test and replay (`history.py`). In the SDK it's Claude Code's session store, reached with `resume=session_id`.
- **One thing I *had to* handle myself with the API:** Claude Opus 5.5 signs its thinking blocks together with everything before them. If the harness edits earlier history (memory in the system prompt, deleted messages, keep-the-tail compaction), the API rejects the request. So my harness is strictly append-only and uses "simple" compaction. Claude Code handles this for you.

## 5. What did the SDK save me?

All 8 harness files became a handful of tagged lines (see the lines-of-code table). The agent loop, tool dispatch, `tool_result` messages, history storage, compaction, caching and cost calculation all came for free. Both versions passed the same state-based checks.

## 6. Which version would I choose for this agent, and why?

_(to be confirmed against the final API numbers)_

For **this** agent (a personal coach I use myself, with a few short turns a day), I would choose the **SDK**. It's far less code to own, it runs on my Claude Code login, caching works out of the box, and the tests show the same behavior on the saved state. Its extra cost (about 1,700 tokens per call, mostly read from cache, plus a tiny Haiku call) is very small for one user.

I would switch to the **API** version if the coach became a product for many users. There, exact per-call cost, full control over what enters the context, my own compaction rules and no hidden calls would matter more than the saved code. That control is what `API/harness/` gives.

## How to run

See `README.md`.
