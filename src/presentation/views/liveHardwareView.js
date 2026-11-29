/**
 * PRESENTATION LAYER — liveHardwareView.js (Phase 3)
 * Renders the "Live Hardware" view — the ONLY place in this app that reads
 * from the real local backend (via liveHardwareService.js /
 * apiRepository.js). Every other view in this dashboard is completely
 * untouched and keeps showing mockRepository.js data, by construction —
 * this is how "Simulation Mode" and "Live Hardware Mode" stay separate.
 *
 * Reuses the existing .card/.badge/.btn/.sensor-card classes from
 * css/styles.css for visual consistency — no new layout, per the
 * instruction not to redesign the interface.
 */
import * as liveHardware from '../../application/liveHardwareService.js';
import { toast } from '../toast.js';

const STATUS_BADGE_CLASS = {
  online: 'normal',
  stale: 'elevated',
  offline: 'critical',
  sensor_fault: 'critical',
  saturated: 'critical',
};

const STATUS_LABEL = {
  online: 'ONLINE',
  stale: 'STALE — LAST READING OLD',
  offline: 'OFFLINE',
  sensor_fault: 'SENSOR FAULT',
  saturated: 'SENSOR SATURATED',
};

function formatAge(seconds) {
  if (seconds === null || seconds === undefined) return 'never seen';
  if (seconds < 60) return `${Math.round(seconds)}s ago`;
  if (seconds < 3600) return `${Math.round(seconds / 60)}m ago`;
  return `${Math.round(seconds / 3600)}h ago`;
}

function renderLoginForm() {
  document.getElementById('liveHardwarePanel').innerHTML = `
    <div class="card" style="max-width:420px;">
      <h3>Connect to Live Backend</h3>
      <div class="ar-title">تسجيل الدخول للاتصال بالخادم الحقيقي محليًا</div>
      <p style="color:var(--muted);font-size:11.5px;margin:6px 0 12px;">
        Local backend only (see hardware/backend/) — not deployed, no real employee data.
        Requires an admin/RSO account created with
        <code>scripts/create_admin_user.py</code>.
      </p>
      <div class="qbox" style="margin-bottom:8px;"><input id="liveUsername" placeholder="Username" /></div>
      <div class="qbox" style="margin-bottom:10px;"><input id="livePassword" type="password" placeholder="Password" /></div>
      <button class="btn solid sm" data-action="live-login">Connect</button>
      <div id="liveLoginError" style="color:var(--red);font-size:11px;margin-top:8px;"></div>
    </div>`;
}

function deviceCard(device) {
  const statusClass = STATUS_BADGE_CLASS[device.connectivity_status] || 'critical';
  const statusLabel = STATUS_LABEL[device.connectivity_status] || device.connectivity_status.toUpperCase();
  const classBadge = device.device_class === 'real'
    ? '<span class="badge critical" title="Real occupational measurement">REAL</span>'
    : '<span class="badge normal" title="Synthetic test data — never a real exposure measurement">SIMULATED</span>';
  const dose = device.last_dose_rate_uSv_h === null || device.last_dose_rate_uSv_h === undefined
    ? '—' : `${device.last_dose_rate_uSv_h} µSv/h`;
  const battery = device.battery_pct === null || device.battery_pct === undefined ? '—' : `${device.battery_pct}%`;
  const calibration = device.calibration_status || '—';

  return `<div class="card" style="margin-bottom:12px;">
    <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:8px;">
      <div>
        <h3 style="margin-bottom:2px;">${device.device_id}</h3>
        <div class="ar-title" style="margin-bottom:6px;">${device.employee_id} · ${device.facility_id} · ${device.shift_id}</div>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;">
        ${classBadge}
        <span class="badge ${statusClass}">${statusLabel}</span>
      </div>
    </div>
    <div class="sensor-grid" style="margin-top:8px;">
      <div class="sensor-card"><div class="sic">☢</div><div class="sname">Dose Rate</div><div class="sval">${dose}</div></div>
      <div class="sensor-card"><div class="sic">Σ</div><div class="sname">Cumulative (server)</div><div class="sval">${device.server_cumulative_dose_mSv.toFixed(4)}</div><div class="sunit">mSv</div></div>
      <div class="sensor-card"><div class="sic">🔋</div><div class="sname">Battery</div><div class="sval">${battery}</div></div>
      <div class="sensor-card"><div class="sic">⚙</div><div class="sname">Calibration</div><div class="sval" style="font-size:12px;">${calibration}</div></div>
    </div>
    <div class="foot-note" style="margin-top:8px;">Last seen: ${formatAge(device.seconds_since_last_seen)} ${device.last_fault_code ? `· fault_code: <b>${device.last_fault_code}</b>` : ''}</div>
    <div style="margin-top:10px;display:flex;gap:6px;">
      <button class="btn sm" data-action="live-send-alert" data-device-id="${device.device_id}" data-level="warning">Send Warning Alert</button>
      <button class="btn red sm" data-action="live-send-alert" data-device-id="${device.device_id}" data-level="critical">Send Critical Alert</button>
    </div>
  </div>`;
}

function renderDevicesPanel(devices, error) {
  const panel = document.getElementById('liveHardwarePanel');
  const errorBanner = error
    ? `<div class="alert-item critical" style="margin-bottom:12px;"><div><b>Connection problem — showing last known data, not live:</b> ${error}</div></div>`
    : '';
  if (!devices.length) {
    panel.innerHTML = `${errorBanner}<div class="card"><p style="color:var(--muted);">No devices bound yet. Bind one with the backend's /bind endpoint (see hardware/backend/README.md) to see it here.</p>
      <button class="btn sm" style="margin-top:8px;" data-action="live-logout">Log out</button></div>`;
    return;
  }
  panel.innerHTML = `${errorBanner}
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
      <div class="foot-note">Polling the real local backend every 5 seconds. Updated: ${new Date().toLocaleTimeString()}</div>
      <button class="btn ghost sm" data-action="live-logout">Log out</button>
    </div>
    ${devices.map(deviceCard).join('')}`;
}

export function renderLiveHardwareView() {
  if (!liveHardware.isLoggedIn()) {
    renderLoginForm();
    return;
  }
  liveHardware.startPolling(renderDevicesPanel);
}

export async function handleLiveLogin() {
  const username = document.getElementById('liveUsername').value.trim();
  const password = document.getElementById('livePassword').value;
  const errorEl = document.getElementById('liveLoginError');
  try {
    await liveHardware.login(username, password);
    errorEl.textContent = '';
    renderLiveHardwareView();
  } catch (err) {
    errorEl.textContent = err.message || 'Login failed';
  }
}

export function handleLiveLogout() {
  liveHardware.logout();
  renderLiveHardwareView();
}

export async function handleSendLiveAlert(deviceId, level) {
  const message = level === 'critical' ? 'High dose — leave area immediately' : 'Elevated dose — please check your status';
  try {
    await liveHardware.sendTestAlert(deviceId, level, message);
    toast('Alert sent', `${level.toUpperCase()} alert sent to ${deviceId}. Run alert_listener.py for that device to see it received and acknowledged.`);
  } catch (err) {
    toast('Failed to send alert', err.message || String(err));
  }
}
