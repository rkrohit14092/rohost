'use strict';
/* Rohost frontend — talks to the Python backend via /api/* (proxied
   by ui/server.mjs). No framework, no build step. */
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g,
  (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;',
           "'": '&#39;'}[c]));
async function api(path, opts) {
  const r = await fetch(path, opts);
  const text = await r.text();
  let data = null;
  try { data = JSON.parse(text); } catch (e) { /* not json */ }
  if (!r.ok) throw new Error((data && data.error) || ('HTTP ' + r.status));
  return data;
}
const post = (path, body) => api(path, {method: 'POST',
  headers: {'Content-Type': 'application/json'},
  body: JSON.stringify(body || {})});

/* animated mascot: Rohost's mint coder creature (assets/logo.png,
   cropped head/ears); CSS floats it idle, bobs+glows while working,
   wiggles on hover. Old house SVG kept as assets/logo.svg. */
const MASCOT = '<img class="logo-mark mascot m-bob" src="/logo.png"'
  + ' alt="" aria-hidden="true">';
$('brand-mark').innerHTML = MASCOT;
$('welcome-avatar').innerHTML = MASCOT;
let toastTimer = null;
function toast(msg) {
  const el = $('toast');
  el.textContent = msg;
  el.classList.add('on');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('on'), 4200);
}
/* thinking state: body.working grows the top-center mascot avatar
   to double size (54px idle -> 108px) with faster bob, glow and
   ring pulse; the pill below it shows the live activity
   ("Thinking…", "Opening page…", "Running tests…"). */
/* mascot variants per task: idle logo, thinking, browsing, coding,
   success (3s after done); approval waiting = thinking + badge */
const MASCOT_STATES = {idle: '/logo.png',
  thinking: '/mascot/thinking.png', browsing: '/mascot/browsing.png',
  coding: '/mascot/coding.png', success: '/mascot/success.png'};
for (const src of Object.values(MASCOT_STATES)) {
  const i = new Image(); i.src = src;  // preload for instant crossfade
}
let workingCount = 0, activityState = 'thinking', approvalWaiting = 0;
let mascotState = 'idle', successUntil = 0, successTimer = null;
let statusLabel = 'Thinking';
let browserUsedInTask = false;  // close browser tab when task ends
/* live status pill under the avatar; chip labels are the source */
const STATUS_TEXT = {'Opening browser': 'Opening page…',
  'Waiting for your approval': 'Waiting for approval…'};
function setStatus(label) {
  if (label) statusLabel = label;
  const el = $('mascot-status');
  if (!el) return;
  el.textContent = approvalWaiting > 0
    ? 'Waiting for approval…'
    : (STATUS_TEXT[statusLabel] || (statusLabel + '…'));
}
function paintMascot(state) {
  if (state === mascotState) return;
  mascotState = state;
  const front = $('mascot-front'), back = $('mascot-back');
  if (!front || !back) return;
  const showing = front.classList.contains('on') ? front : back;
  const hidden = showing === front ? back : front;
  hidden.src = MASCOT_STATES[state] || MASCOT_STATES.idle;
  hidden.classList.add('on'); showing.classList.remove('on');
  $('thinking-avatar').dataset.state = state;
}
function refreshMascot() {
  const badge = $('mascot-badge');
  if (badge) {
    badge.hidden = !approvalWaiting;
    badge.textContent = approvalWaiting || '';
  }
  if (approvalWaiting > 0) paintMascot('thinking');
  else if (workingCount > 0) paintMascot(activityState);
  else if (Date.now() < successUntil) paintMascot('success');
  else paintMascot('idle');
}
function setApprovalWaiting(n) {
  approvalWaiting = Math.max(0, n || 0);
  $('thinking-avatar').classList.toggle('waiting', approvalWaiting > 0);
  setStatus();
  refreshMascot();
}
function mascotForActivity(activity) {
  const label = chipLabel(activity) || '';
  if (label === 'Opening browser') browserUsedInTask = true;
  if (label === 'Opening browser' || label === 'Researching')
    activityState = 'browsing';
  else if (['Running tests', 'Working on files', 'Reading files',
            'Running command', 'Saving file'].includes(label))
    activityState = 'coding';
  else if (label) activityState = 'thinking';
  if (label) setStatus(label);
  refreshMascot();
}
function setWorking(on, ok) {
  workingCount = Math.max(0, workingCount + (on ? 1 : -1));
  const active = workingCount > 0;
  document.body.classList.toggle('working', active);
  const avatar = $('thinking-avatar');
  avatar.dataset.tip = active ? 'Rohost is working…' : 'Rohost';
  avatar.setAttribute('aria-label',
    active ? 'Rohost is working' : 'Rohost');
  if (on) {
    activityState = 'thinking'; successUntil = 0;
    document.body.classList.remove('celebrating');
    clearTimeout(successTimer);
    setStatus('Thinking');
  } else if (!active && ok !== false) {
    /* success mascot + "Done ✓" pill briefly, avatar stays big */
    successUntil = Date.now() + 3000;
    document.body.classList.add('celebrating');
    const el = $('mascot-status');
    if (el && !approvalWaiting) el.textContent = 'Done ✓';
    clearTimeout(successTimer);
    successTimer = setTimeout(() => {
      document.body.classList.remove('celebrating');
      refreshMascot();
    }, 3050);
  } else if (!active) {
    document.body.classList.remove('celebrating');
  }
  refreshMascot();
}

/* ---------- navigation ---------- */
const ICONS = {
  chat: '<path d="M21 11.5a8.5 8.5 0 0 1-8.5 8.5c-1.5 0-3-.4-4.2-1.1L3 20l1.1-5.3A8.5 8.5 0 1 1 21 11.5z"/>',
  goals: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1" fill="currentColor"/>',
  schedules: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  approvals: '<path d="M12 3l7 3v5c0 5-3.5 8.5-7 10-3.5-1.5-7-5-7-10V6z"/><path d="m9 12 2 2 4-4"/>',
  library: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  memory: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
  notifications: '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>',
};
const VIEWS = [['chat', 'Chat'], ['goals', 'Goals'],
  ['schedules', 'Schedules'], ['approvals', 'Approvals'],
  ['library', 'Library / Files'], ['memory', 'Memory'],
  ['notifications', 'Notifications'], ['settings', 'Settings']];
let currentView = 'chat';
let currentChatId = null;
let currentChatTitle = 'Rohost';

