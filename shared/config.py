"""Settings both harnesses must share, so the comparison is fair."""

MODEL = "claude-opus-5-5"
EFFORT = "medium"          # low | medium | high | xhigh | max
MAX_TOKENS = 16000

# Claude Opus 5.5 prices in US$ per million tokens.
PRICE_PER_MTOK = {
    "input": 4.00,
    "output": 20.00,
    "cache_write": 5.00,   # 5-minute cache write (1.25x input)
    "cache_read": 0.20,    # cache read (0.05x input)
}
