let registrationRatios = null;
let currentUser = null;
let recordsRefreshTimer = null;
let appSettings = { auto_refresh_seconds: 5 };

const API_BASE_URL = window.API_BASE_URL || '';
const ALLOWED_IMAGE_TYPES = new Set(['image/jpeg', 'image/png', 'image/webp', 'image/bmp']);
const ALLOWED_IMAGE_EXTENSIONS = new Set(['jpg', 'jpeg', 'png', 'webp', 'bmp']);

const views = document.querySelectorAll('.view');
const navItems = document.querySelectorAll('.nav-item[data-view]');
const pageTitle = document.getElementById('pageTitle');
const toast = document.getElementById('toast');

const titleMap = {
  dashboard: 'Dashboard',
  registration: 'Registration',
  verification: 'Verification',
  records: 'Records',
  accounts: 'Accounts',
  settings: 'Settings'
};

function showToast(message, type = '') {
  toast.textContent = message;
  toast.className = `toast show ${type}`;
  setTimeout(() => { toast.className = 'toast'; }, 4200);
}

function setLoading(button, isLoading, label) {
  if (!button) return;
  if (isLoading) {
    button.dataset.originalText = button.textContent;
    button.textContent = label || 'Processing...';
    button.disabled = true;
  } else {
    button.textContent = button.dataset.originalText || button.textContent;
    button.disabled = false;
  }
}

function pretty(data) {
  return JSON.stringify(data, null, 2);
}

function escapeHtml(value) {
  return String(value)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');
}

function formatFileSize(bytes) {
  if (!Number.isFinite(bytes)) return '-';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function isSupportedImage(file) {
  const extension = (file.name.split('.').pop() || '').toLowerCase();
  return ALLOWED_IMAGE_TYPES.has(file.type) || ALLOWED_IMAGE_EXTENSIONS.has(extension);
}

function renderUploadPreview(previewId, file) {
  const preview = document.getElementById(previewId);
  if (!preview) return;

  if (!file) {
    preview.hidden = true;
    preview.classList.remove('error');
    preview.innerHTML = '';
    return;
  }

  if (!isSupportedImage(file)) {
    preview.hidden = false;
    preview.classList.add('error');
    preview.innerHTML = '<p class="upload-status">❌ Unsupported file format.</p>';
    return;
  }

  const previewUrl = URL.createObjectURL(file);
  preview.hidden = false;
  preview.classList.remove('error');
  preview.innerHTML = `
    <img src="${previewUrl}" alt="Selected image preview" />
    <dl>
      <div>
        <dt>Selected File:</dt>
        <dd>${escapeHtml(file.name)}</dd>
      </div>
      <div>
        <dt>Size:</dt>
        <dd>${formatFileSize(file.size)}</dd>
      </div>
    </dl>
    <p class="upload-status">✅ Image selected successfully</p>
  `;
  preview.querySelector('img').addEventListener('load', () => URL.revokeObjectURL(previewUrl), { once: true });
}

function selectedSupportedFile(inputId, previewId, emptyMessage) {
  const fileInput = document.getElementById(inputId);
  const file = fileInput.files[0];
  if (!file) {
    showToast(emptyMessage, 'error');
    return null;
  }
  if (!isSupportedImage(file)) {
    renderUploadPreview(previewId, file);
    showToast('Unsupported file format.', 'error');
    return null;
  }
  return file;
}

async function fetchJson(url, options = {}) {
  const res = await fetch(`${API_BASE_URL}${url}`, {
    credentials: 'include',
    headers: options.body instanceof FormData ? undefined : { 'Content-Type': 'application/json' },
    ...options
  });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401) {
    window.location.href = '/login';
    throw new Error(data.message || 'Please log in.');
  }
  if (!res.ok || data.ok === false) {
    throw new Error(data.detail || data.message || `Request failed: ${res.status}`);
  }
  return data;
}

function applyCurrentUser(user) {
  currentUser = user;
  document.getElementById('userChip').textContent = `${user.username} - ${user.role}`;
  document.querySelectorAll('.admin-only').forEach(el => {
    el.hidden = user.role !== 'ADMIN';
  });
}

function switchView(viewId) {
  if (viewId === 'accounts' && currentUser?.role !== 'ADMIN') {
    showToast('Admin access required.', 'error');
    return;
  }
  views.forEach(v => v.classList.toggle('active', v.id === viewId));
  navItems.forEach(n => n.classList.toggle('active', n.dataset.view === viewId));
  pageTitle.textContent = titleMap[viewId] || 'Dashboard';
  if (viewId === 'records') {
    loadRecords();
    startRecordsAutoRefresh();
  } else {
    stopRecordsAutoRefresh();
  }
  if (viewId === 'accounts') loadAccounts();
  if (viewId === 'settings') loadSettings();
}