const nav = $('nav');
for (const [view, label] of VIEWS) {
  const b = document.createElement('button');
  b.type = 'button'; b.dataset.view = view; b.title = label;
  b.setAttribute('aria-label', label);
  b.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"'
    + ' stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
    + ICONS[view] + '</svg><span class="lbl">' + label + '</span>'
    + '<span class="badge" id="b-' + view + '"></span>';
  b.onclick = () => showView(view);
  nav.appendChild(b);
}
function showView(view) {
  currentView = view;
  document.querySelectorAll('.view').forEach((el) =>
    el.classList.toggle('active', el.id === 'view-' + view));
  nav.querySelectorAll('button').forEach((b) =>
    b.classList.toggle('active', b.dataset.view === view));
  $('view-title').textContent = view === 'chat' ? currentChatTitle
    : (VIEWS.find((v) => v[0] === view) || [])[1] || 'Rohost';
  if (view === 'settings') { copilotStatus(); loadSettings(); }
  if (view !== 'chat') refreshState();
  if (view === 'notifications') {
    post('/api/notifications/read').then(() => refreshState(true))
      .catch(() => {});
  }
  if (view === 'library') refreshFiles();
}
window.showView = showView;

/* collapsible rail */
function setSidebar(expanded) {
  document.documentElement.dataset.sidebar = expanded ? 'expanded' : 'collapsed';
  try { localStorage.setItem('rohost-sidebar',
    expanded ? 'expanded' : 'collapsed'); } catch (e) {}
  $('sidebar-toggle').setAttribute('aria-expanded', String(expanded));
  $('sidebar-toggle').title = (expanded ? 'Collapse' : 'Expand')
    + ' sidebar (Ctrl+B)';
}
$('sidebar-toggle').onclick = () =>
  setSidebar(document.documentElement.dataset.sidebar !== 'expanded');
document.addEventListener('keydown', (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'b'
      && !/TEXTAREA|INPUT|SELECT/.test(document.activeElement.tagName)) {
    e.preventDefault();
    setSidebar(document.documentElement.dataset.sidebar !== 'expanded');
  }
});
setSidebar(document.documentElement.dataset.sidebar === 'expanded');

/* ---------- version stamp ---------- */
async function loadVersion() {
  try {
    const v = await api('/api/version');
    const stamp = 'Rohost ' + v.stamp;
    $('build-stamp').textContent = stamp;
    $('side-version').textContent = stamp;
    $('about-version').textContent = v.stamp;
  } catch (e) {
    $('build-stamp').textContent = 'Rohost (backend unreachable)';
  }
}

/* ---------- state panels ---------- */
function badge(view, n) {
  const el = $('b-' + view);
  if (!el) return;
  el.textContent = n || '';
  el.classList.toggle('on', !!n);
}
function items(el, list, render, emptyText) {
  el.innerHTML = list && list.length
    ? list.map(render).join('')
    : '<div class="empty">' + esc(emptyText) + '</div>';
}
let lastApprovals = [];
async function refreshState(force) {
  let s;
  try { s = await api('/api/state'); } catch (e) { return; }
  if (!s || typeof s !== 'object') return;
  const sig = JSON.stringify(s);
  if (!force && sig === window._stateSig) return;
  window._stateSig = sig;
  items($('list-goals'), s.goals, (g) =>
    '<div class="item"><div class="t">' + esc(g.title) + '</div>'
    + (g.detail ? '<div class="d">' + esc(g.detail) + '</div>' : '')
    + '</div>', 'No active goals yet. Tell Rohost what you are working towards.');
  items($('list-schedules'), s.schedules, (j) =>
    '<div class="item"><div class="t">' + esc(j.name) + '</div><div class="d">'
    + esc(j.schedule) + ' · next ' + esc(j.next_run) + '\n' + esc(j.prompt)
    + '</div></div>', 'Nothing scheduled. Ask Rohost to check something daily.');
  lastApprovals = s.approvals || [];
  renderInlineApprovals(lastApprovals, s.signin_requests || []);
  badge('approvals', lastApprovals.length + (s.signin_requests || []).length);
  setApprovalWaiting(lastApprovals.length + (s.signin_requests || []).length);
  renderSigninCard((s.signin_requests || [])[0] || null, s.vault);
  items($('list-approvals'), lastApprovals, (a) =>
    '<div class="item"><div class="t">'
    + esc((a.payload && a.payload.action) || a.action) + '</div><div class="d">'
    + esc((a.payload && (a.payload.description || a.payload.url
        || a.payload.path || a.payload.selector))
        || 'Rohost needs your permission for this action.') + '</div>'
    + '<div class="row"><button class="btn primary" data-approve="' + a.id
    + '">Approve</button><button class="btn danger" data-deny="' + a.id
    + '">Deny</button></div></div>',
    'Nothing waiting for your permission.');
  items($('list-memory'), s.memories, (m) =>
    '<div class="item"><div class="d" style="color:var(--text)">'
    + esc(m.text) + '</div><div class="meta">' + esc(m.created || '')
    + '</div></div>', 'Nothing remembered yet.');
  items($('list-notifications'), s.notifications, (n) =>
    '<div class="item"><div class="t">' + esc(n.title || 'Update')
    + '</div><div class="d">' + esc(n.body || '') + '</div>'
    + '<div class="meta">' + esc(n.created || '') + '</div></div>',
    'No notifications yet.');
  badge('notifications', (s.notifications || []).filter((n) => !n.read).length);
  document.querySelectorAll('[data-approve],[data-deny]').forEach((b) => {
    b.onclick = () => decideApproval(
      Number(b.dataset.approve || b.dataset.deny), !!b.dataset.approve);
  });
}
/* ---------- secure sign-in card ----------
   Appears live (state poll) when the browser lands on a sign-in
   page with no saved credential. The password is POSTed only to
   the localhost backend, which stores it in the OS keychain; it
   is never shown, logged, or kept in the page after submit. */
