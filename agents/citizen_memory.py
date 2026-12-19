"""Per-citizen rolling episodic and conversational memory (Member 2).

Stores recent policy decisions and user chat turns per citizen so agents maintain
continuity across policy changes and interactive 3D citizen chats.
Supports an in-memory mode (storage_path=None) and clean reset() for isolated
Experiment 1 / 2 / 3 benchmarks.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Optional


class CitizenMemoryStore:
    """Lightweight JSON-backed episodic memory store keyed by citizen_id."""

    def __init__(
        self,
        storage_path: Optional[Path] = None,
        max_events: int = 5,
        max_chat_turns: int = 6,
    ):
        self.storage_path = Path(storage_path) if storage_path is not None else None
        self.max_events = max(1, int(max_events))
        self.max_chat_turns = max(1, int(max_chat_turns))
        self._store: dict[str, dict[str, list[dict[str, Any]]]] = {}
        self._load()

    def _load(self) -> None:
        if self.storage_path is None or not self.storage_path.exists():
            return
        try:
            raw = json.loads(self.storage_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self._store = raw
        except (json.JSONDecodeError, OSError):
            self._store = {}

    def _save(self) -> None:
        if self.storage_path is None:
            return
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self.storage_path.write_text(
            json.dumps(self._store, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def _ensure_citizen(self, citizen_id: int) -> dict[str, list[dict[str, Any]]]:
        key = str(int(citizen_id))
        if key not in self._store:
            self._store[key] = {"policy_events": [], "chat_turns": []}
        return self._store[key]

    def record_policy_event(
        self,
        citizen_id: int,
        policy: dict[str, Any],
        decision: dict[str, Any],
        persist: bool = True,
    ) -> None:
        record = self._ensure_citizen(citizen_id)
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "policy_type": policy.get("policy_type", "bus_fare"),
            "old_fare": policy.get("old_fare", 50),
            "new_fare": policy.get("new_fare", 80),
            "old_transport": decision.get("old_transport"),
            "new_transport": decision.get("new_transport"),
            "new_daily_cost": decision.get("new_daily_cost"),
            "budget_exceeded": bool(decision.get("budget_exceeded", False)),
            "sentiment": decision.get("sentiment", "neutral"),
            "reaction_en": decision.get("reaction_en", ""),
        }
        record["policy_events"].append(entry)
        record["policy_events"] = record["policy_events"][-self.max_events :]
        if persist:
            self._save()

    def flush(self) -> None:
        """Persist current memory state to disk if a storage_path is configured."""
        self._save()

    def record_chat_turn(
        self,
        citizen_id: int,
        user_msg: str,
        agent_reply_en: str,
        agent_reply_ur: str = "",
    ) -> None:
        record = self._ensure_citizen(citizen_id)
        now = datetime.now(timezone.utc).isoformat()
        record["chat_turns"].append(
            {
                "timestamp": now,
                "user": str(user_msg),
                "assistant_en": str(agent_reply_en),
                "assistant_ur": str(agent_reply_ur),
            }
        )
        record["chat_turns"] = record["chat_turns"][-self.max_chat_turns :]
        self._save()

    def get_latest_policy_event(self, citizen_id: int) -> Optional[dict[str, Any]]:
        key = str(int(citizen_id))
        events = self._store.get(key, {}).get("policy_events", [])
        return events[-1] if events else None

    def get_chat_history(self, citizen_id: int) -> list[dict[str, str]]:
        key = str(int(citizen_id))
        turns = self._store.get(key, {}).get("chat_turns", [])
        history: list[dict[str, str]] = []
        for turn in turns:
            history.append({"role": "user", "content": turn.get("user", "")})
            history.append({"role": "assistant", "content": turn.get("assistant_en", "")})
        return history

    def get_context_summary(self, citizen_id: int) -> str:
        key = str(int(citizen_id))
        data = self._store.get(key)
        if not data:
            return "No prior policy events or conversations recorded."

        parts: list[str] = []
        events = data.get("policy_events", [])
        if events:
            latest = events[-1]
            parts.append(
                f"Last policy ({latest.get('policy_type')}: Rs. {latest.get('old_fare')} -> "
                f"Rs. {latest.get('new_fare')}): chose {latest.get('new_transport')} "
                f"(Rs. {latest.get('new_daily_cost')}/day, sentiment={latest.get('sentiment')})."
            )
        turns = data.get("chat_turns", [])
        if turns:
            parts.append(f"Recent chat topic: \"{turns[-1].get('user', '')[:80]}\".")
        return " ".join(parts) if parts else "No prior policy events or conversations recorded."

    def reset(self) -> None:
        self._store = {}
        if self.storage_path is not None and self.storage_path.exists():
            self.storage_path.unlink()
