"""Rohost local web UI — chat interface served from your own machine.

`rohost ui` starts http://127.0.0.1:8765 — localhost only by default, so
nothing is exposed to the network. Chat in the middle, memory/goals/
schedules in the sidebar, approvals stay explicit. Stdlib only.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import copilot
from .local_brain import brain, run_local
from .store import Store

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Rohost — your personal agent</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<script>try{const t=localStorage.getItem('rohost-theme');
if(t)document.documentElement.dataset.theme=t}catch(e){}</script>
<style>
:root{
  --bg:#f7f4ef;--surface:#fffdf9;--surface2:#f0ebe2;--border:#e6ded0;
  --text:#292524;--muted:#78716c;--accent:#c2410c;--accent2:#b45309;
  --accent-soft:#fdf0e6;--me:#c2410c;--me-text:#fff;--agent:#fffdf9;
  --ok:#16a34a;--danger:#dc2626;--shadow:0 8px 30px rgba(16,24,40,.08);
  --radius:18px;
}
@media(prefers-color-scheme:dark){:root:not([data-theme=light]){
  --bg:#1c1917;--surface:#242019;--surface2:#2e2921;--border:#3a342a;
  --text:#f5f0e8;--muted:#a8a29e;--accent:#fb923c;--accent2:#fbbf24;
  --accent-soft:#3a2a1c;--me:#c2410c;--agent:#29241d;
  --shadow:0 8px 30px rgba(0,0,0,.45);
}}
:root[data-theme=dark]{
  --bg:#1c1917;--surface:#242019;--surface2:#2e2921;--border:#3a342a;
  --text:#f5f0e8;--muted:#a8a29e;--accent:#fb923c;--accent2:#fbbf24;
  --accent-soft:#3a2a1c;--me:#c2410c;--agent:#29241d;
  --shadow:0 8px 30px rgba(0,0,0,.45);
}
*{box-sizing:border-box}
html,body{height:100%}
body{margin:0;display:flex;background:var(--bg);color:var(--text);
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Roboto,
  "Helvetica Neue",Arial,sans-serif;font-size:15px;line-height:1.55;
  -webkit-font-smoothing:antialiased}
button{font:inherit;cursor:pointer}
::-webkit-scrollbar{width:8px;height:8px}
::-webkit-scrollbar-thumb{background:var(--border);border-radius:8px}

/* ---------- sidebar ---------- */
aside{width:264px;flex:0 0 264px;display:flex;flex-direction:column;
  background:var(--surface);border-right:1px solid var(--border);
  padding:20px 14px;gap:4px}
.brand{display:flex;align-items:center;gap:12px;padding:2px 8px 18px}
.avatar{width:42px;height:42px;border-radius:13px;flex:0 0 42px;
  display:grid;place-items:center;color:#fff;font-weight:700;font-size:20px;
  background:linear-gradient(135deg,var(--accent),var(--accent2));
  box-shadow:var(--shadow)}
.brand h1{font-size:18px;margin:0;letter-spacing:-.02em}
.brand .sub{font-size:12px;color:var(--muted)}
nav{display:flex;flex-direction:column;gap:2px}
nav button{display:flex;align-items:center;gap:11px;width:100%;
  padding:10px 12px;border:0;border-radius:12px;background:transparent;
  color:var(--muted);font-weight:500;text-align:left;transition:.15s}
nav button svg{width:19px;height:19px;flex:0 0 19px}
nav button:hover{background:var(--surface2);color:var(--text)}
nav button.active{background:var(--accent-soft);color:var(--accent)}
.badge{margin-left:auto;min-width:21px;height:21px;padding:0 6px;
  border-radius:999px;background:var(--accent);color:#fff;font-size:12px;
  font-weight:600;display:none;place-items:center}
.badge.show{display:grid}
.badge.alert{background:var(--danger)}
.side-foot{margin-top:auto;padding:12px;border-radius:14px;
  background:var(--surface2);font-size:12.5px;color:var(--muted)}
.side-foot b{color:var(--text);display:block;font-size:13px;margin-bottom:2px}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;
  background:var(--ok);margin-right:6px;vertical-align:1px}

.new-chat{width:100%;padding:11px;border:0;border-radius:13px;
  background:var(--accent);color:#fff;font-weight:600;margin-bottom:14px}
.new-chat:hover{filter:brightness(1.1)}
.side-label{font-size:11px;font-weight:700;letter-spacing:.09em;
  text-transform:uppercase;color:var(--muted);padding:10px 12px 6px}
.chat-list{display:flex;flex-direction:column;gap:2px;margin-bottom:6px}
.chat-item{border:0;background:transparent;color:var(--muted);text-align:left;
  padding:9px 12px;border-radius:11px;font-size:14px;white-space:nowrap;
  overflow:hidden;text-overflow:ellipsis}
.chat-item:hover{background:var(--surface2);color:var(--text)}
.chat-item.active{background:var(--surface2);color:var(--text);font-weight:550}
.icon-btn.listening{color:var(--danger);background:var(--accent-soft)}
/* ---------- main ---------- */
main{flex:1;display:flex;flex-direction:column;min-width:0}
header{display:flex;align-items:center;gap:12px;padding:16px 28px;
  border-bottom:1px solid var(--border);background:var(--surface)}
header h2{font-size:16px;margin:0;letter-spacing:-.01em}
header .status{font-size:13px;color:var(--muted)}
.view{flex:1;display:none;flex-direction:column;min-height:0}
.view.active{display:flex}

/* ---------- chat ---------- */
#chat{flex:1;overflow-y:auto;padding:28px 20px 12px}
.thread{max-width:780px;margin:0 auto;display:flex;flex-direction:column;gap:6px}
.row{display:flex;gap:10px;align-items:flex-end;margin:4px 0}
.row.me{flex-direction:row-reverse}
.mini{width:30px;height:30px;border-radius:10px;flex:0 0 30px;display:grid;
  place-items:center;color:#fff;font-weight:700;font-size:14px;
  background:linear-gradient(135deg,var(--accent),var(--accent2))}
.row.me .mini{background:var(--surface2);color:var(--muted)}
.msg{max-width:78%;padding:12px 16px;border-radius:20px;white-space:pre-wrap;
  word-break:break-word;box-shadow:var(--shadow)}
.row.agent .msg{background:var(--agent);border:1px solid var(--border);
  border-bottom-left-radius:6px}
.row.me .msg{background:var(--me);color:var(--me-text);
  border-bottom-right-radius:6px}
.welcome{text-align:center;padding:36px 10px 18px}
.welcome .avatar{width:64px;height:64px;border-radius:20px;font-size:30px;
  margin:0 auto 16px}
.welcome h3{font-size:26px;margin:0 0 6px;letter-spacing:-.03em}
.welcome p{color:var(--muted);margin:0 auto;max-width:460px}
.chips{display:flex;flex-wrap:wrap;gap:8px;justify-content:center;
  padding:16px 0 6px}
.chip{border:1px solid var(--border);background:var(--surface);
  color:var(--text);padding:9px 15px;border-radius:999px;font-size:13.5px;
  transition:.15s}
.chip:hover{border-color:var(--accent);color:var(--accent);
  background:var(--accent-soft)}
.typing{display:inline-flex;gap:5px;padding:6px 2px}
.typing i{width:8px;height:8px;border-radius:50%;background:var(--muted);
  animation:blink 1.2s infinite}
.typing i:nth-child(2){animation-delay:.2s}
.typing i:nth-child(3){animation-delay:.4s}
@keyframes blink{0%,80%,100%{opacity:.25;transform:translateY(0)}
  40%{opacity:1;transform:translateY(-3px)}}

/* approval cards */
.approval{max-width:78%;margin:6px 0 6px 40px;padding:16px 18px;
  border-radius:var(--radius);background:var(--surface);
  border:1px solid var(--accent);box-shadow:var(--shadow)}
.approval h4{margin:0 0 4px;font-size:14px}
.approval h4 span{color:var(--accent)}
.approval pre{margin:8px 0;padding:10px 12px;border-radius:10px;
  background:var(--surface2);font-size:12.5px;white-space:pre-wrap;
  word-break:break-word;max-height:160px;overflow:auto}
.approval .actions{display:flex;gap:8px;margin-top:10px}
.btn{border:0;border-radius:11px;padding:9px 18px;font-weight:600;
  font-size:14px;transition:.15s}
.btn.approve{background:var(--accent);color:#fff}
.btn.approve:hover{filter:brightness(1.12)}
.btn.deny{background:var(--surface2);color:var(--danger)}
.btn:disabled{opacity:.5;cursor:default}

/* composer */
.composer-wrap{padding:10px 20px 20px}
.composer{max-width:780px;margin:0 auto;display:flex;align-items:flex-end;
  gap:6px;background:var(--surface);border:1px solid var(--border);
  border-radius:26px;padding:7px 7px 7px 8px;box-shadow:var(--shadow)}
.composer:focus-within{border-color:var(--accent)}
.composer textarea{flex:1;border:0;outline:0;resize:none;background:transparent;
  color:var(--text);font:inherit;padding:9px 6px;max-height:150px}
.icon-btn{width:40px;height:40px;flex:0 0 40px;border:0;border-radius:50%;
  display:grid;place-items:center;background:transparent;color:var(--muted);
  transition:.15s}
.icon-btn:hover{background:var(--surface2);color:var(--text)}
.icon-btn svg{width:20px;height:20px}
.send{background:var(--accent);color:#fff}
.send:hover{background:var(--accent);filter:brightness(1.15);color:#fff}
.send:disabled{opacity:.45;cursor:default;filter:none}
.hint{max-width:780px;margin:9px auto 0;text-align:center;font-size:12px;
  color:var(--muted)}

/* ---------- panels ---------- */
.panel{flex:1;overflow-y:auto;padding:26px 28px}
.panel-inner{max-width:780px;margin:0 auto}
.panel h3{font-size:22px;margin:0 0 4px;letter-spacing:-.02em}
.panel .lede{color:var(--muted);margin:0 0 20px;font-size:14px}
.card{background:var(--surface);border:1px solid var(--border);
  border-radius:var(--radius);padding:16px 18px;margin-bottom:12px;
  box-shadow:var(--shadow)}
.card .t{font-weight:600}
.card .d{color:var(--muted);font-size:13.5px;margin-top:2px;
  white-space:pre-wrap;word-break:break-word}
.card .meta{color:var(--muted);font-size:12.5px;margin-top:8px}
.pill{display:inline-block;padding:2px 10px;border-radius:999px;font-size:12px;
  font-weight:600;background:var(--accent-soft);color:var(--accent)}
.empty{text-align:center;color:var(--muted);padding:48px 20px;
  border:1.5px dashed var(--border);border-radius:var(--radius);
  background:var(--surface)}
.field{display:flex;gap:8px;margin-top:14px;flex-wrap:wrap}
.field input{flex:1;min-width:220px;padding:10px 14px;border-radius:11px;
  border:1px solid var(--border);background:var(--bg);color:var(--text);
  font:inherit;font-size:14px;outline:0}
.field input:focus{border-color:var(--accent)}
.path{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  font-size:13px;background:var(--surface2);padding:10px 12px;
  border-radius:10px;word-break:break-all;margin-top:10px}

@media(max-width:760px){
  aside{width:68px;flex-basis:68px;padding:16px 10px}
  .brand .txt,nav button .lbl,.side-foot,.side-label,.chat-list,.new-chat{display:none}
  nav button{justify-content:center;padding:11px 0}
  .badge{position:absolute;margin:0;transform:translate(14px,-12px)}
  nav button{position:relative}
  header{padding:14px 18px}.msg{max-width:88%}
  .approval{max-width:92%}
}
</style></head><body>

<aside>
  <div class="brand"><div class="avatar">R</div>
    <div class="txt"><h1>Rohost</h1><div class="sub">Personal agent</div></div>
  </div>
  <button class="new-chat" id="new-chat">+ New chat</button>
  <div class="side-label">Chats</div>
  <div class="chat-list" id="chat-list">
    <button class="chat-item active" type="button">Current conversation</button>
  </div>
  <div class="side-label">Workspace</div>
  <nav id="nav">
    <button data-view="chat" class="active"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg><span class="lbl">Chat</span></button>
    <button data-view="goals"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/></svg><span class="lbl">Goals</span><span class="badge" id="b-goals"></span></button>
    <button data-view="schedules"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/></svg><span class="lbl">Schedules</span><span class="badge" id="b-schedules"></span></button>
    <button data-view="approvals"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/></svg><span class="lbl">Approvals</span><span class="badge alert" id="b-approvals"></span></button>
    <button data-view="library"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg><span class="lbl">Library / Files</span><span class="badge" id="b-library"></span></button>
    <button data-view="memory"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14a9 3 0 0 0 18 0V5"/><path d="M3 12a9 3 0 0 0 18 0"/></svg><span class="lbl">Memory</span><span class="badge" id="b-memory"></span></button>
    <button data-view="notifications"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/></svg><span class="lbl">Notifications</span><span class="badge" id="b-notifications"></span></button>
    <button data-view="settings"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg><span class="lbl">Settings</span></button>
  </nav>
  <div class="side-foot"><b><span class="dot"></span>Runs on this machine</b>
    Brain: Muse. Memory, files and schedules stay local.</div>
</aside>

<main>
  <header><h2 id="view-title">Chat</h2>
    <span class="status"><span class="dot"></span>Local · Copilot brain</span>
    <button class="icon-btn" id="theme" style="margin-left:auto"
      title="Toggle light / dark theme" aria-label="Toggle theme">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg></button>
  </header>

  <section class="view active" id="view-chat">
    <div id="chat"><div class="thread" id="thread">
      <div class="welcome" id="welcome">
        <div class="avatar">R</div>
        <h3>Hi, I'm Rohost</h3>
        <p>Your personal agent, running on this machine. Give me a task,
           ask a question, or pick a starting point below.</p>
        <div class="chips" id="chips"></div>
      </div>
    </div></div>
    <div class="composer-wrap">
      <form class="composer" id="composer">
        <button type="button" class="icon-btn" id="attach" title="Attach a file"
          aria-label="Attach a file"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48"/></svg></button>
        <input type="file" id="file" hidden>
        <textarea id="q" rows="1" placeholder="Ask Rohost to do something…"
          autocomplete="off" aria-label="Message Rohost"></textarea>
        <button type="button" class="icon-btn" id="mic" title="Voice input"
          aria-label="Voice input"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" x2="12" y1="19" y2="22"/></svg></button>
        <button class="icon-btn send" id="send" title="Send" aria-label="Send">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/></svg></button>
      </form>
      <div class="hint">Enter to send · Shift+Enter for a new line ·
        Rohost asks before anything consequential</div>
    </div>
  </section>

  <section class="view" id="view-goals"><div class="panel"><div class="panel-inner">
    <h3>Goals</h3><p class="lede">What Rohost is working towards for you.</p>
    <div id="list-goals"></div></div></div></section>
  <section class="view" id="view-schedules"><div class="panel"><div class="panel-inner">
    <h3>Schedules</h3><p class="lede">Background work that runs on its own and reports back.</p>
    <div id="list-schedules"></div></div></div></section>
  <section class="view" id="view-approvals"><div class="panel"><div class="panel-inner">
    <h3>Approvals</h3><p class="lede">Nothing consequential happens without your say-so.</p>
    <div id="list-approvals"></div></div></div></section>
  <section class="view" id="view-library"><div class="panel"><div class="panel-inner">
    <h3>Library / Files</h3><p class="lede">Files you have shared with Rohost, kept on this machine.</p>
    <div id="list-library"></div></div></div></section>
  <section class="view" id="view-memory"><div class="panel"><div class="panel-inner">
    <h3>Memory</h3><p class="lede">What Rohost remembers — stored only on this machine.</p>
    <div id="list-memory"></div></div></div></section>
  <section class="view" id="view-notifications"><div class="panel"><div class="panel-inner">
    <h3>Notifications</h3><p class="lede">Updates from background work and check-ins.</p>
    <div id="list-notifications"></div></div></div></section>
  <section class="view" id="view-settings"><div class="panel"><div class="panel-inner">
    <h3>Settings</h3><p class="lede">Connect Rohost's brain — Muse — once, on this machine.</p>
    <div class="card"><div class="t">Muse</div>
      <div class="d" id="copilot-status">Checking…</div>
      <div id="copilot-install" style="display:none">
        <p class="d">Install the Copilot CLI first, then come back here:</p>
        <pre style="background:var(--surface2);padding:10px 12px;border-radius:10px">npm install -g @github/copilot</pre></div>
      <div class="actions" style="display:flex;gap:8px;margin-top:14px">
        <button class="btn approve" id="copilot-link">Link Muse</button>
        <button class="btn deny" id="copilot-refresh" style="color:var(--text)">Refresh status</button></div>
      <pre id="copilot-output" style="display:none;background:var(--surface2);padding:12px;border-radius:10px;white-space:pre-wrap;word-break:break-word;margin-top:14px;font-size:13px"></pre>
      <p class="meta">Linking opens GitHub's device sign-in. Rohost never sees your password — you approve on GitHub, and the sign-in stays on this machine.</p>
    </div>
    <div class="card"><div class="t">Working folder</div>
      <div class="d">Where Rohost keeps its memory, files, goals and
        workspace on this machine. Change it to any folder or drive you like —
        for example a synced or larger drive.</div>
      <div class="path" id="home-current">Loading…</div>
      <div class="field">
        <input id="home-path" type="text" autocomplete="off" spellcheck="false"
          placeholder="New working folder, e.g. D:/rohost-data"
          aria-label="Working folder path">
        <button class="btn approve" id="home-save">Save</button></div>
      <p class="meta" id="home-note">Saving creates the folder if needed.
        Restart the app afterwards to fully switch; existing data is not
        moved automatically.</p>
    </div></div></div></section>
</main>

<script>
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>(
  {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const thread=$('thread'),chat=$('chat'),q=$('q');
const shownApprovals=new Set();
let started=false;

const SUGGESTIONS=[
  'What are my active goals?',
  'Summarise what you remember about me',
  'Plan my day around my goals',
  'Check in on my scheduled work',
  'Remember that I prefer short status updates'];
$('chips').innerHTML=SUGGESTIONS.map(s=>
  '<button class="chip" type="button">'+esc(s)+'</button>').join('');
document.querySelectorAll('.chip').forEach(c=>
  c.onclick=()=>{q.value=c.textContent;submit()});

/* navigation */
const TITLES={chat:'Chat',goals:'Goals',schedules:'Schedules',
  approvals:'Approvals',memory:'Memory',notifications:'Notifications',library:'Library / Files',settings:'Settings'};
document.querySelectorAll('#nav button').forEach(b=>b.onclick=()=>{
  document.querySelectorAll('#nav button').forEach(x=>
    x.classList.toggle('active',x===b));
  document.querySelectorAll('.view').forEach(v=>
    v.classList.toggle('active',v.id==='view-'+b.dataset.view));
  $('view-title').textContent=TITLES[b.dataset.view];
  refresh();
});

/* chat */
function scroll(){chat.scrollTop=chat.scrollHeight}
function addMsg(text,who){
  if(!started){started=true;$('welcome')?.remove()}
  const row=document.createElement('div');row.className='row '+who;
  row.innerHTML='<div class="mini">'+(who==='me'?'You':'R')+'</div>'+
    '<div class="msg"></div>';
  if(who==='me')row.querySelector('.mini').textContent='›';
  row.querySelector('.msg').textContent=text;
  thread.appendChild(row);scroll();return row.querySelector('.msg');
}
function addTyping(){
  const m=addMsg('','agent');
  m.innerHTML='<span class="typing"><i></i><i></i><i></i></span>';
  scroll();return m;
}
async function submit(){
  const text=q.value.trim();if(!text)return;
  q.value='';q.style.height='auto';$('send').disabled=true;
  addMsg(text,'me');const wait=addTyping();
  try{
    const r=await(await fetch('/api/ask',{method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({text})})).json();
    wait.textContent=r.reply||'(no reply)';
  }catch(e){wait.textContent='Something went wrong reaching Rohost: '+e}
  $('send').disabled=false;q.focus();scroll();refresh();
}
$('composer').onsubmit=e=>{e.preventDefault();submit()};
q.addEventListener('keydown',e=>{
  if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();submit()}});
q.addEventListener('input',()=>{q.style.height='auto';
  q.style.height=Math.min(q.scrollHeight,150)+'px'});

/* attach */
$('attach').onclick=()=>$('file').click();
$('file').onchange=async e=>{
  const f=e.target.files[0];if(!f)return;
  addMsg('Attaching '+f.name+'…','me');const wait=addTyping();
  try{
    await fetch('/api/upload?name='+encodeURIComponent(f.name),
      {method:'POST',body:f});
    wait.textContent='Saved "'+f.name+'" to your local workspace. '+
      'Ask me anything about it.';
  }catch(err){wait.textContent='Upload failed: '+err}
  e.target.value='';scroll();
};

/* approvals */
function approvalCard(a,inline){
  const d=document.createElement('div');
  d.className=inline?'approval':'card';
  d.innerHTML='<h4>Permission needed — <span>'+esc(a.action)+'</span></h4>'+
    '<pre>'+esc(JSON.stringify(a.payload,null,2))+'</pre>'+
    '<div class="actions"><button class="btn approve">Approve</button>'+
    '<button class="btn deny">Deny</button></div>';
  const [ok,no]=d.querySelectorAll('button');
  ok.onclick=()=>decide(a.id,true,d);
  no.onclick=()=>decide(a.id,false,d);
  return d;
}
async function decide(id,approve,card){
  card.querySelectorAll('button').forEach(b=>b.disabled=true);
  try{
    const r=await(await fetch('/api/approve',{method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({id,approve})})).json();
    card.remove();shownApprovals.delete(id);
    addMsg((approve?'Approved. ':'Denied. ')+(r.reply||''),'agent');
  }catch(e){addMsg('Could not record that decision: '+e,'agent')}
  refresh();
}

/* panels + badges */
function cards(id,rows,render,empty){
  $(id).innerHTML=rows.length?'':'<div class="empty">'+esc(empty)+'</div>';
  rows.forEach(r=>$(id).appendChild(render(r)));
}
function card(t,d,meta){
  const c=document.createElement('div');c.className='card';
  c.innerHTML='<div class="t">'+esc(t)+'</div>'+
    (d?'<div class="d">'+esc(d)+'</div>':'')+
    (meta?'<div class="meta">'+meta+'</div>':'');
  return c;
}
function badge(id,n){const b=$(id);b.textContent=n;
  b.classList.toggle('show',n>0)}
async function refresh(){
  let s;try{s=await(await fetch('/api/state')).json()}catch(e){return}
  badge('b-goals',s.goals.length);badge('b-schedules',s.schedules.length);
  badge('b-approvals',s.approvals.length);
  badge('b-memory',s.memories.length);
  badge('b-notifications',s.notifications.length);
  cards('list-goals',s.goals,g=>card(g.title,g.detail,
    '<span class="pill">'+esc(g.status||'active')+'</span>'),
    'No goals yet. Tell Rohost what you are working towards.');
  cards('list-schedules',s.schedules,j=>card(j.name,j.prompt,
    '<span class="pill">'+esc(j.schedule)+'</span>'+
    (j.next_run?' · next run '+esc(String(j.next_run).replace('T',' ')) :'')),
    'Nothing scheduled yet. Ask Rohost to check something daily.');
  cards('list-memory',s.memories,m=>card(m.text,'',
    esc(m.created||'')+(m.tags?' · '+esc(m.tags):'')),
    'Nothing remembered yet.');
  cards('list-notifications',s.notifications,n=>card(n.title,n.body,
    esc(n.created||'')),
    'No notifications yet. Background work will report here.');
  cards('list-approvals',s.approvals,a=>approvalCard(a,false),
    'All clear — nothing is waiting for your permission.');
  /* surface new approvals inline in chat too */
  s.approvals.forEach(a=>{
    if(shownApprovals.has(a.id))return;
    shownApprovals.add(a.id);
    if(!started){started=true;$('welcome')?.remove()}
    thread.appendChild(approvalCard(a,true));scroll();
  });
}
/* theme toggle, persisted */
$('theme').onclick=()=>{
  const cur=document.documentElement.dataset.theme||
    (matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light');
  const next=cur==='dark'?'light':'dark';
  document.documentElement.dataset.theme=next;
  try{localStorage.setItem('rohost-theme',next)}catch(e){}
};
/* new chat: clear thread back to welcome */
$('new-chat').onclick=()=>{
  document.querySelector('[data-view=chat]').click();
  thread.querySelectorAll('.row,.approval').forEach(n=>n.remove());
  if(!$('welcome'))location.reload();
  started=false;q.focus();
};
/* mic: browser speech recognition when available */
$('mic').onclick=()=>{
  const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
  if(!SR){addMsg('Voice input is not available in this browser yet. '+
    'You can type instead.','agent');return}
  const rec=new SR();rec.lang='en-IN';rec.interimResults=false;
  $('mic').classList.add('listening');
  rec.onresult=e=>{q.value=e.results[0][0].transcript;submit()};
  rec.onend=()=>$('mic').classList.remove('listening');
  rec.onerror=()=>$('mic').classList.remove('listening');
  rec.start();
};
/* library files */
async function refreshFiles(){
  try{const f=await(await fetch('/api/files')).json();
    badge('b-library',f.files.length);
    cards('list-library',f.files,x=>card(x.name,x.path,
      x.size!=null?Math.max(1,Math.round(x.size/1024))+' KB':''),
      'No files yet. Use the attach button in chat to add one.');
  }catch(e){}
}
/* settings: link Muse */
let loginTimer=null;
async function copilotStatus(){
  try{const s=await(await fetch('/api/copilot')).json();
    $('copilot-status').innerHTML=s.installed
      ? '<span class="dot"></span>'+esc(s.hint)+' If you have not linked yet, use the button below.'
      : esc(s.hint);
    $('copilot-install').style.display=s.installed?'none':'block';
    $('copilot-link').disabled=!s.installed;
  }catch(e){$('copilot-status').textContent='Could not check Copilot status: '+e}
}
async function pollLogin(){
  try{const s=await(await fetch('/api/copilot/login')).json();
    const out=$('copilot-output');
    out.style.display='block';
    out.textContent=s.output.join('\n')||'Starting sign-in…';
    if(!s.running){clearInterval(loginTimer);loginTimer=null;
      $('copilot-link').disabled=false;copilotStatus();}
  }catch(e){}
}
$('copilot-link').onclick=async()=>{
  $('copilot-link').disabled=true;
  await fetch('/api/copilot/login',{method:'POST'});
  pollLogin();loginTimer=setInterval(pollLogin,1500);
};
$('copilot-refresh').onclick=copilotStatus;
copilotStatus();
/* settings: working folder */
async function loadSettings(){
  try{const s=await(await fetch('/api/settings')).json();
    $('home-current').textContent=s.home;
    $('home-path').value=s.home;
  }catch(e){$('home-current').textContent='Could not load settings: '+e}
}
$('home-save').onclick=async()=>{
  const path=$('home-path').value.trim();
  if(!path){$('home-note').textContent='Enter a folder path first.';return}
  $('home-save').disabled=true;
  try{const r=await(await fetch('/api/settings/home',{method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({path})})).json();
    if(r.error){$('home-note').textContent='Could not save: '+r.error}
    else{$('home-current').textContent=r.home;$('home-path').value=r.home;
      $('home-note').textContent='Saved. '+r.note}
  }catch(e){$('home-note').textContent='Could not save: '+e}
  $('home-save').disabled=false;
};
loadSettings();
refresh();refreshFiles();
setInterval(()=>{refresh();refreshFiles()},15000);q.focus();
</script></body></html>"""