let signinCardId = null;
function renderSigninCard(req, vaultInfo) {
  const overlay = $('signin-overlay');
  if (!req) {
    if (signinCardId !== null) {
      signinCardId = null;
      $('signin-password').value = '';
      overlay.style.display = 'none';
    }
    return;
  }
  if (signinCardId === req.id) return;  // already showing; keep typing
  signinCardId = req.id;
  const store = (vaultInfo && vaultInfo.store) || 'OS keychain';
  $('signin-title').textContent = 'Sign in to ' + req.site;
  $('signin-desc').textContent = 'Rohost reached the ' + req.site
    + ' sign-in page and needs your credentials to continue. '
    + 'The page is live in the Browser panel.';
  $('signin-note').textContent = 'Saved in ' + store
    + ' on this machine only — never in chat, files, or logs. '
    + 'Next time Rohost will ask your approval and sign in itself.';
  $('signin-error').style.display = 'none';
  $('signin-username').value = '';
  $('signin-password').value = '';
  overlay.style.display = 'flex';
  setBrowserPanel(true);
  notifyPermission('Rohost needs sign-in',
    'Enter credentials for ' + req.site + ' in the secure card.');
  $('signin-username').focus();
}
async function submitSignin() {
  if (signinCardId === null || window._signinBusy) return;
  if (!$('signin-username').value.trim() || !$('signin-password').value) {
    const err = $('signin-error');
    err.textContent = 'Enter both username and password.';
    err.style.display = '';
    return;
  }
  window._signinBusy = true;
  $('signin-submit').disabled = true;
  const username = $('signin-username').value.trim();
  const passwordEl = $('signin-password');
  const password = passwordEl.value;
  passwordEl.value = '';  // clear immediately, whatever happens
  try {
    const r = await post('/api/signin',
      {id: signinCardId, username, password});
    if (r.error) {
      const err = $('signin-error');
      err.textContent = r.error;
      err.style.display = '';
      return;
    }
    signinCardId = null;
    $('signin-overlay').style.display = 'none';
    addMsg('agent', r.note || 'Signing in…');
  } catch (e) {
    const err = $('signin-error');
    err.textContent = 'Could not reach Rohost: ' + e.message;
    err.style.display = '';
  }
  window._signinBusy = false;
  $('signin-submit').disabled = false;
  refreshState(true);
}
$('signin-submit').onclick = submitSignin;
$('signin-password').addEventListener('keydown', (e) => {
  if (e.key === 'Enter') submitSignin();
});
$('signin-cancel').onclick = async () => {
  if (signinCardId === null) return;
  $('signin-password').value = '';
  try { await post('/api/signin', {id: signinCardId, cancel: true}); }
  catch (e) { /* card expires server-side anyway */ }
  signinCardId = null;
  $('signin-overlay').style.display = 'none';
  refreshState();
};

/* Inline approval cards IN THE CHAT + notification + title flash.
   A badge alone is too easy to miss while Rohost waits. */
const _inlineCards = new Map();
let _titleFlash = null;
const _origTitle = document.title;
function notifyPermission(title, body) {
  toast(title + ' — ' + body);
  try {
    if ('Notification' in window) {
      if (Notification.permission === 'granted') {
        new Notification(title, {body});
      } else if (Notification.permission === 'default') {
        Notification.requestPermission().then((p) => {
          if (p === 'granted') new Notification(title, {body});
        }).catch(() => {});
      }
    }
  } catch (e) {}
  try {  // soft beep, optional
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const o = ctx.createOscillator(), g = ctx.createGain();
    o.frequency.value = 880; g.gain.value = 0.04;
    o.connect(g); g.connect(ctx.destination);
    o.start(); o.stop(ctx.currentTime + 0.18);
  } catch (e) {}
  if (!_titleFlash) {
    let flip = false;
    _titleFlash = setInterval(() => {
      document.title = flip ? _origTitle
        : '(!) Rohost needs your permission';
      flip = !flip;
    }, 1000);
  }
}
function stopTitleFlash() {
  if (_titleFlash) { clearInterval(_titleFlash); _titleFlash = null; }
  document.title = _origTitle;
}
function approvalSummary(a) {
  const p = a.payload || {};
  return p.description || p.url || p.path || p.selector
    || 'Rohost needs your permission for this action.';
}
function renderInlineApprovals(approvals, signins) {
  const seen = new Set();
  for (const a of approvals) {
    seen.add(a.id);
    if (_inlineCards.has(a.id)) continue;
    $('welcome').style.display = 'none';
    const row = document.createElement('div');
    row.className = 'msg-row agent';
    const card = document.createElement('div');
    card.className = 'approval-card';
    card.setAttribute('role', 'alertdialog');
    card.setAttribute('aria-label', 'Permission needed');
    const title = document.createElement('div');
    title.innerHTML = '<b>Rohost needs your permission</b>';
    const desc = document.createElement('div');
    desc.textContent = approvalSummary(a);
    const btns = document.createElement('div');
    btns.className = 'row';
    const yes = document.createElement('button');
    yes.type = 'button'; yes.className = 'btn primary';
    yes.textContent = 'Approve';
    const no = document.createElement('button');
    no.type = 'button'; no.className = 'btn danger';
    no.textContent = 'Deny';
    yes.onclick = () => { yes.disabled = no.disabled = true;
      decideApproval(a.id, true); };
    no.onclick = () => { yes.disabled = no.disabled = true;
      decideApproval(a.id, false); };
    btns.append(yes, no);
    card.append(title, desc, btns);
    row.appendChild(card);
    $('thread').appendChild(row);
    _inlineCards.set(a.id, row);
    scrollChat();
    notifyPermission('Rohost needs your permission', approvalSummary(a));
  }
  for (const [id, row] of [..._inlineCards]) {
    if (!seen.has(id)) { row.remove(); _inlineCards.delete(id); }
  }
  if (!approvals.length && !signins.length) stopTitleFlash();
}
async function decideApproval(id, approve) {
  document.querySelectorAll('[data-approve],[data-deny]')
    .forEach((b) => { b.disabled = true; });
  try {
    const r = await post('/api/approve', {id, approve});
    toast(r.reply || (approve ? 'Approved.' : 'Denied.'));
    if (currentView === 'chat') addMsg('agent', r.reply || (approve ? 'Approved.' : 'Denied.'));
  } catch (e) { toast('Could not record that: ' + e.message); }
  refreshState(true);
}
async function refreshFiles() {
  try {
    const d = await api('/api/files');
    items($('list-library'), d.files, (f) =>
      '<div class="item"><div class="t">' + esc(f.name) + '</div>'
      + '<div class="d">' + esc(f.path) + ' · '
      + esc(f.size > 1048576 ? (f.size / 1048576).toFixed(1) + ' MB'
        : f.size > 1024 ? Math.round(f.size / 1024) + ' KB'
        : f.size + ' bytes') + '</div></div>',
      'No files yet. Use the + button in chat to add one.');
  } catch (e) { /* backend down; version line already says so */ }
}

