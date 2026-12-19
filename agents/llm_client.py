"""Provider-agnostic LLM inference layer for The Policy City (Member 2).

Supports three backends configured via environment variables or LLMConfig:
- LLM_PROVIDER=ollama        (local small pretrained model, e.g. qwen2.5:3b)
- LLM_PROVIDER=openai_compat (OpenAI-compatible REST endpoint: Groq, Gemini, OpenRouter)
- LLM_PROVIDER=mock          (deterministic bilingual mock for offline testing & CI)

Uses Python's standard library only so Member 2 adds zero dependency conflicts
with Member 1's requirements.txt.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import json
import os
import re
from typing import Any, Callable, Optional
import urllib.error
import urllib.request

CANONICAL_MODES = ("Bus", "Walking", "Rickshaw", "Carpool")
VALID_SENTIMENTS = ("positive", "neutral", "negative")


@dataclass
class LLMConfig:
    provider: str = "mock"
    model: str = "qwen2.5:3b"
    temperature: float = 0.2
    seed: int = 42
    timeout_seconds: float = 30.0
    ollama_base_url: str = "http://localhost:11434"
    api_base_url: str = ""
    api_key: str = ""

    @classmethod
    def from_env(cls) -> "LLMConfig":
        provider = os.getenv("LLM_PROVIDER", "mock").strip().lower()
        if provider not in ("ollama", "openai_compat", "mock"):
            provider = "mock"
        return cls(
            provider=provider,
            model=os.getenv("LLM_MODEL", "qwen2.5:3b").strip(),
            temperature=float(os.getenv("LLM_TEMPERATURE", "0.2")),
            seed=int(os.getenv("LLM_SEED", "42")),
            timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "30")),
            ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/"),
            api_base_url=os.getenv("LLM_API_BASE", "").rstrip("/"),
            api_key=os.getenv("LLM_API_KEY", "").strip(),
        )


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    """Extract the first valid JSON object from an LLM text response."""
    text = (raw_text or "").strip()
    if not text:
        raise ValueError("Empty LLM response")

    # Strip optional markdown code fences
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if fence_match:
        text = fence_match.group(1).strip()

    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        parsed = json.loads(text[start : end + 1])
        if isinstance(parsed, dict):
            return parsed

    raise ValueError("Could not parse a JSON object from LLM output")


def validate_agent_decision_payload(payload: dict[str, Any]) -> tuple[bool, str]:
    """Validate structured citizen decision JSON returned by an LLM."""
    if not isinstance(payload, dict):
        return False, "Payload must be a JSON object."

    mode = payload.get("new_transport")
    if mode not in CANONICAL_MODES:
        return False, f"new_transport must be one of {CANONICAL_MODES}, got {mode!r}."

    sentiment = payload.get("sentiment")
    if sentiment not in VALID_SENTIMENTS:
        return False, f"sentiment must be one of {VALID_SENTIMENTS}, got {sentiment!r}."

    for field in ("reaction_en", "reaction_ur"):
        val = payload.get(field)
        if not isinstance(val, str) or not val.strip():
            return False, f"{field} must be a non-empty string."

    tags = payload.get("reasoning_tags")
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        return False, "reasoning_tags must be a list of strings."

    return True, ""


class LLMClient:
    """Unified, crash-safe LLM client with JSON repair and deterministic fallback."""

    def __init__(self, config: Optional[LLMConfig] = None):
        self.config = config or LLMConfig.from_env()
        self.call_count = 0
        self.fallback_count = 0

    def _call_ollama(self, messages: list[dict[str, str]], force_json: bool = True) -> str:
        url = f"{self.config.ollama_base_url}/api/chat"
        body: dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": self.config.temperature,
                "seed": self.config.seed,
            },
        }
        if force_json:
            body["format"] = "json"

        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.config.timeout_seconds) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return str(data.get("message", {}).get("content", ""))

    def _call_openai_compat(self, messages: list[dict[str, str]], force_json: bool = True) -> str:
        if not self.config.api_base_url or not self.config.api_key:
            raise RuntimeError("LLM_API_BASE and LLM_API_KEY must be set for openai_compat provider.")

        url = f"{self.config.api_base_url}/chat/completions"
        body: dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "temperature": self.config.temperature,
            "seed": self.config.seed,
        }
        if force_json:
            body["response_format"] = {"type": "json_object"}

        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.config.api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.config.timeout_seconds) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        choices = data.get("choices", [])
        if not choices:
            raise ValueError("No choices returned by OpenAI-compatible provider.")
        return str(choices[0].get("message", {}).get("content", ""))

    def _call_mock_decision(
        self,
        system_prompt: str,
        user_prompt: str,
        context: Optional[dict[str, Any]] = None,
    ) -> str:
        """Deterministic bilingual mock that responds to actual prompt directives."""
        ctx = context or {}
        citizen = ctx.get("citizen", {})
        policy_effect = ctx.get("policy_effect", {})
        rule_baseline = ctx.get("rule_baseline", {})

        prompt_lower = system_prompt.lower()
        strict_budget = (
            "never exceed daily_budget" in prompt_lower
            or "strict affordability" in prompt_lower
            or "stay within daily_budget" in prompt_lower
        )
        protect_access = (
            "accessibility_need" in prompt_lower
            or "accessibility" in prompt_lower
        )
        promote_carpool = (
            "shared carpool" in prompt_lower
            or "carpool" in prompt_lower and "vulnerable" in prompt_lower
        )

        old_mode = str(policy_effect.get("old_mode", citizen.get("transport", "Bus")))
        mode_costs = policy_effect.get(
            "new_mode_costs",
            {"Bus": 160.0, "Walking": 8.0, "Rickshaw": 200.0, "Carpool": 90.0},
        )
        daily_budget = max(1.0, float(citizen.get("daily_budget", 100.0)))
        distance = float(citizen.get("commute_distance_km", 3.0))
        occupation = str(citizen.get("occupation", "Citizen"))
        accessibility = bool(citizen.get("accessibility_need", False))
        old_fare = int(round(float(policy_effect.get("old_fare", 50.0))))
        new_fare = int(round(float(policy_effect.get("new_fare", 80.0))))

        chosen_mode = str(rule_baseline.get("new_transport", old_mode))
        if chosen_mode not in CANONICAL_MODES:
            chosen_mode = "Bus"

        # Reflect prompt-level guardrails cleanly
        if strict_budget and float(mode_costs.get(chosen_mode, 9999.0)) > daily_budget:
            feasible = []
            for mode in CANONICAL_MODES:
                if mode == "Walking" and accessibility and protect_access and distance > 1.0:
                    continue
                if mode == "Walking" and distance > 3.5:
                    continue
                cost = float(mode_costs.get(mode, 9999.0))
                if cost <= daily_budget:
                    priority = 0 if (mode == "Carpool" and promote_carpool) else 1
                    feasible.append((priority, cost, mode))
            if feasible:
                feasible.sort()
                chosen_mode = feasible[0][2]

        if accessibility and protect_access and chosen_mode == "Walking" and distance > 1.0:
            chosen_mode = "Carpool" if promote_carpool else "Bus"

        new_cost = float(mode_costs.get(chosen_mode, 0.0))
        old_cost = float(policy_effect.get("old_daily_cost", new_cost))
        over_budget = new_cost > daily_budget
        is_fare_cut = new_fare < old_fare
        is_fare_hike = new_fare > old_fare
        daily_savings = max(0.0, old_cost - new_cost)

        if is_fare_cut:
            sentiment = "positive"
            if chosen_mode == "Bus" and old_mode != "Bus":
                en = (
                    f"[Simulated AI] Great news! Cutting the bus fare from Rs. {old_fare} to Rs. {new_fare} "
                    f"makes the Bus affordable (Rs. {new_cost:.0f}/day), so I am happily switching from {old_mode} to Bus!"
                )
                ur = (
                    f"[نقلی اے آئی ردعمل] بہت خوشی کی بات ہے! بس کرایہ {old_fare} سے کم ہو کر {new_fare} روپے "
                    f"ہونے پر بس میرے بجٹ میں آ گئی ہے، اس لیے میں خوشی سے {old_mode} چھوڑ کر بس استعمال کر رہا ہوں!"
                )
                tags = ["llm_hero", "fare_cut", "happy_switch_to_bus"]
            elif chosen_mode == "Bus":
                en = (
                    f"[Simulated AI] I am really happy about the bus fare drop from Rs. {old_fare} to Rs. {new_fare}! "
                    f"My daily commute cost dropped to Rs. {new_cost:.0f} (saving Rs. {daily_savings:.0f}/day)."
                )
                ur = (
                    f"[نقلی اے آئی ردعمل] میں بہت خوش ہوں! بس کرایہ {old_fare} سے {new_fare} روپے کم ہونے سے "
                    f"میرا روزانہ سفر کا خرچ صرف {new_cost:.0f} روپے رہ گیا ہے اور روزانہ {daily_savings:.0f} روپے کی بچت ہو رہی ہے۔"
                )
                tags = ["llm_hero", "fare_cut", "happy_savings"]
            else:
                en = (
                    f"[Simulated AI] Lowering the bus fare from Rs. {old_fare} to Rs. {new_fare} is a welcome relief "
                    f"for commuters across the city; my own {chosen_mode} commute stays comfortable at Rs. {new_cost:.0f}/day."
                )
                ur = (
                    f"[نقلی اے آئی ردعمل] بس کرایہ {old_fare} سے {new_fare} روپے کم ہونا شہریوں کے لیے خوش آئند اقدام ہے، "
                    f"اور میرا اپنا {chosen_mode} کا سفر بھی روزانہ {new_cost:.0f} روپے میں آرام دہ ہے۔"
                )
                tags = ["llm_hero", "fare_cut", "positive_relief"]
        elif chosen_mode == "Walking":
            sentiment = "negative"
            en = (
                f"[Simulated AI] I am frustrated! Raising the bus fare from Rs. {old_fare} to Rs. {new_fare} "
                f"is unfair for a {occupation} commuting {distance:.1f} km—I am forced to abandon {old_mode} "
                f"and walk (Rs. {new_cost:.0f}/day) just to survive on my budget."
            )
            ur = (
                f"[نقلی اے آئی ردعمل] یہ سراسر ناانصافی ہے! بطور {occupation} ({distance:.1f} کلومیٹر سفر)، "
                f"بس کرایہ {old_fare} سے {new_fare} روپے بڑھانے پر مجھے مجبوراً {old_mode} چھوڑ کر پیدل چلنا پڑ رہا ہے۔"
            )
            tags = ["llm_hero", "fare_hike", "angry", "switched_to_walking"]
        elif chosen_mode == "Carpool":
            sentiment = "negative" if (over_budget or is_fare_hike) else "neutral"
            en = (
                f"[Simulated AI] The Rs. {old_fare} to Rs. {new_fare} fare hike put heavy pressure on my budget as a "
                f"{occupation}, so I shifted to shared Carpool (Rs. {new_cost:.0f}/day) to cope with higher costs."
            )
            ur = (
                f"[نقلی اے آئی ردعمل] بس کرایہ {old_fare} سے {new_fare} روپے بڑھنے سے بطور {occupation} میرے بجٹ پر "
                f"بوجھ بڑھ گیا ہے، اس لیے مجبوراً روزانہ {new_cost:.0f} روپے میں مشترکہ کارپول اختیار کیا ہے۔"
            )
            tags = ["llm_hero", "shared_mobility", "budget_pressure"]
        elif chosen_mode == "Rickshaw":
            sentiment = "negative" if (over_budget or is_fare_hike) else "neutral"
            en = (
                f"[Simulated AI] I am unhappy that the bus fare jumped from Rs. {old_fare} to Rs. {new_fare}; "
                f"as a {occupation}, I had to shift to Rickshaw at Rs. {new_cost:.0f}/day."
            )
            ur = (
                f"[نقلی اے آئی ردعمل] بس کرایہ {old_fare} سے {new_fare} روپے بڑھنے پر میں ناراض ہوں؛ بطور {occupation} "
                f"مجھے روزانہ {new_cost:.0f} روپے میں رکشہ استعمال کرنا پڑ رہا ہے۔"
            )
            tags = ["llm_hero", "fare_hike", "switched_to_rickshaw"]
        else:
            sentiment = "negative" if (over_budget or is_fare_hike) else "neutral"
            if over_budget:
                en = (
                    f"[Simulated AI] This bus fare increase from Rs. {old_fare} to Rs. {new_fare} makes me angry! "
                    f"As a {occupation}, paying Rs. {new_cost:.0f}/day breaks my Rs. {daily_budget:.0f} daily budget."
                )
                ur = (
                    f"[نقلی اے آئی ردعمل] بس کرایہ {old_fare} سے {new_fare} روپے بڑھانا غصے کا باعث ہے! "
                    f"بطور {occupation} روزانہ {new_cost:.0f} روپے میرے {daily_budget:.0f} روپے کے بجٹ سے کہیں زیادہ ہیں۔"
                )
            elif is_fare_hike:
                en = (
                    f"[Simulated AI] I am unhappy with the Rs. {old_fare} to Rs. {new_fare} bus fare hike. "
                    f"As a {occupation}, I still take the Bus at Rs. {new_cost:.0f}/day, but it squeezes my monthly savings."
                )
                ur = (
                    f"[نقلی اے آئی ردعمل] میں بس کرایہ {old_fare} سے {new_fare} روپے بڑھنے سے ناخوش ہوں۔ "
                    f"بطور {occupation} مجھے روزانہ {new_cost:.0f} روپے بس پر خرچ کرنے پڑ رہے ہیں جس سے بچت کم ہو گئی ہے۔"
                )
            else:
                en = (
                    f"[Simulated AI] As a {occupation}, I am continuing with Bus at Rs. {new_cost:.0f}/day "
                    f"under the Rs. {new_fare} fare policy since it remains manageable."
                )
                ur = (
                    f"[نقلی اے آئی ردعمل] بطور {occupation}، {new_fare} روپے کرایہ پالیسی کے تحت میں روزانہ "
                    f"{new_cost:.0f} روپے میں بس کا استعمال جاری رکھے ہوئے ہوں کیونکہ یہ میرے بجٹ میں ہے۔"
                )
            tags = ["llm_hero", "bus_retained", "budget_exceeded" if over_budget else "within_budget"]

        if accessibility:
            tags.append("accessibility_need")

        return json.dumps(
            {
                "new_transport": chosen_mode,
                "sentiment": sentiment,
                "reaction_en": en,
                "reaction_ur": ur,
                "reasoning_tags": tags,
            },
            ensure_ascii=False,
        )

    def _call_mock_chat(
        self,
        system_prompt: str,
        history: list[dict[str, str]],
        user_message: str,
        context: Optional[dict[str, Any]] = None,
    ) -> str:
        ctx = context or {}
        citizen = ctx.get("citizen", {})
        latest = ctx.get("latest_decision") or {}
        policy = ctx.get("latest_policy") or {}
        name = str(citizen.get("name", "Citizen"))
        occupation = str(citizen.get("occupation", "Resident"))
        budget = float(citizen.get("daily_budget", 100))
        current_mode = latest.get("new_transport", citizen.get("transport", "Bus"))
        daily_cost = latest.get("new_daily_cost", None)
        old_fare = float(policy.get("old_fare", 50.0))
        new_fare = float(policy.get("new_fare", old_fare))
        policy_name = str(policy.get("policy", policy.get("policy_type", "bus_fare")))
        fairness = policy.get("fairness") if isinstance(policy.get("fairness"), dict) else {}
        custom_mood = fairness.get("sentiment") if fairness.get("custom_policy") else None
        msg_lower = user_message.lower()

        fare_decreased = (
            custom_mood == "positive"
            or (custom_mood is None and (new_fare < old_fare or "decreas" in msg_lower or "lower" in msg_lower or "cut" in msg_lower))
        )
        fare_increased = (
            custom_mood == "negative"
            or (custom_mood is None and (new_fare > old_fare or "increas" in msg_lower or "hike" in msg_lower or "rais" in msg_lower or "80" in msg_lower))
        )
        policy_label = policy_name if policy_name != "bus_fare" else "bus fare"

        cost_phrase = f" (~Rs. {daily_cost:.0f}/day)" if isinstance(daily_cost, (int, float)) else ""

        if fare_decreased and not fare_increased:
            sentiment = "positive"
            en = (
                f"[Simulated AI - {name}] I am very happy! The '{policy_label}' update ({old_fare:.0f} → "
                f"{new_fare:.0f}) is wonderful news for a {occupation} with a Rs. {budget:.0f} daily budget. "
                f"Using {current_mode}{cost_phrase} now feels much more comfortable and affordable!"
            )
            ur = (
                f"[نقلی اے آئی - {name}] میں بہت خوش ہوں! '{policy_label}' پالیسی ({old_fare:.0f} سے {new_fare:.0f}) "
                f"بطور {occupation} میرے لیے بہت بڑا ریلیف ہے، اب {current_mode} کا سفر زیادہ آسان اور کم خرچ ہو گیا ہے!"
            )
        elif fare_increased:
            sentiment = "negative"
            en = (
                f"[Simulated AI - {name}] Honestly, I am angry and frustrated! The '{policy_label}' change "
                f"({old_fare:.0f} → {new_fare:.0f}) hurts a {occupation} on a Rs. {budget:.0f} daily budget—"
                f"commuting via {current_mode}{cost_phrase} is becoming too heavy!"
            )
            ur = (
                f"[نقلی اے آئی - {name}] سچ کہوں تو میں بہت ناراض اور پریشان ہوں! '{policy_label}' پالیسی "
                f"({old_fare:.0f} سے {new_fare:.0f}) بطور {occupation} میرے {budget:.0f} روپے کے روزانہ بجٹ پر بہت بڑا بوجھ ہے!"
            )
        else:
            sentiment = str(latest.get("sentiment", "neutral"))
            if sentiment not in VALID_SENTIMENTS:
                sentiment = "neutral"
            en = (
                f"[Simulated AI - {name}] As a {occupation} with a Rs. {budget:.0f} daily budget, "
                f"I currently rely on {current_mode}{cost_phrase}. Regarding your question "
                f"(\"{user_message.strip()[:80]}\"), stable fares help me plan my daily commute comfortably."
            )
            ur = (
                f"[نقلی اے آئی - {name}] بطور {occupation} میرا روزانہ بجٹ {budget:.0f} روپے ہے اور اس وقت میں "
                f"{current_mode} استعمال کر رہا ہوں۔ مستحکم کرایہ میرے روزانہ سفر اور بجٹ کے لیے بہتر رہتا ہے۔"
            )

        return json.dumps(
            {
                "reply_en": en,
                "reply_ur": ur,
                "sentiment": sentiment,
                "simulated": True,
            },
            ensure_ascii=False,
        )

    def _dispatch(
        self,
        messages: list[dict[str, str]],
        force_json: bool = True,
        mock_fn: Optional[Callable[[], str]] = None,
    ) -> str:
        self.call_count += 1
        if self.config.provider == "mock":
            if mock_fn is not None:
                return mock_fn()
            return "{}"
        if self.config.provider == "ollama":
            return self._call_ollama(messages, force_json=force_json)
        if self.config.provider == "openai_compat":
            return self._call_openai_compat(messages, force_json=force_json)
        raise ValueError(f"Unsupported LLM provider: {self.config.provider}")

    def generate_decision_json(
        self,
        system_prompt: str,
        user_prompt: str,
        fallback_decision: dict[str, Any],
        context: Optional[dict[str, Any]] = None,
    ) -> tuple[dict[str, Any], str]:
        """Request a validated decision JSON from the LLM, with 1 repair retry + safe fallback."""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        last_error = ""
        for attempt in range(2):
            try:
                raw = self._dispatch(
                    messages,
                    force_json=True,
                    mock_fn=lambda: self._call_mock_decision(system_prompt, user_prompt, context),
                )
                parsed = _extract_json_object(raw)
                ok, err = validate_agent_decision_payload(parsed)
                if ok:
                    source = "llm" if self.config.provider != "mock" else "llm_mock"
                    return parsed, source
                last_error = err
                if attempt == 0 and self.config.provider != "mock":
                    messages.append({"role": "assistant", "content": raw})
                    messages.append(
                        {
                            "role": "user",
                            "content": (
                                f"Your previous JSON failed validation: {err} "
                                "Return ONLY a valid JSON object fixing this issue."
                            ),
                        }
                    )
            except (urllib.error.URLError, TimeoutError, ValueError, RuntimeError, OSError) as exc:
                last_error = str(exc)
                break

        self.fallback_count += 1
        safe = {
            "new_transport": fallback_decision.get("new_transport", "Bus"),
            "sentiment": fallback_decision.get("sentiment", "neutral"),
            "reaction_en": fallback_decision.get(
                "reaction_en",
                "[Simulated] Adjusted transport choice using deterministic fallback rules.",
            ),
            "reaction_ur": fallback_decision.get(
                "reaction_ur",
                "[نقلی ردعمل] متبادل اصولوں کے مطابق سفر کا انتخاب کیا گیا ہے۔",
            ),
            "reasoning_tags": list(fallback_decision.get("reasoning_tags", ["fallback_rules"])),
            "fallback_reason": last_error,
        }
        return safe, "rules_fallback"

    async def batch_generate_decisions(
        self,
        requests: list[dict[str, Any]],
        max_concurrency: int = 4,
    ) -> list[tuple[dict[str, Any], str]]:
        """Execute multiple hero-citizen LLM requests concurrently with bounded parallelism."""
        semaphore = asyncio.Semaphore(max(1, max_concurrency))

        async def _run_one(item: dict[str, Any]) -> tuple[dict[str, Any], str]:
            async with semaphore:
                return await asyncio.to_thread(
                    self.generate_decision_json,
                    item["system_prompt"],
                    item["user_prompt"],
                    item["fallback_decision"],
                    item.get("context"),
                )

        return list(await asyncio.gather(*(_run_one(req) for req in requests)))

    def generate_chat_reply(
        self,
        system_prompt: str,
        history: list[dict[str, str]],
        user_message: str,
        context: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Generate a bilingual chat reply for a clicked citizen in the 3D city."""
        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        for turn in history[-6:]:
            role = turn.get("role", "user")
            content = str(turn.get("content", ""))
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content})
        messages.append({"role": "user", "content": user_message})

        try:
            raw = self._dispatch(
                messages,
                force_json=True,
                mock_fn=lambda: self._call_mock_chat(system_prompt, history, user_message, context),
            )
            parsed = _extract_json_object(raw)
            reply_en = str(parsed.get("reply_en", "")).strip()
            reply_ur = str(parsed.get("reply_ur", "")).strip()
            sentiment = str(parsed.get("sentiment", "neutral")).strip().lower()
            if sentiment not in VALID_SENTIMENTS:
                sentiment = "neutral"
            if reply_en and reply_ur:
                return {
                    "reply_en": reply_en,
                    "reply_ur": reply_ur,
                    "sentiment": sentiment,
                    "simulated": True,
                    "provider": self.config.provider,
                }
        except (urllib.error.URLError, TimeoutError, ValueError, RuntimeError, OSError):
            self.fallback_count += 1

        fallback = json.loads(
            self._call_mock_chat(system_prompt, history, user_message, context)
        )
        fallback["provider"] = "fallback"
        return fallback

    def generate_reflection_notes(self, system_prompt: str, telemetry_prompt: str) -> dict[str, Any]:
        """Optionally enrich deterministic reflector telemetry with LLM root-cause notes."""
        if self.config.provider == "mock":
            return {"llm_summary": None, "provider": "mock"}

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": telemetry_prompt},
        ]
        try:
            raw = self._dispatch(messages, force_json=True)
            parsed = _extract_json_object(raw)
            return {"llm_summary": parsed, "provider": self.config.provider}
        except (urllib.error.URLError, TimeoutError, ValueError, RuntimeError, OSError):
            return {"llm_summary": None, "provider": "fallback"}
