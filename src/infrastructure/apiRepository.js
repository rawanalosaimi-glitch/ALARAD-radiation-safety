/**
 * INFRASTRUCTURE LAYER — apiRepository.js (Phase 3)
 * -----------------------------------------------------------------------
 * Talks to the REAL local hardware backend (hardware/backend/, branch
 * hardware/alarad-prototype-v1) — not deployed anywhere, local-only, see
 * hardware/backend/README.md to run it.
 *
 * This file is used ONLY by the "Live Hardware" view/mode
 * (liveHardwareView.js / liveHardwareService.js). It is deliberately kept
 * separate from mockRepository.js rather than replacing it — every
 * existing view in this app keeps reading mockRepository.js completely
 * unchanged, so "Simulation Mode" (the whole rest of this dashboard) and
 * "Live Hardware Mode" (this one new section) can never have their data
 * mixed by construction: they are different screens backed by different
 * modules, not a shared state object with a mode flag.
 * -----------------------------------------------------------------------
 */

const DEFAULT_BASE_URL = 'http://127.0.0.1:8000';

function getBaseUrl() {
  try {
    return sessionStorage.getItem('alarad_live_base_url') || DEFAULT_BASE_URL;
  } catch {
    return DEFAULT_BASE_URL;
  }
}

function getToken() {
  try {
    return sessionStorage.getItem('alarad_live_token') || null;
  } catch {
    return null;
  }
}

function setToken(token) {
  try {
    if (token) sessionStorage.setItem('alarad_live_token', token);
    else sessionStorage.removeItem('alarad_live_token');
  } catch {
    /* sessionStorage unavailable (e.g. private window) — session just won't persist across reloads */
  }
}

export function isLoggedIn() {
  return !!getToken();
}

export function logout() {
  setToken(null);
}

async function authedFetch(path, options = {}) {
  const token = getToken();
  const resp = await fetch(getBaseUrl() + path, {
    ...options,
    headers: {
      ...(options.headers || {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
  });
  if (resp.status === 401) {
    setToken(null);
  }
  return resp;
}

/** Throws with a readable message on failure; never silently returns fabricated data. */
export async function login(username, password) {
  const resp = await fetch(getBaseUrl() + '/v1/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  });
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}));
    throw new Error(body.detail || `Login failed (HTTP ${resp.status})`);
  }
  const data = await resp.json();
  setToken(data.access_token);
  return data;
}

/**
 * Returns the live device-status list for a facility, or throws. Never
 * returns a cached/last-known list silently on failure — the caller
 * (liveHardwareService.js) is responsible for showing the error state
 * rather than quietly reusing stale data.
 */
export async function fetchDeviceStatus(facilityId) {
  const resp = await authedFetch(`/v1/facilities/${encodeURIComponent(facilityId)}/devices/status`);
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}));
    throw new Error(body.detail || `Failed to fetch device status (HTTP ${resp.status})`);
  }
  return resp.json();
}

export async function fetchRecentReadings(facilityId, deviceId, dataSource) {
  const params = new URLSearchParams({ deviceId, dataSource, limit: '20' });
  const resp = await authedFetch(`/v1/facilities/${encodeURIComponent(facilityId)}/readings?${params}`);
  if (!resp.ok) throw new Error(`Failed to fetch readings (HTTP ${resp.status})`);
  const data = await resp.json();
  return data.items;
}

/** Sends an alert to a specific device. Backend enforces admin/RSO role —
 * this call will fail with 401/403 if the logged-in account lacks it,
 * exactly as it should; this file does not pretend to enforce that itself. */
export async function sendAlertToDevice(deviceId, { level, vibrationPattern, messageShort }) {
  const resp = await authedFetch(`/v1/devices/${encodeURIComponent(deviceId)}/alerts`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ level, vibration_pattern: vibrationPattern, message_short: messageShort }),
  });
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}));
    throw new Error(body.detail || `Failed to send alert (HTTP ${resp.status})`);
  }
  return resp.json();
}