/* ---------- saved chats ---------- */
function whenText(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (isNaN(d)) return '';
  const today = new Date().toDateString() === d.toDateString();
  return today ? d.toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'})
    : d.toLocaleDateString([], {day: 'numeric', month: 'short'});
}
async function loadChats(restore) {
  let chats = [];
  try { chats = (await api('/api/chats')).chats || []; } catch (e) { return; }
  const list = $('chat-list');
  list.innerHTML = '';
  for (const c of chats) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'chat-item' + (c.id === currentChatId ? ' active' : '');
    b.innerHTML = '<span class="t">' + esc(c.title || 'New chat')
      + '</span><span class="when">' + esc(whenText(c.updated)) + '</span>'
      + '<span class="del" title="Delete chat">×</span>';
    b.onclick = (e) => {
      if (e.target.classList.contains('del')) deleteChat(c.id);
      else openChat(c.id);
    };
    list.appendChild(b);
  }
  if (restore && chats.length && currentChatId === null) {
    openChat(chats[0].id);
  }
}
async function openChat(id) {
  if (sending) { toast('Wait for the current reply before switching chats.'); return; }
  try {
    const chat = (await api('/api/chats/' + id)).chat;
    currentChatId = chat.id;
    currentChatTitle = chat.title || 'Rohost';
    clearThread();
    for (const m of chat.messages || []) {
      addMsg(m.role === 'user' ? 'me' : 'agent', m.text, {instant: true});
    }
    showView('chat');
    loadChats(false);
  } catch (e) { addMsg('agent', 'Could not open that chat: ' + e.message); }
}
async function deleteChat(id) {
  if (!confirm('Delete this chat?')) return;
  try { await api('/api/chats/' + id, {method: 'DELETE'}); } catch (e) {}
  if (id === currentChatId) newChat();
  loadChats(false);
}
function newChat() {
  if (sending) { toast('Wait for the current reply before starting a new chat.'); return; }
  currentChatId = null;
  currentChatTitle = 'Rohost';
  clearThread();
  showView('chat');
  loadChats(false);
  $('q').focus();
}
$('new-chat').onclick = newChat;
function clearThread() {
  document.querySelectorAll('#thread .msg-row').forEach((el) => el.remove());
  $('welcome').style.display = '';
}

/* ---------- messages ---------- */
function scrollChat() {
  const c = $('chat');
  c.scrollTop = c.scrollHeight;
}
async function copyText(text, btn) {
  let ok = false;
  try { await navigator.clipboard.writeText(text); ok = true; }
  catch (e) {
    const ta = document.createElement('textarea');
    ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
    document.body.appendChild(ta); ta.select();
    try { ok = document.execCommand('copy'); } catch (e2) {}
    ta.remove();
  }
  const label = btn.querySelector('span');
  if (label) {
    const old = label.textContent;
    label.textContent = ok ? 'Copied' : 'Copy failed';
    btn.classList.toggle('copied', ok);
    setTimeout(() => { label.textContent = old;
      btn.classList.remove('copied'); }, 1600);
  }
}
function makeCopyBtn(getText) {
  const b = document.createElement('button');
  b.type = 'button'; b.className = 'copy-btn'; b.title = 'Copy message';
  b.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"'
    + ' stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    + '<rect x="9" y="9" width="12" height="12" rx="2"/>'
    + '<path d="M5 15V5a2 2 0 0 1 2-2h10"/></svg><span>Copy</span>';
  b.onclick = () => copyText(getText(), b);
  return b;
}
/* Inline markdown in bubbles: [text](url) and bare URLs become
   clickable links, **bold** and `code` render styled. Built with
   DOM nodes/textContent only — no HTML injection from reply text. */
