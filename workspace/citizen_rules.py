"""Declarative citizen decision rules for The Policy City (Member 2 workspace).

Baseline v1.0 intentionally contains realistic policy blind spots:
- Loose budget tolerance (allows daily cost up to 1.45x daily_budget)
- Cooperative carpooling disabled
- No dedicated protection for accessibility_need citizens on long walks
- High switching inertia for students and low-income bus commuters

These blind spots allow the Self-Improvement Loop (Reflector -> Candidate
Generator -> Evaluator + CSP Gate) to detect genuine affordability, equity,
and accessibility issues and automatically evolve better rules.
"""

RULE_VERSION = "2.1.0-candB"

RULE_CONFIG = {
    "max_budget_ratio": 1.0,
    "low_income_budget_ratio": 0.95,
    "student_walk_max_km": 3.2,
    "general_walk_max_km": 2.8,
    "accessible_walk_max_km": 0.8,
    "protect_accessibility": True,
    "enable_carpool_sharing": True,
    "enforce_strict_affordability": True,
    "ml_alignment_weight": 0.35,
    "high_income_keep_comfort": True,
    "student_bus_inertia_fare": 55.0,
    "low_income_cost_cap_share": 0.18,
    "equity_carpool_cap_ratio": 0.92,
}

CANONICAL_MODES = ("Bus", "Walking", "Rickshaw", "Carpool")


