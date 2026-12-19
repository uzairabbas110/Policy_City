"""REST API endpoints (Member 4).  All routes live under /api.

GET routes never change the city.  Only POST /policy/apply and POST
/simulation/reset change the simulation state.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from backend import config, integrations, transport
from backend.csp_gate import PENDING_TEAM_DECISIONS, CSPGate
from backend.errors import SimulationError
from backend.schemas import (
    ChatRequest,
    ChatResponse,
    CitizenProfile,
    CitizenView,
    CSPExperimentResponse,
    CustomPolicyRequest,
    HealthResponse,
    ImprovementRunResponse,
    PolicyApplyResponse,
    PolicyRequest,
    SimulationResults,
)
from backend.simulation import CitySimulation, build_comparison, run_csp_experiment

router = APIRouter(prefix="/api")


def get_sim(request: Request) -> CitySimulation:
    """Return the shared simulation, loading the dataset on first use (503 if it is missing/invalid)."""
    sim: CitySimulation = request.app.state.simulation
    sim.ensure_loaded()
    return sim


def get_results_dir(request: Request) -> Path:
    return request.app.state.results_dir


def _not_ready(owner: str, detail: str) -> HTTPException:
    return HTTPException(status_code=501, detail=f"{owner} is not ready yet: {detail}")


def _policy_summary(sim: CitySimulation) -> Optional[dict[str, Any]]:
    last = sim.last_policy
    return last.model_dump(mode="json", exclude={"citizen_changes"}) if last else None


# --------------------------------------------------------------------------- #
@router.get("/health", response_model=HealthResponse)
def health(request: Request) -> HealthResponse:
    sim: CitySimulation = request.app.state.simulation
    try:
        sim.ensure_loaded()
    except SimulationError:
        pass  # the reason is reported through dataset_error below
    sample = sim._citizens[0].model_dump() if sim.loaded else None  # noqa: SLF001 - real citizen for the probe
    ml, agents, improvement = integrations.ml_status(sample), integrations.agents_status(), integrations.improvement_status()
    return HealthResponse(
        status="ok",
        version=config.API_VERSION,
        dataset_path=str(sim.dataset_path),
        dataset_loaded=sim.loaded,
        dataset_error=None if sim.loaded else sim.dataset_error,
        total_citizens=sim.total_citizens,
        baseline_fare=sim.baseline_fare,
        current_fare=sim.current_fare,
        engine=sim.engine().name,
        modules={"ml_models": ml.usable, "agents": agents.usable, "improvement": improvement.usable},
        module_details={
            "ml_models": ml.as_dict(), "agents": agents.as_dict(), "improvement": improvement.as_dict(),
        },
        csp_default_enabled=config.CSP_ENABLED_DEFAULT,
        csp_bypass_allowed=config.ALLOW_CSP_BYPASS,
        csp_constraints=CSPGate().describe(),
        csp_pending_decisions=PENDING_TEAM_DECISIONS,
        transport_modes={
            "canonical": list(transport.CANONICAL_MODES),
            "modeled": list(transport.MODELED_MODES),
            "other": list(transport.OTHER_MODES),
            "aliases": {label: list(a) for label, a in transport.MODE_ALIASES.items()},
        },
        fare_convention={
            "bus_fare_is": "one_way",
            "trips_per_day": config.TRIPS_PER_DAY,
            "bus_daily_cost": "fare x trips_per_day",
            "rickshaw_fare_per_trip": config.RICKSHAW_FARE_PER_TRIP,
            "daily_budget": "citizen's total daily transport budget in PKR",
        },
    )


@router.get("/citizens", response_model=list[CitizenView])
def list_citizens(
    transport: Optional[str] = Query(default=None, description="Filter by current transport mode"),
    sim: CitySimulation = Depends(get_sim),
) -> list[CitizenView]:
    return sim.citizen_views(transport)


@router.get("/citizens/{citizen_id}", response_model=CitizenProfile)
def get_citizen(
    citizen_id: int,
    include_reaction: bool = Query(default=False, description="Ask Member 2's agent for the citizen's reaction"),
    sim: CitySimulation = Depends(get_sim),
) -> CitizenProfile:
    view = sim.citizen_view(citizen_id)
    data = view.model_dump()
    dataset_cluster = data.pop("cluster", None)   # a "cluster" CSV column must not clash with the profile field
    cluster = integrations.predict_cluster(sim.get_citizen(citizen_id).model_dump())
    if cluster is None and isinstance(dataset_cluster, int) and not isinstance(dataset_cluster, bool):
        cluster = dataset_cluster
    profile = CitizenProfile(**data, cluster=cluster, last_change=sim.last_change(citizen_id))
    if include_reaction:
        if sim.last_policy is None:
            profile.reaction_error = "No policy has been applied yet."
        elif not integrations.agents_available():
            profile.reaction_error = f"Agents module is not ready: {integrations.agents_status().reason}"
        else:
            outcome = {
                "current_transport": view.transport,
                "baseline_transport": view.baseline_transport,
                "daily_transport_cost": view.daily_transport_cost,
                "current_fare": sim.current_fare,
                "change": profile.last_change.model_dump() if profile.last_change else None,
            }
            try:
                reaction = integrations.agent_react(
                    citizen=view.model_dump(), policy=_policy_summary(sim), outcome=outcome
                )
            except (NotImplementedError, SimulationError) as exc:
                profile.reaction_error = str(exc) or "react() is not implemented"
            else:
                if isinstance(reaction, dict):
                    profile.reaction = reaction
                else:
                    profile.reaction_error = "agents.react() must return a dict (e.g. {'reaction': '...'})."
    return profile


@router.post("/policy/apply", response_model=PolicyApplyResponse)
def apply_policy(req: PolicyRequest, sim: CitySimulation = Depends(get_sim)) -> PolicyApplyResponse:
    if req.csp_enabled is False and not config.ALLOW_CSP_BYPASS:
        raise HTTPException(
            status_code=403,
            detail="The CSP gate cannot be switched off for normal policies. Use POST /api/experiment/csp "
                   "to compare CSP ON and OFF (or start the server with POLICY_CITY_ALLOW_CSP_BYPASS=true).",
        )
    return sim.apply_policy(req)


@router.post("/policy/custom", response_model=PolicyApplyResponse)
def apply_custom_policy(req: CustomPolicyRequest, sim: CitySimulation = Depends(get_sim)) -> PolicyApplyResponse:
    """Apply any user-created urban policy across the city simulation."""
    return sim.apply_custom_policy(req)


@router.get("/simulation/results", response_model=SimulationResults)
def simulation_results(sim: CitySimulation = Depends(get_sim)) -> SimulationResults:
    return sim.results()


@router.post("/simulation/reset", response_model=SimulationResults)
def reset_simulation(
    reload: bool = Query(default=False, description="Re-read dataset/citizens.csv from disk"),
    sim: CitySimulation = Depends(get_sim),
) -> SimulationResults:
    sim.reset(reload=reload)
    return sim.results()


@router.post("/agent/chat", response_model=ChatResponse)
def agent_chat(req: ChatRequest, sim: CitySimulation = Depends(get_sim)) -> ChatResponse:
    view = sim.citizen_view(req.citizen_id)  # 404 if unknown
    status = integrations.agents_status()
    if not status.usable:
        raise _not_ready("Agents module (Member 2)", status.reason)
    change = sim.last_change(req.citizen_id)
    context = {
        "history": [turn.model_dump() for turn in req.history],
        "current_fare": sim.current_fare,
        "baseline_fare": sim.baseline_fare,
        "last_policy": _policy_summary(sim),
        "last_change": change.model_dump() if change else None,
    }
    try:
        result: Any = integrations.agent_chat(citizen=view.model_dump(), message=req.message, context=context)
    except NotImplementedError as exc:
        raise _not_ready("Agents module (Member 2)", str(exc) or "chat() is not implemented") from exc
    if isinstance(result, str):
        result = {"reply": result}
    if not isinstance(result, dict) or not isinstance(result.get("reply"), str) or not result["reply"].strip():
        raise HTTPException(status_code=502, detail="agents.chat() must return a non-empty string or a dict with a 'reply' string.")
    details = {k: v for k, v in result.items() if k != "reply"}
    return ChatResponse(citizen_id=req.citizen_id, reply=result["reply"], details=details)


@router.post("/improvement/run", response_model=ImprovementRunResponse)
def run_improvement(sim: CitySimulation = Depends(get_sim)) -> ImprovementRunResponse:
    status = integrations.improvement_status()
    if not status.usable:
        raise _not_ready("Improvement module (Member 2)", status.reason)
    context = {
        "dataset_path": str(sim.dataset_path),
        "current_fare": sim.current_fare,
        "baseline_fare": sim.baseline_fare,
        "last_policy": _policy_summary(sim),
        "results_dir": str(config.RESULTS_DIR),
        # Member 2 MUST call this before accepting a candidate: csp_validate({citizen_id: mode}, old_fare, new_fare)
        "csp_validate": sim.csp_validate,
    }
    try:
        result = integrations.improvement_run(context=context)
    except NotImplementedError as exc:
        raise _not_ready("Improvement module (Member 2)", str(exc) or "run_improvement() is not implemented") from exc
    if not isinstance(result, dict):
        raise HTTPException(status_code=502, detail="run_improvement() must return a dict.")
    winner = result.get("winner")
    if winner is not None and not (isinstance(winner, dict) and winner.get("csp_passed") is True):
        raise HTTPException(
            status_code=502,
            detail="run_improvement() named a winner without csp_passed=true. A candidate that has not "
                   "passed the CSP gate must not be accepted or saved as the winner.",
        )
    return ImprovementRunResponse(status="completed", result=result)


@router.get("/experiment/compare")
def experiment_compare(results_dir: Path = Depends(get_results_dir)) -> dict[str, Any]:
    return build_comparison(results_dir)


@router.post("/experiment/csp", response_model=CSPExperimentResponse)
def experiment_csp(
    req: PolicyRequest,
    sim: CitySimulation = Depends(get_sim),
    results_dir: Path = Depends(get_results_dir),
) -> CSPExperimentResponse:
    """Run one policy from the baseline state with the CSP gate ON and OFF (on copies) and save the results."""
    return CSPExperimentResponse(**run_csp_experiment(sim, req, results_dir))