function appendInline(el, text) {
  const re = /\[([^\]]+)\]\((https?:\/\/[^\s)]+|mailto:[^\s)]+)\)|\*\*([^*]+)\*\*|`([^`\n]+)`|(https?:\/\/[^\s<]+)/g;
  let last = 0;
  let m;
  while ((m = re.exec(text)) !== null) {
    if (m.index > last) {
      el.appendChild(document.createTextNode(text.slice(last, m.index)));
    }
    if (m[1] !== undefined) {           // [text](url)
      const a = document.createElement('a');
      a.className = 'md-link'; a.href = m[2];
      a.target = '_blank'; a.rel = 'noopener noreferrer';
      a.textContent = m[1];
      el.appendChild(a);
    } else if (m[3] !== undefined) {    // **bold**
      const strong = document.createElement('strong');
      strong.textContent = m[3];
      el.appendChild(strong);
    } else if (m[4] !== undefined) {    // `code`
      const code = document.createElement('code');
      code.className = 'inline-code';
      code.textContent = m[4];
      el.appendChild(code);
    } else {                            // bare URL
      let url = m[5];
      const trail = url.match(/[).,;:!?]+$/);
      if (trail) url = url.slice(0, -trail[0].length);
      const a = document.createElement('a');
      a.className = 'md-link'; a.href = url;
      a.target = '_blank'; a.rel = 'noopener noreferrer';
      a.textContent = url;
      el.appendChild(a);
      if (trail) el.appendChild(document.createTextNode(trail[0]));
    }
    last = m.index + m[0].length;
  }
  if (last < text.length) {
    el.appendChild(document.createTextNode(text.slice(last)));
  }
}
/* Render reply text: fenced code blocks get their own Copy code
   button; other text gets inline markdown (links/bold/code). */
function renderRich(el, text) {
  el.textContent = '';
  const parts = String(text).split(/```[^\n`]*\n?/);
  parts.forEach((part, i) => {
    if (i % 2 === 1) {
      const pre = document.createElement('pre');
      const code = part.replace(/\n$/, '');
      pre.textContent = code;
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'code-copy'; b.textContent = 'Copy code';
      b.onclick = () => copyText(code,
        {querySelector: () => b, classList: b.classList});
      pre.appendChild(b);
      el.appendChild(pre);
    } else if (part) {
      const lines = part.split('\n');
      for (let n = 0; n < lines.length; n++) {
        const line = lines[n];
        /* markdown table -> scrolls inside its own wrapper only */
        if (line.includes('|') && n + 1 < lines.length &&
            /^\s*\|?[\s:|-]+\|?\s*$/.test(lines[n + 1]) &&
            lines[n + 1].includes('-')) {
          const cells = (s) => s.trim().replace(/^\||\|$/g, '')
            .split('|').map((c) => c.trim());
          const wrap = document.createElement('div');
          wrap.className = 'table-wrap';
          const table = document.createElement('table');
          const head = document.createElement('tr');
          cells(line).forEach((c) => {
            const th = document.createElement('th');
            appendInline(th, c); head.appendChild(th);
          });
          table.appendChild(head);
          n += 2;
          while (n < lines.length && lines[n].includes('|') &&
                 lines[n].trim()) {
            const tr = document.createElement('tr');
            cells(lines[n]).forEach((c) => {
              const td = document.createElement('td');
              appendInline(td, c); tr.appendChild(td);
            });
            table.appendChild(tr); n++;
          }
          n--;
          wrap.appendChild(table); el.appendChild(wrap);
          continue;
        }
        const h = line.match(/^#{1,6}\s+(.*)/);
        const li = line.match(/^\s*[-*]\s+(.*)/);
        if (h) {
          const elH = document.createElement('h4');
          appendInline(elH, h[1]); el.appendChild(elH);
        } else if (li) {
          const ul = document.createElement('ul');
          const item = document.createElement('li');
          appendInline(item, li[1]); ul.appendChild(item);
          el.appendChild(ul);
        } else if (line.trim()) {
          appendInline(el, line);
          el.appendChild(document.createElement('br'));
        }
      }
    }
  });
}
const OPTIONS_RE = /\[\[options:\s*([^\]]+)\]\]\s*$/;
function splitOptions(text) {
  const m = String(text).match(OPTIONS_RE);
  if (!m) return {text, options: []};
  return {text: text.slice(0, m.index).trimEnd(),
          options: m[1].split('|').map((s) => s.trim()).filter(Boolean)};
}
function appendOptions(col, options) {
  if (!options.length) return;
  const row = document.createElement('div');
  row.className = 'options';
  for (const opt of options) {
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'option-btn'; b.textContent = opt;
    b.onclick = () => {
      row.querySelectorAll('button').forEach((x) => { x.disabled = true; });
      b.classList.add('chosen');
      submitText(opt);
    };
    row.appendChild(b);
  }
  col.appendChild(row);
}
function addMsg(role, text, opts = {}) {
  $('welcome').style.display = 'none';
  const {text: clean, options} = role === 'agent'
    ? splitOptions(text) : {text, options: []};
  const row = document.createElement('div');
  row.className = 'msg-row ' + role;
  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  renderRich(bubble, clean);
  row.appendChild(bubble);
  const actions = document.createElement('div');
  actions.className = 'msg-actions';
  actions.appendChild(makeCopyBtn(() => clean));
  row.appendChild(actions);
  appendOptions(row, options);
  $('thread').appendChild(row);
  scrollChat();
  return {row, bubble};
}

/* activity chips: small live "what Rohost is doing" pills */
const CHIP_RULES = [
  [/browser_open|browser_act|▶[^\n]*browser|tool call[^\n]*browser/i, 'Opening browser'],
  [/waiting for your approval|approval|permission/i, 'Waiting for your approval'],
  [/test|pytest|unittest|smoke/i, 'Running tests'],
  [/▶\s*(view|read|cat|open_file)/i, 'Reading files'],
  [/▶\s*(edit|write|create|apply_patch|str_replace)/i, 'Working on files'],
  [/file|folder|document/i, 'Working on files'],
  [/▶\s*(shell|bash|run|exec)|shell|command|running `/i, 'Running command'],
  [/memory_remember|remember/i, 'Saving to memory'],
  [/memory|recall|goal/i, 'Checking memory'],
  [/schedul|remind/i, 'Scheduling'],
  [/search|research|look(ing)? up/i, 'Researching'],
  [/check|verif|inspect|review/i, 'Checking'],
  [/upload|saving file/i, 'Saving file'],
  [/think|plan:|reason|starting copilot/i, 'Thinking'],
];
/* Chips are human labels only. Internal/raw activity (model.call_start,
   assistant.idle, JSON payloads, "Done (exit 0)", tool result lines)
   stays inside the collapsible thinking area and never becomes a chip. */
