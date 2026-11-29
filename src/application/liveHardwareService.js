/**
 * APPLICATION LAYER — liveHardwareService.js (Phase 3)
 * Use cases for the Live Hardware view. Polls the real backend — see
 * Phase 3 doc "06 - Near-Real-Time Update Mechanism" for why polling
 * (not WebSocket) was chosen for this phase.
 */
import * as api from '../infrastructure/apiRepository.js';

const POLL_INTERVAL_MS = 5000;
const FACILITY_ID = 'HOSP-A'; // the only facility any bound device in this local prototype has used so far

let pollTimer = null;
let lastError = null;
let lastDevices = [];

export function isLoggedIn() {
  return api.isLoggedIn();
}

export async function login(username, password) {
  return api.login(username, password);
}

export function logout() {
  api.logout();
  stopPolling();
}

export function getLastKnownDevices() {
  return lastDevices;
}

export function getLastError() {
  return lastError;
}

/** onUpdate(devices, error) is called after every poll, success or failure
 * — on failure, devices is the LAST successfully-fetched list, and error is
 * set, so the caller can show a clear "data may be stale / disconnected"
 * state rather than silently freezing a live-looking display. */
export function startPolling(onUpdate) {
  stopPolling();
  const tick = async () => {
    try {
      const devices = await api.fetchDeviceStatus(FACILITY_ID);
      lastDevices = devices;
      lastError = null;
    } catch (err) {
      lastError = err.message || String(err);
    }
    onUpdate(lastDevices, lastError);
  };
  tick();
  pollTimer = setInterval(tick, POLL_INTERVAL_MS);
}

export function stopPolling() {
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
}

export async function sendTestAlert(deviceId, level, messageShort) {
  const vibrationPattern = level === 'critical' ? 'triple_long' : level === 'warning' ? 'single_medium' : 'single_short';
  return api.sendAlertToDevice(deviceId, { level, vibrationPattern, messageShort });
}
