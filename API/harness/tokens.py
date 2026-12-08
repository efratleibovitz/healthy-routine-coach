"""tokens.py - usage and cost per turn.

Every API response carries `usage` with four numbers:
  input_tokens                 - new (uncached) input, full price
  cache_read_input_tokens      - input served from the prompt cache (very cheap)
  cache_creation_input_tokens  - input written into the cache (a bit more than full price)
  output_tokens                - what the model generated, thinking included
One user turn can make several model calls (one per tool round), so we add
them up per turn. The cost is computed here from the price table, because the
raw API does not tell you the dollar amount (the SDK does).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from API.harness import get_logger
from shared.config import PRICE_PER_MTOK

log = get_logger(__file__)


@dataclass
class TurnUsage:
    input: int = 0
    cache_read: int = 0
    cache_write: int = 0
    output: int = 0
    model_calls: int = 0

    def add(self, usage, purpose: str = "turn") -> None:
        call = TurnUsage(
            input=usage.input_tokens or 0,
            cache_read=usage.cache_read_input_tokens or 0,
            cache_write=usage.cache_creation_input_tokens or 0,
            output=usage.output_tokens or 0,
            model_calls=1,
        )
        for field in ("input", "cache_read", "cache_write", "output", "model_calls"):
            setattr(self, field, getattr(self, field) + getattr(call, field))
        log(f"{purpose} call: in={call.input} cache_read={call.cache_read} "
            f"cache_write={call.cache_write} out={call.output} -> ${call.cost_usd():.4f}")

    @property
    def prompt_tokens(self) -> int:
        """Everything the model read: uncached + cached + newly cached."""
        return self.input + self.cache_read + self.cache_write

    def cost_usd(self) -> float:
        p = PRICE_PER_MTOK
        return (self.input * p["input"] + self.cache_read * p["cache_read"]
                + self.cache_write * p["cache_write"] + self.output * p["output"]) / 1_000_000

    def to_dict(self) -> dict:
        return {**asdict(self), "cost_usd": round(self.cost_usd(), 6)}


def last_prompt_size(usage) -> int:
    """How big the context was on the last call; compaction.py uses it."""
    return ((usage.input_tokens or 0) + (usage.cache_read_input_tokens or 0)
            + (usage.cache_creation_input_tokens or 0))