const CHIP_HIDE = /^(model\.|assistant\.|session\.|tool\.|result\b|done\b|finished\b|✓|✗|▶?\s*\{|\s{2,})/i;
function chipLabel(activity) {
  const text = String(activity || '').trim();
  if (!text || CHIP_HIDE.test(text)) return null;
  for (const [re, label] of CHIP_RULES) {
    if (re.test(text)) return label;
  }
  return null;  // raw/JSON/unknown activity: thinking area only
}

let sending = false;
async function submitText(text) {
  text = (text || '').trim();
  if (!text) return;
  if (sending) {
    toast('Rohost is still working on the previous message — '
      + 'your text is kept in the box.');
    if (!$('q').value) { $('q').value = text; syncComposer(); }
    return;
  }
  sending = true;
  browserUsedInTask = false;
  showView('chat');
  addMsg('me', text);
  setWorking(true);

  const row = document.createElement('div');
  row.className = 'msg-row agent';
  const chipsRow = document.createElement('div');
  chipsRow.className = 'chips-row';
  const thinking = document.createElement('details');
  thinking.className = 'thinking'; thinking.open = true;
  const started = Date.now();
  thinking.innerHTML = '<summary><span class="spin"></span>'
    + '<span class="tlabel">Thinking… 0s</span></summary>'
    + '<div class="lines"></div>';
  const lines = thinking.querySelector('.lines');
  const tlabel = thinking.querySelector('.tlabel');
  const timer = setInterval(() => {
    tlabel.textContent = 'Thinking… '
      + Math.round((Date.now() - started) / 1000) + 's';
  }, 500);
  const bubble = document.createElement('div');
  bubble.className = 'bubble'; bubble.style.display = 'none';
  row.append(chipsRow, thinking, bubble);
  $('thread').appendChild(row);
  scrollChat();

  const chips = [];
  function addChip(activity) {
    mascotForActivity(activity);
    const label = chipLabel(activity);
    if (!label) return;
    const last = chips[chips.length - 1];
    if (last && last.label === label && !last.done) return;
    if (last && !last.done) finishChip(last);
    const el = document.createElement('span');
    el.className = 'activity-chip';
    el.innerHTML = '<span class="spin"></span>' + esc(label);
    chipsRow.appendChild(el);
    while (chipsRow.children.length > 6) chipsRow.firstChild.remove();
    chips.push({label, el, done: false});
    scrollChat();
  }
  function finishChip(chip) {
    chip.done = true;
    chip.el.classList.add('done');
    chip.el.innerHTML = '<span class="tick">✓</span>' + esc(chip.label);
  }
  addChip('Thinking');

  let reply = '';
  let sawChunk = false;
  let streamOk = true;
  try {
    const ctrl = new AbortController();
    const abortTimer = setTimeout(() => ctrl.abort(), 15 * 60 * 1000);
    let resp;
    try {
      resp = await fetch('/api/ask/stream', {
        method: 'POST', signal: ctrl.signal,
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({text, conversation_id: currentChatId}),
      });
    } finally { /* cleared after stream below via window timer */ }
    window._rohostAbortTimer = abortTimer;
    if (!resp.ok || !resp.body) {
      let detail = 'HTTP ' + resp.status;
      try { detail = (await resp.json()).error || detail; } catch (e) {}
      throw new Error(detail);
    }
    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buf = '';
    for (;;) {
      const {done, value} = await reader.read();
      if (done) break;
      buf += decoder.decode(value, {stream: true});
      let idx;
      while ((idx = buf.indexOf('\n\n')) >= 0) {
        const frame = buf.slice(0, idx); buf = buf.slice(idx + 2);
        const line = frame.split('\n').find((l) => l.startsWith('data:'));
        if (!line) continue;
        let ev;
        try { ev = JSON.parse(line.slice(5)); } catch (e) { continue; }
        if (ev.type === 'start' && ev.conversation_id) {
          currentChatId = ev.conversation_id;
        } else if (ev.type === 'error') {
          streamOk = false;
          reply = ev.text || ev.error || 'Something went wrong.';
          bubble.style.display = '';
          renderRich(bubble, reply);
        } else if (ev.type === 'activity') {
          if (!/^\s*(\{|model\.|assistant\.|session\.)/.test(ev.text || '')) {
            lines.textContent += (ev.text || '') + '\n';
          }
          lines.scrollTop = lines.scrollHeight;
          addChip(ev.text);
        } else if (ev.type === 'chunk') {
          if (!sawChunk) { sawChunk = true; bubble.style.display = ''; }
          reply += ev.text || '';
          renderRich(bubble, splitOptions(reply).text);
          scrollChat();
        } else if (ev.type === 'done') {
          reply = ev.reply ?? reply;
          if (ev.conversation_id) currentChatId = ev.conversation_id;
          if (ev.chat && ev.chat.title) {
            currentChatTitle = ev.chat.title;
            if (currentView === 'chat') $('view-title').textContent = currentChatTitle;
          }
        }
      }
    }
  } catch (e) {
    streamOk = false;
    if (!reply) {
      reply = 'Something went wrong reaching Rohost (' + e.message
        + '). Is the backend running? Start everything with `rohost ui`.';
    }
  }
  clearInterval(timer);
  clearTimeout(window._rohostAbortTimer);
  chips.forEach((c) => { if (!c.done) finishChip(c); });
  const secs = Math.max(1, Math.round((Date.now() - started) / 1000));
  tlabel.textContent = 'Thought for ' + secs + 's';
  thinking.querySelector('.spin')?.remove();
  thinking.open = false;
  if (!lines.textContent.trim()) thinking.remove();
  if (!reply.trim()) reply = 'Rohost returned an empty reply — please try again.';
  const {text: clean, options} = splitOptions(reply);
  bubble.style.display = '';
  renderRich(bubble, clean);
  const actions = document.createElement('div');
  actions.className = 'msg-actions';
  actions.appendChild(makeCopyBtn(() => clean));
  row.appendChild(actions);
  appendOptions(row, options);
  setWorking(false, streamOk);
  closeBrowserAfterTask();
  sending = false;
  scrollChat();
  loadChats(false);
  refreshState();
}

/* composer */
const q = $('q');
function syncComposer() {
  q.style.height = 'auto';
  q.style.height = Math.min(q.scrollHeight, 180) + 'px';
  $('send').style.display = q.value.trim() ? '' : 'none';
  $('mic').style.display = q.value.trim() ? 'none' : '';
}
q.addEventListener('input', syncComposer);
q.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    $('composer').requestSubmit();
  }
});
$('composer').onsubmit = (e) => {
  e.preventDefault();
  const text = q.value;
  if (sending) { toast('Still working — message kept, send again when done.'); return; }
  q.value = ''; syncComposer();
  submitText(text);
};
const SUGGESTIONS = ['What is on my plate today?',
  'Remember that I prefer short status updates',
  'Check my goals and tell me the top 3 actions',
  'Open Bitbucket and check if any PR is waiting on me'];
for (const s of SUGGESTIONS) {
  const b = document.createElement('button');
  b.type = 'button'; b.className = 'chip'; b.textContent = s;
  b.onclick = () => submitText(s);
  $('chips').appendChild(b);
}

/* attach + mic */
$('attach').onclick = () => $('file').click();
$('file').onchange = async () => {
  const f = $('file').files[0];
  if (!f) return;
  setWorking(true);
  setStatus('Saving file');
  try {
    const r = await fetch('/api/upload?name=' + encodeURIComponent(f.name),
      {method: 'POST', body: f});
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const saved = (await r.json()).saved;
    addMsg('agent', 'Saved file ' + f.name + ' to ' + saved
      + '. Ask me anything about it.');
    if (currentChatId) {
      post('/api/chats/' + currentChatId + '/messages',
        {role: 'assistant', text: 'Saved file ' + f.name}).catch(() => {});
    }
    refreshFiles();
  } catch (e) {
    addMsg('agent', 'Upload failed: ' + e.message);
  }
  setWorking(false);
  $('file').value = '';
};
$('mic').onclick = () => {
  const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Rec) {
    addMsg('agent', 'Voice input is not available in this browser.');
    return;
  }
  const rec = new Rec();
  rec.lang = 'en-IN'; rec.interimResults = false;
  rec.onresult = (e) => {
    q.value = e.results[0][0].transcript;
    syncComposer(); q.focus();
  };
  rec.onerror = () => toast('Voice input failed or was denied.');
  try { rec.start(); toast('Listening… speak now.'); }
  catch (e) { toast('Voice input could not start.'); }
};

