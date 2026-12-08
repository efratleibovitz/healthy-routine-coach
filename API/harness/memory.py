"""memory.py - where long-term memory lives and how it is retrieved.

History is one conversation. MEMORY is what survives between conversations:
goals, the eating cutoff, the city, diet. It lives in data/profile.json.

  WRITE: the model decides what is worth remembering and calls the
         update_profile tool (shared/domain.py). A new value REPLACES the
         old one, and the old value goes into a change log. This is how a
         contradiction ("my cutoff is now 21:00") is resolved: no duplicates.
  READ:  render() turns the profile into a few short lines. context.py adds
         them to the conversation, so a brand-new session already knows the user.
         The change log is NOT sent to the model, since it doesn't need it.
"""

from __future__ import annotations

from typing import Any

from API.harness import get_logger
from shared.domain import load_profile
from shared.store import Store

log = get_logger(__file__)

LABELS = {
    "eating_cutoff": "No eating after",
    "city": "City",
    "diet_preferences": "Diet",
    "gym_per_week": "Goal: gym sessions/week",
    "runs_per_week": "Goal: runs/week",
    "walks_per_week": "Goal: walks/week",
}


class Memory:
    def __init__(self, store: Store):
        self.store = store

    def load(self) -> dict[str, Any]:
        profile = {k: v for k, v in load_profile(self.store).items() if k in LABELS}
        log(f"retrieved {len(profile)} saved fact(s) from profile.json")
        return profile

    def render(self) -> str:
        profile = self.load()
        if not profile:
            return "Nothing saved yet."
        return "\n".join(f"- {LABELS[k]}: {profile[k]}" for k in LABELS if k in profile)
