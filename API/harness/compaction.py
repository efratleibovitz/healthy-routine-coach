"""compaction.py - summarize the conversation once it gets too big.

Every call re-sends the whole history, so cost grows with every turn and
eventually the context window fills up. When the last call's prompt was larger
than THRESHOLD tokens, at the START of the next turn (never in the middle of a
tool round) we:
  1. ask the model for a summary of the whole conversation (same system prompt
     and tools, so that request is still mostly a cache hit);
  2. append a "compaction" marker with that summary to the history;
  3. the next request sends only: summary + memory + the new user message
     (context.py builds it).

This is "simple compaction": replace everything with one summary. It is the
shape Opus 5.5 supports, because no old thinking block is ever replayed
after the summary. (Keeping the last few turns verbatim would break their
thinking-block signatures.)

The threshold is deliberately low (8,000 tokens) so the scenario shows it
working. Override it with the COACH_COMPACT_AT environment variable.
"""

from __future__ import annotations

import os
import re

from API.harness import caching, get_logger
from API.harness.history import History
from API.harness.tokens import TurnUsage
from shared.config import EFFORT, MAX_TOKENS, MODEL

log = get_logger(__file__)

THRESHOLD = int(os.environ.get("COACH_COMPACT_AT", "8000"))

SUMMARY_PROMPT = (
    "Summarize this conversation inside <summary></summary> tags so it can continue in a new "
    "context window. Keep exactly: everything the user asked for, decided or stated as a "
    "preference or rule; the workouts and meals logged (dates, times, numbers); conflicts that "
    "came up and how they were resolved; and what is still open. Keep the user's words close to "
    "the original; condense your own. Do not call any tools; respond with text only."
)


def should_compact(last_prompt_tokens: int) -> bool:
    if last_prompt_tokens > THRESHOLD:
        log(f"last prompt {last_prompt_tokens} tokens > {THRESHOLD}: compacting")
        return True
    return False


def compact(client, history: History, usage: TurnUsage) -> bool:
    request = history.messages() + [{"role": "user", "content": SUMMARY_PROMPT}]
    response = client.messages.create(
        model=MODEL, max_tokens=MAX_TOKENS, output_config={"effort": EFFORT},
        messages=request, **caching.request_kwargs(),
    )
    usage.add(response.usage, purpose="compaction")
    text = "".join(b.text for b in response.content if b.type == "text")
    match = re.search(r"<summary>(.*?)</summary>", text, re.S)
    summary = (match.group(1) if match else text).strip()
    if not summary:
        log("model returned no summary; keeping the full history")
        return False
    history.append_compaction(summary)
    log(f"compacted {len(request) - 1} messages into a {len(summary)}-char summary")
    return True