_login = {"running": False, "output": []}


def copilot_status() -> dict:
    installed = shutil.which("copilot") is not None
    return {"installed": installed,
            "hint": "Copilot CLI found on this machine." if installed else
                    "Copilot CLI is not installed yet."}


def start_copilot_login() -> dict:
    if _login["running"]:
        return {"running": True, "output": _login["output"]}
    if not shutil.which("copilot"):
        return {"running": False,
                "output": ["Copilot CLI not installed. Install it first: "
                           "npm install -g @github/copilot"]}
    _login.update(running=True, output=[])

    def run():
        try:
            proc = subprocess.Popen(["copilot", "login"],
                                    stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True)
            for line in proc.stdout:
                _login["output"].append(line.rstrip())
            proc.wait()
            _login["output"].append(
                "Done." if proc.returncode == 0 else
                f"Login exited with code {proc.returncode}.")
        except Exception as e:  # noqa: BLE001
            _login["output"].append(f"Could not start login: {e}")
        finally:
            _login["running"] = False

    threading.Thread(target=run, daemon=True).start()
    return {"running": True, "output": _login["output"]}


def settings_payload() -> dict:
    from .config import get
    from .store import home
    return {"home": str(home()),
            "daily_run_cap": get("daily_run_cap", "50"),
            "quiet_hours": get("quiet_hours", "22-7"),
            "role": get("role", "")}