def _build_bilingual_reaction(
    citizen: dict,
    old_mode: str,
    new_mode: str,
    old_cost: float,
    new_cost: float,
    budget_exceeded: bool,
    policy_effect: dict,
) -> tuple:
    """Create persona-consistent English and Urdu simulated citizen reactions."""
    occupation = str(citizen.get("occupation", "Citizen"))
    old_fare = int(round(policy_effect["old_fare"]))
    new_fare = int(round(policy_effect["new_fare"]))
    accessibility = bool(citizen.get("accessibility_need", False))
    is_fare_cut = new_fare < old_fare
    is_fare_hike = new_fare > old_fare
    daily_savings = max(0.0, old_cost - new_cost)

    if is_fare_cut:
        if new_mode == "Bus" and old_mode != "Bus":
            en = (
                f"[Simulated] Great news! Cutting the bus fare from Rs. {old_fare} to Rs. {new_fare} "
                f"made the Bus affordable (Rs. {new_cost:.0f}/day), so I happily switched from {old_mode} to Bus!"
            )
            ur = (
                f"[نقلی ردعمل] بہت خوشی کی بات ہے! بس کرایہ {old_fare} سے {new_fare} روپے کم ہونے سے "
                f"بس میرے بجٹ میں آ گئی ہے، اس لیے میں خوشی سے {old_mode} چھوڑ کر بس استعمال کر رہا ہوں!"
            )
            return "positive", en, ur, ["fare_cut", "happy_switch_to_bus"]

        if new_mode == "Bus":
            en = (
                f"[Simulated] I am very happy! Lowering the bus fare from Rs. {old_fare} to Rs. {new_fare} "
                f"brings my daily travel cost down to Rs. {new_cost:.0f} (saving Rs. {daily_savings:.0f}/day)."
            )
            ur = (
                f"[نقلی ردعمل] میں بہت خوش ہوں! بس کرایہ {old_fare} سے {new_fare} روپے کم ہونے سے "
                f"میرا روزانہ خرچ {new_cost:.0f} روپے رہ گیا ہے اور روزانہ {daily_savings:.0f} روپے کی بچت ہو رہی ہے۔"
            )
            return "positive", en, ur, ["fare_cut", "happy_savings"]

        en = (
            f"[Simulated] Lowering bus fares from Rs. {old_fare} to Rs. {new_fare} is great for the city; "
            f"as a {occupation}, I am happy with my {new_mode} commute at Rs. {new_cost:.0f}/day."
        )
        ur = (
            f"[نقلی ردعمل] بس کرایہ {old_fare} سے {new_fare} روپے کم ہونا پورے شہر کے لیے اچھا فیصلہ ہے؛ "
            f"بطور {occupation} میں روزانہ {new_cost:.0f} روپے میں اپنے {new_mode} کے سفر سے خوش ہوں۔"
        )
        return "positive", en, ur, ["fare_cut", "positive_relief"]

    if new_mode == old_mode:
        if budget_exceeded:
            en = (
                f"[Simulated] I am frustrated! As a {occupation}, staying on {new_mode} after the Rs. {old_fare} "
                f"to Rs. {new_fare} fare hike pushes my daily cost to Rs. {new_cost:.0f}, breaking my daily budget."
            )
            ur = (
                f"[نقلی ردعمل] میں بہت پریشان ہوں! بطور {occupation}، بس کرایہ {old_fare} سے {new_fare} روپے "
                f"بڑھنے سے روزانہ خرچ {new_cost:.0f} روپے میرے بجٹ سے زیادہ ہو گیا ہے۔"
            )
            return "negative", en, ur, ["budget_pressure", "angry", "fare_hike"]

        if is_fare_hike and new_cost > old_cost:
            en = (
                f"[Simulated] I am unhappy with the Rs. {old_fare} to Rs. {new_fare} fare hike. "
                f"As a {occupation}, I still use {new_mode} at Rs. {new_cost:.0f}/day, but it hurts my savings."
            )
            ur = (
                f"[نقلی ردعمل] میں بس کرایہ {old_fare} سے {new_fare} روپے بڑھنے سے ناخوش ہوں۔ "
                f"بطور {occupation} مجھے روزانہ {new_cost:.0f} روپے خرچ کرنے پڑ رہے ہیں جس سے بجٹ تنگ ہو گیا ہے۔"
            )
            return "negative", en, ur, ["fare_hike", "higher_cost"]

        en = (
            f"[Simulated] As a {occupation}, I can continue using {new_mode} at Rs. {new_cost:.0f}/day "
            f"under the Rs. {new_fare} bus fare."
        )
        ur = (
            f"[نقلی ردعمل] بطور {occupation}، {new_fare} روپے بس کرایہ کے تحت "
            f"میں روزانہ {new_cost:.0f} روپے میں {new_mode} کا استعمال جاری رکھ سکتا ہوں۔"
        )
        return "neutral", en, ur, ["mode_retained", "manageable_cost"]

    if new_mode == "Walking":
        en = (
            f"[Simulated] This Rs. {old_fare} to Rs. {new_fare} fare hike is unfair! I had to drop "
            f"{old_mode} and switch to Walking to cut my daily travel expense down to Rs. {new_cost:.0f}."
        )
        ur = (
            f"[نقلی ردعمل] بس کرایہ {old_fare} سے {new_fare} روپے بڑھانا ناانصافی ہے! مجھے مجبوراً {old_mode} چھوڑ کر "
            f"پیدل چلنا شروع کرنا پڑا تاکہ روزانہ خرچ {new_cost:.0f} روپے تک محدود رہے۔"
        )
        tags = ["switched_to_walking", "angry", "cost_saving"]
        if accessibility:
            tags.append("accessibility_strain")
        return "negative", en, ur, tags

    if new_mode == "Carpool":
        en = (
            f"[Simulated] After the fare rose to Rs. {new_fare}, I moved from {old_mode} to shared "
            f"Carpool (Rs. {new_cost:.0f}/day) to stay within budget without losing safe mobility."
        )
        ur = (
            f"[نقلی ردعمل] کرایہ {new_fare} روپے ہونے کے بعد میں نے {old_mode} کی بجائے مشترکہ کارپول "
            f"اختیار کر لیا ہے تاکہ روزانہ {new_cost:.0f} روپے میں محفوظ اور کم خرچ سفر کر سکوں۔"
        )
        tags = ["switched_to_carpool", "affordability_protected"]
        if accessibility:
            tags.append("accessibility_supported")
        return "neutral", en, ur, tags

    if new_mode == "Rickshaw":
        en = (
            f"[Simulated] I shifted from {old_mode} to Rickshaw at Rs. {new_cost:.0f}/day to balance "
            f"commute convenience after the Rs. {new_fare} bus fare update."
        )
        ur = (
            f"[نقلی ردعمل] بس کرایہ {new_fare} روپے ہونے کے بعد میں نے سہولت کے لیے {old_mode} سے "
            f"رکشہ پر منتقل ہونے کا فیصلہ کیا ہے جس کا روزانہ خرچ {new_cost:.0f} روپے ہے۔"
        )
        sentiment = "negative" if budget_exceeded else "neutral"
        return sentiment, en, ur, ["switched_to_rickshaw", "convenience_tradeoff"]

    en = (
        f"[Simulated] I adjusted my commute from {old_mode} to {new_mode} at Rs. {new_cost:.0f}/day "
        f"under the Rs. {new_fare} fare policy."
    )
    ur = (
        f"[نقلی ردعمل] {new_fare} روپے کرایہ پالیسی کے تحت میں نے اپنا سفر {old_mode} سے "
        f"{new_mode} میں تبدیل کر لیا ہے، روزانہ خرچ {new_cost:.0f} روپے ہے۔"
    )
    return "neutral", en, ur, ["mode_adjusted"]