function startRecordsAutoRefresh() {
  stopRecordsAutoRefresh();
  const seconds = Number(appSettings.auto_refresh_seconds) || 5;
  recordsRefreshTimer = setInterval(() => {
    if (document.querySelector('.view.active')?.id === 'records') {
      loadRecords();
    }
  }, seconds * 1000);
}

function stopRecordsAutoRefresh() {
  if (recordsRefreshTimer) {
    clearInterval(recordsRefreshTimer);
    recordsRefreshTimer = null;
  }
}

navItems.forEach(item => {
  item.addEventListener('click', () => switchView(item.dataset.view));
});

document.getElementById('refreshBtn').addEventListener('click', () => {
  loadSummary();
  loadHealth();
  const active = document.querySelector('.view.active')?.id;
  if (active === 'records') loadRecords();
  if (active === 'accounts') loadAccounts();
  if (active === 'settings') loadSettings();
});

document.getElementById('logoutBtn').addEventListener('click', async () => {
  window.location.href = '/logout';
});

async function loadInitialData() {
  await loadSettings();
  loadSummary();
  loadHealth();
  loadRecords();
}

async function loadSummary() {
  try {
    const data = await fetchJson('/api/summary');
    document.getElementById('statPersons').textContent = data.registered_persons ?? '--';
    document.getElementById('statFeatures').textContent = data.feature_records ?? '--';
    document.getElementById('statIdentities').textContent = data.identity_records ?? '--';
    document.getElementById('statThreshold').textContent = data.threshold ?? '--';
  } catch (err) {
    document.getElementById('statPersons').textContent = '--';
    document.getElementById('statFeatures').textContent = '--';
    document.getElementById('statIdentities').textContent = '--';
    document.getElementById('statThreshold').textContent = '--';
  }
}

async function loadHealth() {
  const healthCard = document.getElementById('systemHealth');
  const pulse = healthCard.querySelector('.pulse');
  const strong = healthCard.querySelector('strong');
  const small = healthCard.querySelector('small');
  try {
    const data = await fetchJson('/api/health');
    document.getElementById('healthOutput').textContent = pretty(data);
    if (data.ok) {
      pulse.className = 'pulse ok';
      strong.textContent = 'System ready';
      small.textContent = `${data.database || 'Database'} connected`;
    } else {
      pulse.className = 'pulse error';
      strong.textContent = 'Database issue';
      small.textContent = data.missing_tables?.length ? `Missing: ${data.missing_tables.join(', ')}` : 'Check DB configuration';
    }
  } catch (err) {
    pulse.className = 'pulse error';
    strong.textContent = 'System offline';
    small.textContent = err.message;
    document.getElementById('healthOutput').textContent = pretty({ ok: false, error: err.message });
  }
}

async function loadRecords() {
  const tbody = document.getElementById('recordsBody');
  const q = document.getElementById('recordSearch').value.trim();
  tbody.innerHTML = '<tr><td colspan="6">Loading records...</td></tr>';
  try {
    const data = await fetchJson(`/api/records?q=${encodeURIComponent(q)}&limit=100`);
    const rows = data.records || [];
    if (!rows.length) {
      tbody.innerHTML = '<tr><td colspan="6">No matching records found.</td></tr>';
      return;
    }
    tbody.innerHTML = rows.map(row => `
      <tr>
        <td><strong>${escapeHtml(row.user_code || '-')}</strong></td>
        <td>${escapeHtml(row.full_name || '-')}</td>
        <td>${escapeHtml(row.document_type || '-')}</td>
        <td>${escapeHtml(row.issuing_authority || 'N/A')}</td>
        <td>${escapeHtml(row.created_by_username || 'N/A')}</td>
        <td>${escapeHtml(row.registration_date || '-')}</td>
      </tr>
    `).join('');
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="6">${escapeHtml(err.message)}</td></tr>`;
  }
}

document.getElementById('searchRecordsBtn').addEventListener('click', loadRecords);
document.getElementById('recordSearch').addEventListener('keydown', (e) => {
  if (e.key === 'Enter') loadRecords();
});

async function loadAccounts() {
  if (currentUser?.role !== 'ADMIN') return;
  const tbody = document.getElementById('accountsBody');
  tbody.innerHTML = '<tr><td colspan="8">Loading accounts...</td></tr>';
  try {
    const data = await fetchJson('/api/accounts');
    const users = data.users || [];
    if (!users.length) {
      tbody.innerHTML = '<tr><td colspan="8">No users found.</td></tr>';
      return;
    }
    tbody.innerHTML = users.map(user => `
      <tr>
        <td><strong>${escapeHtml(user.username || '-')}</strong></td>
        <td>${escapeHtml(user.full_name || '-')}</td>
        <td>${escapeHtml(user.center_name || '-')}</td>
        <td>${escapeHtml(user.role || '-')}</td>
        <td>${escapeHtml(user.phone || '-')}</td>
        <td>${escapeHtml(user.email || '-')}</td>
        <td>${Number(user.is_active) === 1 ? 'Active' : 'Inactive'}</td>
        <td>
          <button class="btn secondary mini" data-action="edit" data-user='${escapeHtml(JSON.stringify(user))}'>Edit</button>
          <button class="btn secondary mini" data-action="toggle" data-id="${user.user_id}" data-active="${Number(user.is_active) === 1 ? 0 : 1}">${Number(user.is_active) === 1 ? 'Deactivate' : 'Activate'}</button>
          <button class="btn secondary mini" data-action="reset" data-id="${user.user_id}">Reset</button>
          <button class="btn secondary mini danger-text" data-action="delete" data-id="${user.user_id}">Delete</button>
        </td>
      </tr>
    `).join('');
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="8">${escapeHtml(err.message)}</td></tr>`;
  }
}