/* ---------- Copilot link status ---------- */
function paintPill(prefix, s) {
  const dot = $(prefix + '-dot'), text = $(prefix + '-text'),
    link = $(prefix + '-link');
  if (!dot) return;
  if (s.state === 'linked') {
    dot.className = 'dot ok';
    text.textContent = 'Copilot linked'
      + (s.account ? ' · ' + s.account : '');
    link.style.display = 'none';
  } else if (s.state === 'not_linked') {
    dot.className = 'dot warn';
    text.textContent = 'Copilot not linked';
    link.style.display = ''; link.textContent = 'Link';
  } else {
    dot.className = 'dot off';
    text.textContent = 'Copilot not installed';
    link.style.display = ''; link.textContent = 'Install';
  }
  link.onclick = () => showView('settings');
}
async function copilotStatus() {
  try {
    const s = await api('/api/copilot');
    paintPill('copilot-pill', s);
    paintPill('copilot-pill-header', s);
    $('copilot-hint').textContent = s.hint || '';
    $('copilot-account').textContent = s.account
      ? 'Signed in as ' + s.account : '';
    $('link-copilot').disabled = !s.installed;
    $('link-copilot').textContent = s.installed
      ? (s.linked ? 'Re-link Copilot' : 'Link Copilot')
      : 'Install Copilot first: npm install -g @github/copilot';
    return s;
  } catch (e) { return null; }
}
let loginPoll = null;
$('link-copilot').onclick = async () => {
  const out = $('login-out');
  out.style.display = ''; out.textContent = 'Starting Copilot sign-in…';
  try { await post('/api/copilot/login'); }
  catch (e) { out.textContent = 'Could not start: ' + e.message; return; }
  clearInterval(loginPoll);
  loginPoll = setInterval(async () => {
    try {
      const d = await api('/api/copilot/login');
      out.textContent = (d.output || []).join('\n') || 'Waiting…';
      out.scrollTop = out.scrollHeight;
      if (!d.running) {
        clearInterval(loginPoll);
        copilotStatus();
      }
    } catch (e) { clearInterval(loginPoll); }
  }, 1200);
};

/* ---------- settings ---------- */
const PRESETS = [['auto', 'Auto', 'linear-gradient(135deg,#171717 50%,#f7f7f8 50%)'],
  ['neutral-dark', 'Neutral Dark', '#171717'],
  ['midnight', 'Midnight', '#0d1424'],
  ['warm-light', 'Warm Light', '#f6f3ee'],
  ['clean-light', 'Clean Light', '#ffffff']];
function applyPreset(name) {
  document.documentElement.dataset.preset = name;
  try { localStorage.setItem('rohost-preset', name); } catch (e) {}
  document.querySelectorAll('.preset').forEach((el) =>
    el.classList.toggle('active', el.dataset.presetOption === name));
}
for (const [name, label, bg] of PRESETS) {
  const b = document.createElement('button');
  b.type = 'button'; b.className = 'preset'; b.dataset.presetOption = name;
  b.innerHTML = '<span class="swatch" style="background:' + bg
    + '"></span>' + label;
  b.onclick = () => applyPreset(name);
  $('preset-grid').appendChild(b);
}
applyPreset(document.documentElement.dataset.preset || 'neutral-dark');
$('theme').onclick = () => {
  const cur = document.documentElement.dataset.preset;
  applyPreset(cur === 'warm-light' || cur === 'clean-light'
    ? 'neutral-dark' : 'warm-light');
};

async function loadSettings() {
  let s;
  try { s = await api('/api/settings'); } catch (e) {
    toast('Settings could not load — is Rohost running?'); return; }
  if (!s || typeof s !== 'object') return;
  $('home-current').textContent = s.home || '';
  if (s.version) $('about-version').textContent = s.version.stamp;
  const modelSel = $('model-select'), custom = $('model-custom');
  const known = ['auto', 'default', 'claude-haiku-4.5'];
  if (known.includes(s.model)) {
    modelSel.value = s.model; custom.style.display = 'none';
  } else {
    modelSel.value = 'custom'; custom.style.display = '';
    custom.value = s.model || '';
  }
  $('effort-select').value = s.effort || 'low';
  const br = s.browser || {};
  $('browser-status').textContent = br.ready
    ? 'Ready — Playwright + Chromium installed. Rohost can open '
      + 'sites and you will see them live in the Browser panel.'
    : 'Not ready: ' + (br.detail || 'browser check unavailable');
  $('browser-fix').style.display = br.ready ? 'none' : '';
  $('browser-fix').textContent = (br.fix || []).join('\n');
  const vaultInfo = s.vault || {};
  $('signins-note').textContent = vaultInfo.available
    ? 'Passwords live only in ' + (vaultInfo.store || 'your OS keychain')
      + ' — never in Rohost files, chat, or logs. When a site asks '
      + 'Rohost to sign in, you approve it first.'
    : 'No ' + (vaultInfo.store || 'OS keychain') + ' is available, so '
      + 'Rohost will not store passwords. Run pip install -e . and '
      + 'restart to enable saved sign-ins.';
  items($('signins-list'), s.signins, (r) =>
    '<div class="item"><div class="t">' + esc(r.site) + '</div>'
    + '<div class="d">Username: ' + esc(r.username) + '</div>'
    + '<div class="row"><button class="btn danger" data-signin-del="'
    + esc(r.site) + '">Delete saved sign-in</button></div></div>',
    'No saved sign-ins yet. Rohost will offer to save one the first '
    + 'time a site asks it to sign in.');
  document.querySelectorAll('[data-signin-del]').forEach((b) => {
    b.onclick = async () => {
      if (!confirm('Delete this saved sign-in?')) return;
      try { await post('/api/signins/delete',
        {site: b.dataset.signinDel}); } catch (e) { /* reload shows truth */ }
      loadSettings();
    };
  });
  items($('folders-list'), s.approved_folders, (f) =>
    '<div class="item"><div class="t path">' + esc(f) + '</div>'
    + '<div class="row"><button class="btn danger" data-folder-revoke="'
    + esc(f) + '">Revoke</button></div></div>',
    'No approved folders yet. Mention a folder like D:\\test in '
    + 'chat and Rohost will ask before accessing it.');
  document.querySelectorAll('[data-folder-revoke]').forEach((b) => {
    b.onclick = async () => {
      if (!confirm('Revoke access to this folder?')) return;
      try { await post('/api/folders/revoke',
        {path: b.dataset.folderRevoke}); } catch (e) { /* reload */ }
      loadSettings();
    };
  });
  items($('persona-list'), s.persona, (p) =>
    '<div class="skill-row"><b>' + esc(p.file || p.name) + '</b><span>'
    + esc(p.description || '') + ' <span class="path">' + esc(p.path || '')
    + '</span></span></div>', 'Persona files appear after first run.');
  items($('skills-list'), s.skills, (k) =>
    '<div class="skill-row"><b>' + esc(k.name) + '</b><span>'
    + esc(k.description || '') + '</span></div>', 'No skills found.');
}
$('model-select').onchange = () => {
  $('model-custom').style.display =
    $('model-select').value === 'custom' ? '' : 'none';
};
$('save-speed').onclick = async () => {
  const model = $('model-select').value === 'custom'
    ? $('model-custom').value.trim() : $('model-select').value;
  if (!model) { $('speed-note').textContent = 'Enter a model name first.'; return; }
  $('save-speed').disabled = true;
  try {
    const r = await post('/api/settings/model',
      {model, effort: $('effort-select').value});
    $('speed-note').textContent = r.error || 'Saved.';
  } catch (e) { $('speed-note').textContent = e.message; }
  $('save-speed').disabled = false;
};
$('save-home').onclick = async () => {
  if (!$('home-input').value.trim()) {
    $('home-note').textContent = 'Enter a folder path first.'; return; }
  $('save-home').disabled = true;
  try {
    const r = await post('/api/settings/home',
      {path: $('home-input').value.trim()});
    $('home-note').textContent = r.error || r.note || 'Saved.';
    if (!r.error) $('home-current').textContent = r.home;
  } catch (e) { $('home-note').textContent = e.message; }
  $('save-home').disabled = false;
};