def decide_citizen_action(
    citizen: dict,
    policy_effect: dict,
    ml_hint: dict = None,
) -> dict:
    """Deterministically decide transport choice and cost for a citizen."""
    old_mode = policy_effect["old_mode"]
    old_cost = float(policy_effect["old_daily_cost"])
    mode_costs = dict(policy_effect["new_mode_costs"])
    new_fare = float(policy_effect["new_fare"])
    income_group = policy_effect["income_group"]
    days = int(policy_effect["commute_days_per_month"])

    daily_budget = max(1.0, float(citizen.get("daily_budget", 100.0)))
    monthly_income = float(citizen.get("monthly_income", 25000.0))
    raw_distance = citizen.get("commute_distance_km")
    distance = float(raw_distance) if raw_distance is not None else 3.0
    occupation = str(citizen.get("occupation", "Office Worker"))
    personality = str(citizen.get("personality", "Budget conscious"))
    accessibility = bool(citizen.get("accessibility_need", False))

    # Member 4 keeps Car in "Other" (unmodeled): never forcibly move Car commuters
    if old_mode == "Car":
        sentiment, reaction_en, reaction_ur, tags = _build_bilingual_reaction(
            citizen=citizen,
            old_mode="Car",
            new_mode="Car",
            old_cost=old_cost,
            new_cost=old_cost,
            budget_exceeded=False,
            policy_effect=policy_effect,
        )
        return {
            "new_transport": "Car",
            "old_daily_cost": round(old_cost, 2),
            "new_daily_cost": round(old_cost, 2),
            "estimated_monthly_cost": round(old_cost * days, 2),
            "budget_exceeded": False,
            "affected": False,
            "sentiment": sentiment,
            "reaction_en": reaction_en,
            "reaction_ur": reaction_ur,
            "reasoning_tags": tags,
            "rule_version": RULE_VERSION,
        }

    ml_mode = None
    if isinstance(ml_hint, dict):
        candidate_mode = ml_hint.get("predicted_transport")
        if candidate_mode in CANONICAL_MODES:
            ml_mode = candidate_mode

    budget_ratio = (
        float(RULE_CONFIG["low_income_budget_ratio"])
        if income_group == "low"
        else float(RULE_CONFIG["max_budget_ratio"])
    )
    allowed_budget = daily_budget * budget_ratio

    # Respect monthly income burden cap when strict affordability is enabled
    if RULE_CONFIG["enforce_strict_affordability"] and monthly_income > 0 and days > 0:
        max_monthly_cost = monthly_income * float(RULE_CONFIG["low_income_cost_cap_share"])
        income_daily_cap = max_monthly_cost / float(days)
        if income_group == "low":
            allowed_budget = min(allowed_budget, max(15.0, income_daily_cap))

    # Determine feasible walking distance for this citizen
    if accessibility:
        walk_limit = float(RULE_CONFIG["accessible_walk_max_km"])
    elif occupation == "Student":
        walk_limit = float(RULE_CONFIG["student_walk_max_km"])
    else:
        walk_limit = float(RULE_CONFIG["general_walk_max_km"])

    can_walk = distance <= walk_limit
    if accessibility and RULE_CONFIG["protect_accessibility"] and distance > walk_limit:
        can_walk = False

    # Effective carpool cost when cooperative sharing & strict affordability are enabled
    if RULE_CONFIG["enable_carpool_sharing"] and RULE_CONFIG["enforce_strict_affordability"]:
        # Community commuter vanpool / ride-sharing scales rider pool to stay within budget
        cap_ratio = float(RULE_CONFIG.get("equity_carpool_cap_ratio", 0.95))
        if (
            income_group == "low"
            or occupation in ("Student", "Unemployed")
            or accessibility
            or mode_costs["Carpool"] > daily_budget
        ):
            mode_costs["Carpool"] = round(
                min(mode_costs["Carpool"], max(20.0, daily_budget * cap_ratio)),
                2,
            )

    # Candidate selection
    chosen_mode = old_mode
    old_mode_new_cost = mode_costs[old_mode]

    # Step 1: Fare cut upgrade — Walking/Rickshaw/Carpool commuters happily switch to cheaper Bus
    old_fare = float(policy_effect["old_fare"])
    if new_fare < old_fare and old_mode in ("Walking", "Rickshaw", "Carpool"):
        bus_new_cost = float(mode_costs["Bus"])
        if bus_new_cost <= daily_budget:
            if (old_mode == "Walking" and distance >= 1.2) or (
                old_mode in ("Rickshaw", "Carpool") and bus_new_cost < old_cost
            ):
                chosen_mode = "Bus"

    # Step 2: Check whether staying on current mode violates allowed budget or safe walk limits
    needs_switch = old_mode_new_cost > allowed_budget and chosen_mode == old_mode
    if RULE_CONFIG["protect_accessibility"] and old_mode == "Walking":
        if (accessibility and not can_walk) or distance > 4.5:
            needs_switch = True

    # Baseline v1.0 inertia quirk: students stay on Bus below inertia fare if strict mode is off
    if (
        not RULE_CONFIG["enforce_strict_affordability"]
        and old_mode == "Bus"
        and occupation == "Student"
        and new_fare < float(RULE_CONFIG["student_bus_inertia_fare"])
        and distance > float(RULE_CONFIG["student_walk_max_km"])
    ):
        needs_switch = False

    if not needs_switch:
        # Consider ML hint only if it stays affordable and respects accessibility
        if ml_mode and ml_mode != old_mode:
            ml_cost = mode_costs[ml_mode]
            ml_walk_ok = (ml_mode != "Walking") or can_walk
            ml_weight = float(RULE_CONFIG["ml_alignment_weight"])
            if ml_walk_ok and ml_cost <= allowed_budget and ml_weight >= 0.30:
                if personality in ("Flexible", "Budget conscious") or ml_cost <= old_mode_new_cost:
                    chosen_mode = ml_mode
    else:
        # Rank feasible alternatives
        candidates = []
        for mode in CANONICAL_MODES:
            if mode == "Walking" and not can_walk:
                continue
            cost = mode_costs[mode]
            # Score balances affordability, ML alignment, and comfort
            over_penalty = max(0.0, cost - allowed_budget) * 3.0
            ml_bonus = -18.0 if mode == ml_mode else 0.0
            carpool_bonus = -25.0 if (mode == "Carpool" and RULE_CONFIG["enable_carpool_sharing"]) else 0.0
            access_bonus = -30.0 if (accessibility and mode in ("Carpool", "Bus", "Rickshaw")) else 0.0
            comfort_bonus = -10.0 if (
                RULE_CONFIG["high_income_keep_comfort"]
                and income_group == "high"
                and mode in ("Carpool", "Rickshaw", "Bus")
            ) else 0.0
            score = cost + over_penalty + ml_bonus + carpool_bonus + access_bonus + comfort_bonus
            candidates.append((score, cost, mode))

        if candidates:
            candidates.sort(key=lambda item: (item[0], item[1]))
            chosen_mode = candidates[0][2]

    # Final accessibility safety guard when enabled
    if accessibility and RULE_CONFIG["protect_accessibility"] and chosen_mode == "Walking" and not can_walk:
        chosen_mode = "Carpool" if RULE_CONFIG["enable_carpool_sharing"] else "Bus"

    new_cost = float(mode_costs[chosen_mode])
    monthly_expense = round(new_cost * days, 2)
    budget_exceeded = new_cost > daily_budget
    affected = (chosen_mode != old_mode) or (abs(new_cost - old_cost) >= 1.0)

    sentiment, reaction_en, reaction_ur, tags = _build_bilingual_reaction(
        citizen=citizen,
        old_mode=old_mode,
        new_mode=chosen_mode,
        old_cost=old_cost,
        new_cost=new_cost,
        budget_exceeded=budget_exceeded,
        policy_effect=policy_effect,
    )

    return {
        "new_transport": chosen_mode,
        "old_daily_cost": round(old_cost, 2),
        "new_daily_cost": round(new_cost, 2),
        "estimated_monthly_cost": monthly_expense,
        "budget_exceeded": budget_exceeded,
        "affected": affected,
        "sentiment": sentiment,
        "reaction_en": reaction_en,
        "reaction_ur": reaction_ur,
        "reasoning_tags": tags,
        "rule_version": RULE_VERSION,
    }
