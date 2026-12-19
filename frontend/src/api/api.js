/**
 * REST API client for The Policy City FastAPI backend.
 * Uses Vite's /api proxy during `npm run dev` or VITE_API_BASE_URL if configured.
 */

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  const text = await response.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }

  if (!response.ok) {
    const detail =
      typeof data?.detail === "string"
        ? data.detail
        : Array.isArray(data?.detail)
          ? data.detail.map((e) => e.msg || JSON.stringify(e)).join("; ")
          : `Request failed with HTTP ${response.status}`;
    const err = new Error(detail);
    err.status = response.status;
    err.payload = data;
    throw err;
  }

  return data;
}

export function fetchHealth() {
  return request("/api/health");
}

export function fetchCitizens(transport = "") {
  const query = transport ? `?transport=${encodeURIComponent(transport)}` : "";
  return request(`/api/citizens${query}`);
}

export function fetchCitizenProfile(citizenId, includeReaction = true) {
  return request(
    `/api/citizens/${citizenId}?include_reaction=${includeReaction ? "true" : "false"}`
  );
}

export function applyBusFarePolicy(oldFare, newFare) {
  return request("/api/policy/apply", {
    method: "POST",
    body: JSON.stringify({
      policy_type: "bus_fare",
      old_fare: Number(oldFare),
      new_fare: Number(newFare),
    }),
  });
}

export function applyCustomPolicy({
  policyName,
  category,
  description = "",
  oldValue,
  newValue,
  direction = "auto",
}) {
  return request("/api/policy/custom", {
    method: "POST",
    body: JSON.stringify({
      policy_name: String(policyName),
      category: String(category || "Other"),
      description: String(description || ""),
      old_value: Number(oldValue),
      new_value: Number(newValue),
      direction,
    }),
  });
}

export function fetchSimulationResults() {
  return request("/api/simulation/results");
}

export function resetSimulation(reload = false) {
  return request(`/api/simulation/reset?reload=${reload ? "true" : "false"}`, {
    method: "POST",
  });
}

export function chatWithCitizen(citizenId, message, history = []) {
  return request("/api/agent/chat", {
    method: "POST",
    body: JSON.stringify({
      citizen_id: Number(citizenId),
      message,
      history,
    }),
  });
}

export function runSelfImprovement() {
  return request("/api/improvement/run", {
    method: "POST",
  });
}

export function runCspExperiment(oldFare, newFare) {
  return request("/api/experiment/csp", {
    method: "POST",
    body: JSON.stringify({
      policy_type: "bus_fare",
      old_fare: Number(oldFare),
      new_fare: Number(newFare),
    }),
  });
}

export function fetchExperimentComparison() {
  return request("/api/experiment/compare");
}