function clearAccountForm() {
  document.getElementById('accountUserId').value = '';
  document.getElementById('accountUsername').value = '';
  document.getElementById('accountPassword').value = '';
  document.getElementById('accountFullName').value = '';
  document.getElementById('accountCenterName').value = '';
  document.getElementById('accountPhone').value = '';
  document.getElementById('accountEmail').value = '';
  document.getElementById('accountRole').value = 'CENTER_USER';
  document.getElementById('accountStatus').value = 'ACTIVE';
}

document.getElementById('accountCancelBtn').addEventListener('click', clearAccountForm);
document.getElementById('refreshAccountsBtn').addEventListener('click', loadAccounts);

document.getElementById('accountsBody').addEventListener('click', async (e) => {
  const button = e.target.closest('button[data-action]');
  if (!button) return;
  const action = button.dataset.action;
  const userId = button.dataset.id;

  try {
    if (action === 'edit') {
      const user = JSON.parse(button.dataset.user);
      document.getElementById('accountUserId').value = user.user_id || '';
      document.getElementById('accountUsername').value = user.username || '';
      document.getElementById('accountPassword').value = '';
      document.getElementById('accountFullName').value = user.full_name || '';
      document.getElementById('accountCenterName').value = user.center_name || '';
      document.getElementById('accountPhone').value = user.phone || '';
      document.getElementById('accountEmail').value = user.email || '';
      document.getElementById('accountRole').value = user.role || 'CENTER_USER';
      document.getElementById('accountStatus').value = Number(user.is_active) === 1 ? 'ACTIVE' : 'INACTIVE';
      return;
    }
    if (action === 'toggle') {
      await fetchJson(`/api/accounts/${userId}/status`, {
        method: 'POST',
        body: JSON.stringify({ is_active: Number(button.dataset.active) })
      });
      showToast('Account status updated.', 'ok');
    }
    if (action === 'reset') {
      const password = window.prompt('Enter a new password for this user:');
      if (!password) return;
      await fetchJson(`/api/accounts/${userId}/reset-password`, {
        method: 'POST',
        body: JSON.stringify({ password })
      });
      showToast('Password reset.', 'ok');
    }
    if (action === 'delete') {
      if (!window.confirm('Delete this user account?')) return;
      await fetchJson(`/api/accounts/${userId}`, { method: 'DELETE' });
      showToast('Account deleted.', 'ok');
    }
    loadAccounts();
  } catch (err) {
    showToast(err.message, 'error');
  }
});

document.getElementById('accountForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const userId = document.getElementById('accountUserId').value;
  const payload = {
    username: document.getElementById('accountUsername').value.trim(),
    password: document.getElementById('accountPassword').value,
    full_name: document.getElementById('accountFullName').value.trim(),
    center_name: document.getElementById('accountCenterName').value.trim(),
    phone: document.getElementById('accountPhone').value.trim(),
    email: document.getElementById('accountEmail').value.trim(),
    role: document.getElementById('accountRole').value,
    is_active: document.getElementById('accountStatus').value === 'ACTIVE' ? 1 : 0
  };
  if (userId) delete payload.password;
  if (!userId && !payload.password) {
    showToast('Password is required for new users.', 'error');
    return;
  }
  setLoading(e.submitter, true, 'Saving...');
  try {
    await fetchJson(userId ? `/api/accounts/${userId}` : '/api/accounts', {
      method: userId ? 'PUT' : 'POST',
      body: JSON.stringify(payload)
    });
    clearAccountForm();
    loadAccounts();
    showToast('Account saved.', 'ok');
  } catch (err) {
    showToast(err.message, 'error');
  } finally {
    setLoading(e.submitter, false);
  }
});

