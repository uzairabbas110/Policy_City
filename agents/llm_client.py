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

from agents.policy_targeting import classify_policy_target, is_citizen_targeted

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


def classify_socioeconomic_tier(citizen: dict[str, Any]) -> str:
    """Return 'student', 'low_income', 'middle_income', or 'high_income'."""
    occ = str(citizen.get("occupation", "")).strip().lower()
    income = float(citizen.get("monthly_income", 25000.0))
    if occ == "student":
        return "student"
    if income <= 25000.0:
        return "low_income"
    if income <= 65000.0:
        return "middle_income"
    return "high_income"


def build_tiered_bilingual_reaction(
    citizen: dict[str, Any],
    policy_label: str,
    old_val: float,
    new_val: float,
    old_mode: str,
    new_mode: str,
    new_daily_cost: float,
    is_favorable: bool,
    is_unfavorable: bool,
    is_affected: bool = True,
    target_label: str = "All Society (Everyone)",
) -> dict[str, Any]:
    """Generate distinct socioeconomic reactions (or unaffected reply when outside target society)."""
    tier = classify_socioeconomic_tier(citizen)
    occ = str(citizen.get("occupation", "Citizen"))
    income = int(round(float(citizen.get("monthly_income", 25000.0))))
    budget = int(round(float(citizen.get("daily_budget", 100.0))))
    switched = old_mode != new_mode

    if not is_affected:
        en = (
            f"[Simulated AI] '{policy_label}' ({old_val:g} → {new_val:g}) only applies to {target_label}. "
            f"As a {occ}, my daily routine and budget are completely unaffected."
        )
        ur = (
            f"[نقلی اے آئی ردعمل] '{policy_label}' ({old_val:g} سے {new_val:g}) صرف {target_label} پر لاگو ہوتی ہے۔ "
            f"بطور {occ} میرے روزمرہ معمول اور بجٹ پر اس کا کوئی اثر نہیں پڑتا۔"
        )
        return {
            "sentiment": "neutral",
            "expression": "unaffected",
            "income_tier": tier,
            "affected": False,
            "reaction_en": en,
            "reaction_ur": ur,
            "tags": ["llm_hero", tier, "unaffected", "outside_target_society"],
        }

    is_schedule_policy = any(
        w in policy_label.lower() for w in ("timing", "schedule", "hour", "shift", "curfew")
    )

    if is_favorable:
        if is_schedule_policy and tier == "student":
            en = (
                f"[Simulated AI] I am overjoyed! Shortening '{policy_label}' ({old_val:g} → {new_val:g}) "
                f"gives students more rest, easier {new_mode} commuting, and time to study!"
            )
            ur = (
                f"[نقلی اے آئی ردعمل] میں بے حد خوش ہوں! '{policy_label}' ({old_val:g} سے {new_val:g}) کم ہونے سے "
                f"طلباء کو آرام، بہتر پڑھائی اور آسان {new_mode} سفر کا موقع ملے گا!"
            )
            return {
                "sentiment": "positive",
                "expression": "overjoyed",
                "income_tier": tier,
                "affected": True,
                "reaction_en": en,
                "reaction_ur": ur,
                "tags": ["llm_hero", "student", "overjoyed", "schedule_relief"],
            }
        if tier in ("student", "low_income"):
            who = "Student" if tier == "student" else f"low-income {occ}"
            if switched:
                en = (
                    f"[Simulated AI] What a huge relief! As a {who} earning Rs. {income:,}/mo, "
                    f"'{policy_label}' ({old_val:g} → {new_val:g}) makes travel affordable again—I'm overjoyed to switch from {old_mode} to {new_mode}!"
                )
                ur = (
                    f"[نقلی اے آئی ردعمل] بہت بڑا ریلیف! بطور {occ} (ماہانہ آمدن {income:,} روپے)، '{policy_label}' "
                    f"({old_val:g} سے {new_val:g}) سے سفر آسان ہو گیا ہے—میں خوشی سے {old_mode} چھوڑ کر {new_mode} اپنا رہا ہوں!"
                )
            else:
                en = (
                    f"[Simulated AI] I am overjoyed! As a {who} on Rs. {income:,}/mo (budget Rs. {budget}/day), "
                    f"'{policy_label}' ({old_val:g} → {new_val:g}) gives me huge daily savings on {new_mode}!"
                )
                ur = (
                    f"[نقلی اے آئی ردعمل] میں بے حد خوش ہوں! بطور {occ} ({income:,} روپے آمدن) '{policy_label}' "
                    f"({old_val:g} سے {new_val:g}) سے میرے {new_mode} کے روزانہ اخراجات میں بڑی بچت ہو رہی ہے!"
                )
            return {
                "sentiment": "positive",
                "expression": "overjoyed",
                "income_tier": tier,
                "affected": True,
                "reaction_en": en,
                "reaction_ur": ur,
                "tags": ["llm_hero", tier, "overjoyed", "fare_relief"],
            }

        if tier == "middle_income":
            en = (
                f"[Simulated AI] Very pleased with '{policy_label}' ({old_val:g} → {new_val:g}). "
                f"On a middle-income salary (Rs. {income:,}/mo), this eases monthly bills—great step toward keeping transport affordable."
            )
            ur = (
                f"[نقلی اے آئی ردعمل] '{policy_label}' ({old_val:g} سے {new_val:g}) ایک اچھا قدم ہے۔ "
                f"متوسط آمدن ({income:,} روپے) میں ماہانہ اخراجات کم ہونا خوش آئند ہے۔"
            )
            return {
                "sentiment": "positive",
                "expression": "pleased",
                "income_tier": tier,
                "affected": True,
                "reaction_en": en,
                "reaction_ur": ur,
                "tags": ["llm_hero", tier, "pleased", "supportive_review"],
            }

        # high_income
        en = (
            f"[Simulated AI] On my Rs. {income:,}/mo income, '{policy_label}' ({old_val:g} → {new_val:g}) barely changes my routine, "
            f"but I appreciate seeing fairer prices for students and lower-income commuters."
        )
        ur = (
            f"[نقلی اے آئی ردعمل] میری {income:,} روپے ماہانہ آمدن پر اس کا زیادہ اثر نہیں پڑتا، "
            f"البتہ طلباء اور کم آمدن شہریوں کے لیے '{policy_label}' ایک قابلِ ستائش سہولت ہے۔"
        )
        return {
            "sentiment": "positive",
            "expression": "appreciative",
            "income_tier": tier,
            "affected": True,
            "reaction_en": en,
            "reaction_ur": ur,
            "tags": ["llm_hero", tier, "appreciative", "unbothered_positive"],
        }

    if is_unfavorable:
        if is_schedule_policy and tier == "student":
            en = (
                f"[Simulated AI] Outrageous! Increasing '{policy_label}' ({old_val:g} → {new_val:g}) exhausts students—"
                f"longer hours leave no time for homework or rest, and make our daily {new_mode} commute miserable!"
            )
            ur = (
                f"[نقلی اے آئی ردعمل] یہ سراسر زیادتی ہے! '{policy_label}' ({old_val:g} سے {new_val:g}) بڑھانے سے "
                f"طلباء سخت تھکن کا شکار ہو رہے ہیں—ہوم ورک اور روزانہ {new_mode} کے سفر کے لیے وقت ہی نہیں بچتا!"
            )
            return {
                "sentiment": "negative",
                "expression": "most_angry",
                "income_tier": tier,
                "affected": True,
                "reaction_en": en,
                "reaction_ur": ur,
                "tags": ["llm_hero", "student", "most_angry", "schedule_burden"],
            }
        if tier == "student":
            switch_note = (
                f"and forces me off {old_mode} to {new_mode}"
                if switched
                else f"while pushing my {new_mode} cost to Rs. {new_daily_cost:.0f}/day"
            )
            en = (
                f"[Simulated AI] Outrageous! As a Student on only Rs. {income:,}/mo (Rs. {budget}/day budget), "
                f"'{policy_label}' ({old_val:g} → {new_val:g}) destroys my pocket money {switch_note}—students cannot afford this!"
            )
            ur = (
                f"[نقلی اے آئی ردعمل] یہ سراسر ناانصافی ہے! بطور Student صرف {income:,} روپے ماہانہ میں "
                f"'{policy_label}' ({old_val:g} سے {new_val:g}) میرا {budget} روپے کا روزانہ بجٹ تباہ کر رہا ہے—طلباء یہ بوجھ نہیں اٹھا سکتے!"
            )
            return {
                "sentiment": "negative",
                "expression": "most_angry",
                "income_tier": tier,
                "affected": True,
                "reaction_en": en,
                "reaction_ur": ur,
                "tags": ["llm_hero", "student", "most_angry", "budget_crisis"],
            }

        if tier == "low_income":
            switch_note = (
                f"forcing me to abandon {old_mode} for {new_mode}"
                if switched
                else f"leaving my {new_mode} expense at Rs. {new_daily_cost:.0f}/day against a Rs. {budget} budget"
            )
            en = (
                f"[Simulated AI] I am furious! On a low salary of Rs. {income:,}/mo as a {occ}, "
                f"'{policy_label}' ({old_val:g} → {new_val:g}) hits working families hardest, {switch_note}!"
            )
            ur = (
                f"[نقلی اے آئی ردعمل] میں سخت غصے میں ہوں! بطور {occ} صرف {income:,} روپے کم تنخواہ میں "
                f"'{policy_label}' ({old_val:g} سے {new_val:g}) غریب مزدور طبقے پر ظلم ہے—میرا {budget} روپے کا بجٹ جواب دے گیا ہے!"
            )
            return {
                "sentiment": "negative",
                "expression": "most_angry",
                "income_tier": tier,
                "affected": True,
                "reaction_en": en,
                "reaction_ur": ur,
                "tags": ["llm_hero", "low_income", "most_angry", "affordability_shock"],
            }

        if tier == "middle_income":
            en = (
                f"[Simulated AI] I'm not panicking on Rs. {income:,}/mo as a {occ}, but '{policy_label}' ({old_val:g} → {new_val:g}) "
                f"squeezes monthly savings. My review: the city should keep fares lower or introduce monthly commuter discounts."
            )
            ur = (
                f"[نقلی اے آئی ردعمل] بطور {occ} ({income:,} روپے متوسط آمدن) میں گزارا تو کر لوں گا، لیکن '{policy_label}' "
                f"({old_val:g} سے {new_val:g}) سے بجٹ تنگ ہو رہا ہے۔ میری تجویز ہے کہ کرائے کم رکھے جائیں یا ماہانہ رعایت دی جائے۔"
            )
            return {
                "sentiment": "neutral",
                "expression": "concerned_review",
                "income_tier": tier,
                "affected": True,
                "reaction_en": en,
                "reaction_ur": ur,
                "tags": ["llm_hero", "middle_income", "concerned_review", "suggests_lower_prices"],
            }

        # high_income: least bothered, calm expression
        en = (
            f"[Simulated AI] Honestly, '{policy_label}' ({old_val:g} → {new_val:g}) doesn't really bother me on my Rs. {income:,}/mo salary—"
            f"my {new_mode} commute stays unchanged, though I can see why lower-income residents are upset."
        )
        ur = (
            f"[نقلی اے آئی ردعمل] سچ کہوں تو {income:,} روپے ماہانہ آمدن کے ساتھ '{policy_label}' ({old_val:g} سے {new_val:g}) "
            f"سے مجھے کوئی خاص فرق نہیں پڑتا، میرا {new_mode} کا سفر معمول کے مطابق ہے، البتہ کم آمدن لوگوں کی پریشانی سمجھ آتی ہے۔"
        )
        return {
            "sentiment": "neutral",
            "expression": "unbothered",
            "income_tier": tier,
            "affected": True,
            "reaction_en": en,
            "reaction_ur": ur,
            "tags": ["llm_hero", "high_income", "unbothered", "wealth_buffer"],
        }

    # Neutral / unchanged
    en = (
        f"[Simulated AI] As a {occ} ({tier.replace('_', ' ')}), '{policy_label}' keeps my daily {new_mode} commute "
        f"steady at Rs. {new_daily_cost:.0f}/day."
    )
    ur = (
        f"[نقلی اے آئی ردعمل] بطور {occ}، '{policy_label}' کے تحت میرا روزانہ {new_mode} کا سفر "
        f"{new_daily_cost:.0f} روپے میں معمول کے مطابق جاری ہے۔"
    )
    return {
        "sentiment": "neutral",
        "expression": "neutral",
        "income_tier": tier,
        "affected": True,
        "reaction_en": en,
        "reaction_ur": ur,
        "tags": ["llm_hero", tier, "stable"],
    }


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
        policy_name = str(policy_effect.get("policy_type", "bus_fare"))
        policy_label = "Public Bus Fare" if policy_name == "bus_fare" else policy_name
        is_fare_cut = new_fare < old_fare
        is_fare_hike = new_fare > old_fare

        tiered = build_tiered_bilingual_reaction(
            citizen=citizen,
            policy_label=policy_label,
            old_val=old_fare,
            new_val=new_fare,
            old_mode=old_mode,
            new_mode=chosen_mode,
            new_daily_cost=new_cost,
            is_favorable=is_fare_cut,
            is_unfavorable=is_fare_hike,
        )
        tags = list(tiered["tags"])
        if accessibility:
            tags.append("accessibility_need")

        return json.dumps(
            {
                "new_transport": chosen_mode,
                "sentiment": tiered["sentiment"],
                "expression": tiered["expression"],
                "income_tier": tiered["income_tier"],
                "reaction_en": tiered["reaction_en"],
                "reaction_ur": tiered["reaction_ur"],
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
        current_mode = str(latest.get("new_transport", citizen.get("transport", "Bus")))
        old_mode = str(latest.get("old_transport", citizen.get("baseline_transport", current_mode)))
        daily_cost = float(latest.get("new_daily_cost") or citizen.get("daily_transport_cost") or 0.0)
        old_fare = float(policy.get("old_fare", 50.0))
        new_fare = float(policy.get("new_fare", old_fare))
        policy_name = str(policy.get("policy", policy.get("policy_type", "bus_fare")))
        fairness = policy.get("fairness") if isinstance(policy.get("fairness"), dict) else {}
        custom_mood = fairness.get("sentiment") if fairness.get("custom_policy") else None
        msg_lower = user_message.lower()

        is_favorable = (
            custom_mood == "positive"
            or (custom_mood is None and (new_fare < old_fare or "decreas" in msg_lower or "lower" in msg_lower or "cut" in msg_lower))
        )
        is_unfavorable = (
            custom_mood == "negative"
            or (custom_mood is None and (new_fare > old_fare or "increas" in msg_lower or "hike" in msg_lower or "rais" in msg_lower or "80" in msg_lower or "60" in msg_lower))
        )
        if is_favorable and custom_mood != "negative" and not (new_fare > old_fare):
            is_unfavorable = False

        policy_label = "Public Bus Fare" if policy_name == "bus_fare" else policy_name
        target_info = classify_policy_target(
            policy_label,
            str(fairness.get("category", "Other")),
            str(fairness.get("description", "")),
        )
        target_scope = str(fairness.get("target_scope") or target_info["scope"])
        target_label = str(fairness.get("target_label") or target_info["label"])
        is_affected = is_citizen_targeted(citizen, target_scope)

        tiered = build_tiered_bilingual_reaction(
            citizen=citizen,
            policy_label=policy_label,
            old_val=old_fare,
            new_val=new_fare,
            old_mode=old_mode,
            new_mode=current_mode,
            new_daily_cost=daily_cost,
            is_favorable=is_favorable,
            is_unfavorable=is_unfavorable,
            is_affected=is_affected,
            target_label=target_label,
        )

        return json.dumps(
            {
                "reply_en": tiered["reaction_en"],
                "reply_ur": tiered["reaction_ur"],
                "sentiment": tiered["sentiment"],
                "expression": tiered["expression"],
                "income_tier": tiered["income_tier"],
                "affected": is_affected,
                "target_scope": target_scope,
                "target_label": target_label,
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
                    "expression": parsed.get("expression", "neutral"),
                    "income_tier": parsed.get("income_tier", "middle_income"),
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