def set_home(path: str) -> dict:
    from pathlib import Path

    from .config import set_value
    from .layout import init_layout
    raw = (path or "").strip()
    if not raw:
        return {"error": "path is empty"}
    target = Path(raw).expanduser()
    try:
        target.mkdir(parents=True, exist_ok=True)
        init_layout(target)
    except OSError as e:
        return {"error": str(e)}
    set_value("home", str(target))
    return {"home": str(target),
            "note": "Restart the app to fully switch to the new working "
                    "folder. Existing data was not moved."}


def state_payload(store: Store) -> dict:
    return {"goals": store.goal_list(), "schedules": store.schedule_list(),
            "memories": store.recall(limit=20),
            "approvals": store.approval_list(),
            "notifications": store.notification_list(10)}


def ask(store: Store, text: str) -> str:
    memories, goals = store.recall(limit=30), store.goal_list()
    runner = run_local if brain() == "local" else copilot.run
    code, out = runner(text, memories, goals)
    return out


def serve_ui(host: str = "127.0.0.1", port: int = 8765) -> None:
    store = Store()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, body: bytes, ctype: str):
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/api/files":
                from .store import home
                files = []
                for sub in ("workspace/user", "workspace/your_files"):
                    base = home() / sub
                    if base.exists():
                        for f in sorted(base.rglob("*")):
                            if f.is_file():
                                files.append({"name": f.name,
                                              "path": str(f.relative_to(home())),
                                              "size": f.stat().st_size})
                self._send(json.dumps({"files": files[:100]}).encode(),
                           "application/json")
            elif self.path == "/api/copilot":
                self._send(json.dumps(copilot_status()).encode(),
                           "application/json")
            elif self.path == "/api/copilot/login":
                self._send(json.dumps({"running": _login["running"],
                                       "output": _login["output"]}).encode(),
                           "application/json")
            elif self.path == "/api/settings":
                self._send(json.dumps(settings_payload()).encode(),
                           "application/json")
            elif self.path == "/api/state":
                self._send(json.dumps(state_payload(store)).encode(),
                           "application/json")
            else:
                self._send(PAGE.encode(), "text/html; charset=utf-8")

        def do_POST(self):
            if self.path.startswith("/api/upload"):
                data = {}
            else:
                length = int(self.headers.get("Content-Length", 0))
                data = json.loads(self.rfile.read(length) or b"{}")
            if self.path == "/api/settings/home":
                self._send(json.dumps(set_home(data.get("path", ""))).encode(),
                           "application/json")
            elif self.path == "/api/copilot/login":
                self._send(json.dumps(start_copilot_login()).encode(),
                           "application/json")
            elif self.path == "/api/ask":
                reply = ask(store, data.get("text", ""))
                self._send(json.dumps({"reply": reply}).encode(),
                           "application/json")
            elif self.path == "/api/approve":
                decided = store.approval_decide(data["id"], bool(data["approve"]))
                reply = "denied"
                if decided and decided["status"] == "approved":
                    from .browser import browse
                    a = decided["payload"]
                    reply = str(browse(a["url"], action=a.get("action", "click"),
                                       selector=a.get("selector", ""),
                                       value=a.get("value", ""), confirm=True))[:2000]
                self._send(json.dumps({"reply": reply}).encode(),
                           "application/json")
            elif self.path.startswith("/api/upload"):
                from urllib.parse import parse_qs, urlparse
                from .layout import init_layout
                from .store import home
                name = parse_qs(urlparse(self.path).query)["name"][0]
                dest = init_layout(home()) / "workspace" / "user" / name
                dest.write_bytes(self.rfile.read(
                    int(self.headers.get("Content-Length", 0))))
                self._send(json.dumps({"saved": str(dest)}).encode(),
                           "application/json")
            elif self.path == "/api/remember":
                store.remember(data.get("text", ""))
                self._send(b'{"ok":true}', "application/json")
            else:
                self.send_response(404)
                self.end_headers()

    print(f"Rohost UI: http://{host}:{port}  (local only, Ctrl-C to stop)")
    ThreadingHTTPServer((host, port), Handler).serve_forever()