/* ---------- live browser panel ----------
   Screenshot/state refresh every 1s while the browser is active
   (backend captures a fresh frame each second), slower when idle.
   Auto-opens when browsing starts; when the task is done the
   browser tab is closed and the panel collapses. */
let browserOpen = false;
let browserClosedFor = null;
let lastBrowserActionCount = 0;
let browserWasActive = false;
let browserTakeover = false;
let browserPollTimer = null;
function scheduleBrowserPoll(active) {
  clearTimeout(browserPollTimer);
  browserPollTimer = setTimeout(refreshBrowser, active ? 1000 : 2500);
}
async function closeBrowserAfterTask() {
  if (!browserUsedInTask && !browserWasActive) return;
  browserUsedInTask = false;
  if (browserTakeover) return;  // user is driving; never yank it away
  /* brief pause so the final page is visible, then tab closes */
  setTimeout(async () => {
    if (browserTakeover || workingCount > 0) return;
    try { await post('/api/browser/close', {}); } catch (e) { /* panel syncs below */ }
    setBrowserPanel(false);
    refreshBrowser();
  }, 800);
}
function setBrowserPanel(open) {
  browserOpen = open;
  $('browser-panel').classList.toggle('open', open);
  $('browser-toggle').setAttribute('aria-expanded', String(open));
  if (open) refreshBrowser();
}
$('browser-toggle').onclick = () => {
  browserClosedFor = browserOpen ? lastBrowserActionCount : null;
  if (!browserOpen) browserClosedFor = null;
  setBrowserPanel(!browserOpen);
};
$('browser-close').onclick = () => {
  browserClosedFor = lastBrowserActionCount;
  setBrowserPanel(false);
};
async function refreshBrowser() {
  let s;
  try { s = await api('/api/browser/state'); }
  catch (e) { scheduleBrowserPoll(false); return; }
  if (!s || typeof s !== 'object') { scheduleBrowserPoll(false); return; }
  const actions = s.actions || [];
  browserTakeover = !!s.takeover;
  const live = !!(s.active || s.takeover);
  $('browser-dot').className = 'dot ' + (s.active ? 'ok' : 'off');
  $('bp-dot').className = 'dot ' + (s.active ? 'ok' : 'off');
  $('bp-title').textContent = s.title || 'No page open yet';
  $('bp-url').textContent = s.url
    || "Rohost's browser will appear here when it acts on the web.";
  $('bp-takeover').textContent = s.takeover ? 'Hand back to Rohost'
    : 'Take over';
  $('bp-takeover').disabled = s.installed === false;
  $('bp-note').textContent = s.error || s.install_hint || (s.takeover
    ? 'You have control — Rohost is paused.' : '');
  if (s.screenshot_error) {
    $('bp-placeholder').textContent =
      'Screenshot failed: ' + s.screenshot_error;
  }
  items($('bp-log'), [...actions].reverse(), (a) =>
    '<div class="item"><span class="when">' + esc(a.time || a.at || '')
    + '</span> ' + esc(a.action || a.text || '')
    + (a.detail ? ' — ' + esc(a.detail) : '') + '</div>',
    'No browser actions yet.');
  // auto-open when Rohost starts browsing (unless user just closed it)
  if (live && !browserWasActive && !browserOpen
      && browserClosedFor === null) {
    setBrowserPanel(true);
  }
  if (actions.length > lastBrowserActionCount) {
    if (live && !browserOpen && browserClosedFor === null) {
      setBrowserPanel(true);
    }
    lastBrowserActionCount = actions.length;
  }
  if (!live && browserClosedFor !== null
      && actions.length === lastBrowserActionCount) {
    browserClosedFor = null;  // browsing stopped; next run may auto-open
  }
  // task done / browser closed: panel collapses on its own
  if (!live && browserWasActive && browserOpen) {
    setBrowserPanel(false);
    const img = $('bp-img');
    img.style.display = 'none'; img.removeAttribute('src');
    $('bp-placeholder').style.display = '';
    window._bpMtime = null;
  }
  browserWasActive = live;
  if (browserOpen && live) {
    /* live frame every poll (1s): preload, then swap, no flicker */
    const frame = new Image();
    frame.onload = () => {
      const img = $('bp-img');
      img.src = frame.src; img.style.display = '';
      $('bp-placeholder').style.display = 'none';
    };
    frame.onerror = () => { /* keep last good frame */ };
    frame.src = '/api/browser/screenshot?t=' + Date.now();
  }
  scheduleBrowserPoll(live);
}
$('bp-takeover').onclick = async () => {
  const taking = $('bp-takeover').textContent === 'Take over';
  try {
    await post('/api/browser/takeover', {on: taking});
  } catch (e) { $('bp-note').textContent = e.message; }
  refreshBrowser();
};

/* ---------- init ---------- */
showView('chat');
loadVersion();
copilotStatus();
refreshState();
refreshFiles();
refreshBrowser();
loadChats(true);
syncComposer();
q.focus();
setInterval(refreshState, 4000);
/* browser poll self-schedules: 1s while active, 2.5s idle */
setInterval(copilotStatus, 15000);
setInterval(() => loadChats(false), 20000);