async function loadSettings() {
  try {
    const data = await fetchJson('/api/settings');
    appSettings = data.settings || appSettings;
    document.getElementById('similarityThreshold').value = appSettings.similarity_threshold ?? '';
    document.getElementById('euclideanThreshold').value = appSettings.euclidean_threshold ?? '';
    document.getElementById('autoRefreshSeconds').value = appSettings.auto_refresh_seconds ?? 5;
    document.getElementById('saveSettingsBtn').hidden = !data.can_update;
    document.querySelectorAll('#settingsForm input').forEach(input => {
      input.disabled = !data.can_update;
    });
    if (document.querySelector('.view.active')?.id === 'records') {
      startRecordsAutoRefresh();
    }
  } catch (err) {
    document.getElementById('healthOutput').textContent = pretty({ ok: false, error: err.message });
  }
}

document.getElementById('settingsForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  setLoading(e.submitter, true, 'Saving...');
  try {
    const data = await fetchJson('/api/settings', {
      method: 'PUT',
      body: JSON.stringify({
        similarity_threshold: document.getElementById('similarityThreshold').value,
        euclidean_threshold: document.getElementById('euclideanThreshold').value,
        auto_refresh_seconds: document.getElementById('autoRefreshSeconds').value
      })
    });
    appSettings = data.settings || appSettings;
    showToast('Settings updated.', 'ok');
    loadSummary();
  } catch (err) {
    showToast(err.message, 'error');
  } finally {
    setLoading(e.submitter, false);
  }
});

document.getElementById('captureFaceBtn').addEventListener('click', async (e) => {
  const btn = e.currentTarget;
  const output = document.getElementById('captureOutput');
  const badge = document.getElementById('registrationBadge');
  setLoading(btn, true, 'Capturing...');
  output.textContent = 'Starting webcam capture. Complete the face capture window opened by the backend...';
  try {
    const data = await fetchJson('/api/register/capture-face', { method: 'POST', body: JSON.stringify({}) });
    if (!data.ok) throw new Error(data.message || 'Face capture failed.');
    registrationRatios = data.ratios;
    output.textContent = pretty(data);
    badge.textContent = 'Face captured';
    badge.className = 'badge ok';
    showToast('Face capture completed successfully.', 'ok');
  } catch (err) {
    registrationRatios = null;
    output.textContent = err.message;
    badge.textContent = 'Capture failed';
    badge.className = 'badge error';
    showToast(err.message, 'error');
  } finally {
    setLoading(btn, false);
  }
});

document.getElementById('idImageInput').addEventListener('change', (e) => {
  renderUploadPreview('idImagePreview', e.target.files[0]);
});

document.getElementById('verifyImageInput').addEventListener('change', (e) => {
  renderUploadPreview('verifyImagePreview', e.target.files[0]);
});

document.getElementById('previewOcrBtn').addEventListener('click', async (e) => {
  const btn = e.currentTarget;
  const output = document.getElementById('registrationOutput');
  const selectedFile = selectedSupportedFile('idImageInput', 'idImagePreview', 'Please choose an ID card image first.');
  if (!selectedFile) return;
  const form = new FormData();
  form.append('id_image', selectedFile);
  setLoading(btn, true, 'Processing...');
  output.textContent = 'Running OCR preview...';
  try {
    const data = await fetchJson('/api/ocr-preview', { method: 'POST', body: form });
    output.textContent = pretty(data);
    showToast('OCR preview completed.', 'ok');
  } catch (err) {
    output.textContent = err.message;
    showToast(err.message, 'error');
  } finally {
    setLoading(btn, false);
  }
});

document.getElementById('registrationForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const submitBtn = e.submitter;
  const output = document.getElementById('registrationOutput');
  if (!registrationRatios) {
    showToast('Please complete face capture before registration.', 'error');
    return;
  }
  const selectedFile = selectedSupportedFile('idImageInput', 'idImagePreview', 'Please choose an ID card image.');
  if (!selectedFile) return;
  const form = new FormData();
  form.append('id_image', selectedFile);
  form.append('ratios', JSON.stringify(registrationRatios));
  setLoading(submitBtn, true, 'Processing...');
  output.textContent = 'Running OCR and saving registration transaction...';
  try {
    const data = await fetchJson('/api/register/complete', { method: 'POST', body: form });
    output.textContent = pretty(data);
    document.getElementById('registrationBadge').textContent = 'Registered';
    document.getElementById('registrationBadge').className = 'badge ok';
    showToast(`Registration successful: ${data.user_code || 'record saved'}`, 'ok');
    loadSummary();
    loadRecords();
  } catch (err) {
    output.textContent = err.message;
    showToast(err.message, 'error');
  } finally {
    setLoading(submitBtn, false);
  }
});

document.getElementById('verificationForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const submitBtn = e.submitter;
  const output = document.getElementById('verificationOutput');
  const panel = document.getElementById('verificationPanel');
  const selectedFile = selectedSupportedFile('verifyImageInput', 'verifyImagePreview', 'Please choose a verification image.');
  if (!selectedFile) return;
  const form = new FormData();
  form.append('id_image', selectedFile);
  setLoading(submitBtn, true, 'Processing...');
  output.textContent = 'Processing verification...';
  panel.innerHTML = '<div class="empty-state"><div class="empty-icon">...</div><h3>Verification running</h3><p>Please wait while facial ratios are extracted and matched.</p></div>';
  try {
    const data = await fetchJson('/api/verify', { method: 'POST', body: form });
    output.textContent = pretty(data);
    renderVerificationPanel(data);
    showToast(`Verification status: ${data.status}`, data.verified ? 'ok' : 'error');
  } catch (err) {
    output.textContent = err.message;
    panel.innerHTML = `<div class="result-status failed"><span>Error</span><strong>Verification failed</strong></div><p>${escapeHtml(err.message)}</p>`;
    showToast(err.message, 'error');
  } finally {
    setLoading(submitBtn, false);
  }
});

function renderVerificationPanel(result) {
  const panel = document.getElementById('verificationPanel');
  const status = result.status || 'UNKNOWN';
  const statusClass = status === 'VERIFIED' ? 'verified' : (status === 'NOT VERIFIED' ? 'failed' : 'pending');
  panel.innerHTML = `
    <div class="result-status ${statusClass}">
      <span>Status</span>
      <strong>${escapeHtml(status)}</strong>
      <small>Final score: ${escapeHtml(result.final_score ?? '-')} | Threshold: ${escapeHtml(result.threshold ?? '0.70')}</small>
    </div>
    <div class="detail-grid">
      <div><span>Matched User</span><strong>${escapeHtml(result.matched_user || '-')}</strong></div>
      <div><span>Name</span><strong>${escapeHtml(result.full_name || '-')}</strong></div>
      <div><span>Document</span><strong>${escapeHtml(result.document_type || '-')} / ${escapeHtml(result.document_number || '-')}</strong></div>
      <div><span>Euclidean Similarity</span><strong>${escapeHtml(result.euclidean_similarity ?? '-')}</strong></div>
      <div><span>Cosine Similarity</span><strong>${escapeHtml(result.cosine_similarity ?? '-')}</strong></div>
      <div><span>Final Score</span><strong>${escapeHtml(result.final_score ?? '-')}</strong></div>
      <div><span>DOB</span><strong>${escapeHtml(result.dob || '-')}</strong></div>
      <div><span>Gender</span><strong>${escapeHtml(result.gender || '-')}</strong></div>
      <div><span>Person ID</span><strong>${escapeHtml(result.matched_person_id || '-')}</strong></div>
      <div><span>Feature ID</span><strong>${escapeHtml(result.matched_feature_id || '-')}</strong></div>
    </div>
  `;
}

async function bootstrap() {
  try {
    const data = await fetchJson('/api/auth/me');
    applyCurrentUser(data.user);
    await loadInitialData();
    const pathViewMap = {
      '/dashboard': 'dashboard',
      '/registration': 'registration',
      '/register': 'registration',
      '/verification': 'verification',
      '/verify': 'verification',
      '/records': 'records',
      '/settings': 'settings',
      '/accounts': 'accounts',
      '/user-management': 'accounts'
    };
    switchView(pathViewMap[window.location.pathname] || 'dashboard');
  } catch (err) {
    window.location.href = '/login';
  }
}

window.addEventListener('pageshow', (event) => {
  if (event.persisted) {
    fetch('/api/auth/me', { credentials: 'include', cache: 'no-store' })
      .then(response => {
        if (response.status === 401) window.location.href = '/login';
      })
      .catch(() => {
        window.location.href = '/login';
      });
  }
});

bootstrap();
