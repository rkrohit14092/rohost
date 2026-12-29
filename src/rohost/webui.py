"""Rohost local web UI — chat interface served from your own machine.

`rohost ui` starts http://127.0.0.1:8765 — localhost only by default, so
nothing is exposed to the network. Chat in the middle, memory/goals/
schedules in the sidebar, approvals stay explicit. Stdlib only.
"""
from __future__ import annotations

import http.client
import json
import os
import re
import shutil
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import copilot
from .approvals import execute_approved
from .buildinfo import build_info, version_stamp
from .fastpath import quick_reply
from .log import log, snippet
from .local_brain import brain, run_local
from .store import Store

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Rohost — your personal agent</title>
<link rel="icon" type="image/png" href="/favicon.png">
<meta name="viewport" content="width=device-width,initial-scale=1">
<script>try{var p=localStorage.getItem('rohost-preset'),
t=localStorage.getItem('rohost-theme'),
sb=localStorage.getItem('rohost-sidebar');
document.documentElement.dataset.preset=p||'neutral-dark';
if(t)document.documentElement.dataset.theme=t;
if(sb!=='expanded')document.documentElement.dataset.sidebar='collapsed'}catch(e){}</script>
<style>
:root{
  --bg:#141414;--rail:#101010;--surface:#1c1c1c;--surface-solid:#1e1e1e;
  --surface2:#262626;--border:rgba(255,255,255,.08);
  --text:#ececec;--muted:#9b9b9b;--accent:#ececec;--accent2:#c9c9c9;
  --violet:#8a8a8a;--accent-soft:rgba(255,255,255,.08);--on-accent:#141414;
  --me:#3d3a35;--me-text:#f2efe9;--agent:#232323;--ok:#4ade80;--danger:#f87171;
  --shadow:none;--shadow-lg:0 18px 44px -18px rgba(0,0,0,.75);
  --glow:0 0 0 1px rgba(255,255,255,.14);
  --radius:22px;--ease:cubic-bezier(.22,1,.36,1);--col:760px;
}
:root[data-preset=neutral-dark]{--bg:#141414;--rail:#101010;--surface:#1c1c1c;
  --surface-solid:#1e1e1e;--surface2:#262626;--border:rgba(255,255,255,.08);
  --text:#ececec;--muted:#9b9b9b;--accent:#ececec;--accent2:#c9c9c9;
  --violet:#8a8a8a;--accent-soft:rgba(255,255,255,.08);--on-accent:#141414;
  --me:#3d3a35;--me-text:#f2efe9;--agent:#232323}
:root[data-preset=midnight]{--bg:#070b16;--rail:#05080f;--surface:#0d1424;
  --surface-solid:#0e1628;--surface2:#16203a;--border:rgba(148,178,255,.13);
  --text:#eaf0ff;--muted:#93a4c7;--accent:#5b8cff;--accent2:#38bdf8;
  --violet:#818cf8;--accent-soft:rgba(91,140,255,.14);--on-accent:#fff;
  --me:#27406e;--me-text:#eaf0ff;--agent:#111a30}
:root[data-preset=warm-light]{--bg:#f6f3ee;--rail:#efe9df;--surface:#fffdfa;
  --surface-solid:#fffdfa;--surface2:#f0e9dd;--border:rgba(120,100,80,.16);
  --text:#1f1b16;--muted:#7a7268;--accent:#e4571e;--accent2:#f59e0b;
  --violet:#7c5cf0;--accent-soft:rgba(228,87,30,.10);--on-accent:#fff;
  --me:#e8ddcb;--me-text:#2a241a;--agent:#fffdfa}
:root[data-preset=clean-light]{--bg:#f4f6fa;--rail:#e9edf4;--surface:#fff;
  --surface-solid:#fff;--surface2:#eef2f8;--border:rgba(15,23,42,.10);
  --text:#0f172a;--muted:#64748b;--accent:#2563eb;--accent2:#06b6d4;
  --violet:#6366f1;--accent-soft:rgba(37,99,235,.10);--on-accent:#fff;
  --me:#dbe7fb;--me-text:#0f2a5c;--agent:#fff}
@media(prefers-color-scheme:light){:root[data-preset=auto]{
  --bg:#f6f3ee;--rail:#efe9df;--surface:#fffdfa;--surface-solid:#fffdfa;
  --surface2:#f0e9dd;--border:rgba(120,100,80,.16);--text:#1f1b16;
  --muted:#7a7268;--accent:#e4571e;--accent2:#f59e0b;--violet:#7c5cf0;
  --accent-soft:rgba(228,87,30,.10);--on-accent:#fff;--me:#e8ddcb;
  --me-text:#2a241a;--agent:#fffdfa}}
*{box-sizing:border-box}
html,body{height:100%}
body{margin:0;display:flex;background:var(--bg);color:var(--text);
  font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,
  "Helvetica Neue",Arial,sans-serif;font-size:15px;line-height:1.6;
  letter-spacing:-.006em;-webkit-font-smoothing:antialiased;overflow:hidden}
button{font:inherit;cursor:pointer}
::selection{background:var(--accent-soft)}
*{scrollbar-width:thin;scrollbar-color:var(--surface2) transparent}
::-webkit-scrollbar{width:6px;height:6px}
::-webkit-scrollbar-thumb{background:var(--surface2);border-radius:99px}
@keyframes rise{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
@keyframes pop{from{opacity:0;transform:scale(.97)}to{opacity:1;transform:none}}
@keyframes blink{0%,80%,100%{opacity:.3}40%{opacity:1}}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}

/* ---------- sidebar: slim rail, expands to a panel ---------- */
aside{position:relative;z-index:2;width:264px;flex:0 0 264px;display:flex;
  flex-direction:column;padding:20px 14px 16px;gap:2px;background:var(--rail);
  border-right:1px solid var(--border)}
#sidebar{transition:width .3s var(--ease),flex-basis .3s var(--ease),padding .3s var(--ease)}
#sidebar-toggle{display:inline-grid;place-items:center;width:38px;height:38px;
  flex:0 0 38px;border:0;border-radius:50%;background:transparent;color:var(--muted);
  transition:all .2s var(--ease)}
#sidebar-toggle:hover{background:var(--surface2);color:var(--text)}
#sidebar-toggle svg{width:19px;height:19px}
#sidebar-toggle .chev{transition:transform .3s var(--ease);transform-box:fill-box;transform-origin:center}
html[data-sidebar=collapsed] #sidebar-toggle .chev{transform:scaleX(-1)}
html[data-sidebar=collapsed] #sidebar{width:68px;flex-basis:68px;padding:20px 10px 16px}
html[data-sidebar=collapsed] #sidebar .brand{justify-content:center;padding:2px 0 16px}
html[data-sidebar=collapsed] #sidebar .brand .txt,
html[data-sidebar=collapsed] #sidebar .side-label,
html[data-sidebar=collapsed] #sidebar .chat-list,
html[data-sidebar=collapsed] #sidebar .side-foot,
html[data-sidebar=collapsed] #sidebar nav button .lbl,
html[data-sidebar=collapsed] #sidebar .new-chat .lbl,
html[data-sidebar=collapsed] #copilot-pill-text,
html[data-sidebar=collapsed] #copilot-pill-link{display:none}
html[data-sidebar=collapsed] #sidebar nav button{justify-content:center;padding:12px 0;border-radius:50%}
html[data-sidebar=collapsed] #sidebar .badge{position:absolute;margin:0;transform:translate(14px,-12px)}
html[data-sidebar=collapsed] #sidebar .new-chat{padding:11px 0;font-size:18px;border-radius:50%}
html[data-sidebar=collapsed] #copilot-pill{justify-content:center;padding:12px 0}
html[data-sidebar=collapsed] #copilot-pill .dot{margin:0}
.brand{display:flex;align-items:center;gap:12px;padding:2px 8px 18px}
.avatar{width:40px;height:40px;border-radius:50%;flex:0 0 40px;display:grid;
  place-items:center;color:var(--bg);background:var(--text)}
.logo-mark{width:100%;height:100%;display:block}
/* animated mascot logo: mint coder creature (/logo.png) in a circular
   mask; gentle float + slight tilt idle, faster bob + mint glow while
   working, wiggle on hover. Old house SVG kept as assets/logo.svg. */
.mascot{border-radius:50%;object-fit:cover;
  animation:mascot-float 3.6s ease-in-out infinite}
.avatar:hover .mascot,.brand:hover .mascot,#thinking-avatar:hover .mascot{
  animation:mascot-wiggle .7s ease-in-out 2}
body.working .mascot{animation:mascot-working .9s ease-in-out infinite;
  box-shadow:0 0 0 2px rgba(127,231,196,.55),0 0 18px rgba(127,231,196,.55)}
@keyframes mascot-float{0%,100%{transform:translateY(0) rotate(-1.2deg)}
  50%{transform:translateY(-3px) rotate(1.2deg)}}
@keyframes mascot-working{0%,100%{transform:translateY(0) rotate(-2deg)}
  50%{transform:translateY(-4px) rotate(2deg)}}
@keyframes mascot-wiggle{0%,100%{transform:rotate(0)}
  25%{transform:rotate(-6deg) scale(1.05)}
  75%{transform:rotate(6deg) scale(1.05)}}
/* thinking state: round mascot avatar floating top-center.
   Idle 54px; while a command runs it grows to exactly double
   (108px) with a live status pill below it ("Thinking…",
   "Opening page…", "Running tests…"). */
#thinking-avatar{position:fixed;top:14px;left:50%;z-index:55;width:54px;
  height:54px;border-radius:50%;display:grid;place-items:center;
  background:var(--surface2);color:var(--text);border:1px solid var(--border);
  box-shadow:var(--shadow);transform:translateX(-50%);
  transition:width .35s var(--ease),height .35s var(--ease)}
.mascot-status{position:absolute;top:calc(100% + 10px);left:50%;
  transform:translate(-50%,-4px);background:var(--surface2);
  color:var(--text);border:1px solid var(--border);border-radius:99px;
  padding:5px 14px;font-size:13px;font-weight:600;white-space:nowrap;
  box-shadow:var(--shadow);opacity:0;visibility:hidden;transition:.2s;
  pointer-events:none;max-width:92vw;overflow:hidden;text-overflow:ellipsis}
body.working .mascot-status,body.celebrating .mascot-status,
#thinking-avatar.waiting .mascot-status{opacity:1;visibility:visible;
  transform:translate(-50%,0)}
#thinking-avatar .mascot{width:100%;height:100%}
.mascot-layer{position:absolute;inset:0;opacity:0;transition:opacity .35s ease}
.mascot-layer.on{opacity:1}
.mascot-badge{position:absolute;top:-4px;right:-4px;z-index:2;min-width:19px;
  height:19px;padding:0 5px;border-radius:99px;display:grid;place-items:center;
  background:var(--amber,#f5b544);color:#201503;font-size:11.5px;font-weight:800;
  border:2px solid var(--bg);box-sizing:border-box}
.mascot-badge[hidden]{display:none}
#thinking-avatar::before{content:"";position:absolute;inset:-1px;
  border-radius:50%;border:2px solid var(--muted);opacity:0;pointer-events:none}
body.working #thinking-avatar,body.celebrating #thinking-avatar,
#thinking-avatar.waiting{width:108px;height:108px}
body.working #thinking-avatar::before{animation:ring-pulse 1.6s ease-out infinite}
body.working #thinking-avatar:hover::after,
body.celebrating #thinking-avatar:hover::after,
#thinking-avatar.waiting:hover::after{opacity:0;visibility:hidden}
@keyframes ring-pulse{0%{transform:scale(1);opacity:.55}
  100%{transform:scale(1.45);opacity:0}}
#thinking-avatar::after{content:attr(data-tip);position:absolute;
  top:calc(100% + 8px);left:50%;transform:translate(-50%,-3px);
  background:var(--surface2);color:var(--muted);border:1px solid var(--border);
  border-radius:99px;padding:3px 11px;font-size:12px;white-space:nowrap;
  opacity:0;visibility:hidden;transition:.18s;pointer-events:none}
#thinking-avatar:hover::after{opacity:1;visibility:visible;
  transform:translate(-50%,0)}
.brand h1{font-size:17px;margin:0;letter-spacing:-.02em;font-weight:680}
.brand .sub{font-size:12px;color:var(--muted)}
.new-chat{width:100%;padding:11px;border:0;border-radius:999px;color:var(--on-accent);
  font-weight:650;margin-bottom:14px;background:var(--accent);
  transition:filter .2s,transform .2s var(--ease)}
.new-chat:hover{filter:brightness(1.08)}
.new-chat:active{transform:scale(.98)}
.side-label{font-size:10.5px;font-weight:700;letter-spacing:.12em;
  text-transform:uppercase;color:var(--muted);padding:12px 10px 6px;opacity:.8}
.chat-list{display:flex;flex-direction:column;gap:1px;margin-bottom:4px;
  max-height:264px;overflow-y:auto}
.chat-row{display:flex;align-items:center;border-radius:14px;transition:background .18s}
.chat-row:hover,.chat-row.active{background:var(--surface2)}
.chat-item{flex:1;min-width:0;border:0;background:transparent;color:var(--muted);
  text-align:left;padding:8px 4px 8px 11px;border-radius:14px;font-size:14px}
.chat-item .chat-title{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.chat-item .chat-when{display:block;font-size:11.5px;opacity:.75;margin-top:1px}
.chat-row:hover .chat-item{color:var(--text)}
.chat-row.active .chat-item{color:var(--text);font-weight:600}
.chat-del{flex:0 0 auto;border:0;background:transparent;color:var(--muted);
  width:28px;height:28px;margin-right:4px;border-radius:50%;font-size:15px;
  line-height:1;opacity:0;transition:all .18s}
.chat-row:hover .chat-del,.chat-del:focus-visible{opacity:1}
.chat-del:hover{color:var(--danger);background:var(--accent-soft)}
.chat-empty{padding:8px 11px;font-size:13px;color:var(--muted)}
nav{display:flex;flex-direction:column;gap:2px}
nav button{display:flex;align-items:center;gap:12px;width:100%;position:relative;
  padding:10px 11px;border:0;border-radius:14px;background:transparent;
  color:var(--muted);font-weight:540;text-align:left;transition:all .18s}
nav button svg{width:20px;height:20px;flex:0 0 20px}
nav button:hover{background:var(--surface2);color:var(--text)}
nav button.active{background:var(--surface2);color:var(--text);font-weight:640}
.badge{margin-left:auto;min-width:21px;height:21px;padding:0 6px;border-radius:999px;
  background:var(--surface2);color:var(--muted);font-size:11.5px;font-weight:650;
  display:none;place-items:center}
.badge.show{display:grid}
.badge.alert{background:var(--danger);color:#141414}
.side-foot{margin-top:10px;padding:14px;border-radius:18px;background:var(--surface);
  border:1px solid var(--border);font-size:12.5px;color:var(--muted)}
.side-foot b{color:var(--text);display:block;font-size:13px;margin-bottom:3px}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--ok);
  margin-right:7px;vertical-align:1px}
.dot.warn{background:#f59e0b}.dot.off{background:var(--muted)}
.dot.checking{background:var(--muted);animation:blink 1.15s infinite}
.link-pill{display:flex;align-items:center;gap:2px;font-size:13px;font-weight:600;
  color:var(--text);white-space:nowrap}
.link-pill .link-btn{margin-left:8px;border:1px solid var(--border);
  background:var(--surface2);color:var(--text);border-radius:999px;
  padding:3px 12px;font-size:12.5px;font-weight:650;transition:all .18s}
.link-pill .link-btn:hover{border-color:var(--muted)}
#copilot-pill{margin-top:auto;padding:12px 14px;border-radius:18px;
  background:var(--surface);border:1px solid var(--border)}
#copilot-pill .link-btn{margin-left:auto}
#copilot-pill-header{font-size:13px;color:var(--muted);font-weight:550}
.icon-btn.listening{color:var(--danger)!important;background:var(--accent-soft)}

/* ---------- main / minimal header ---------- */
main{position:relative;z-index:1;flex:1;display:flex;flex-direction:column;min-width:0}
header{display:flex;align-items:center;gap:10px;padding:14px 20px}
header h2{font-size:14.5px;margin:0;font-weight:620;padding:8px 16px;
  border-radius:999px;background:var(--surface2)}
header .status{font-size:13px;color:var(--muted)}
.view{flex:1;display:none;flex-direction:column;min-height:0}
.view.active{display:flex;animation:rise .3s var(--ease)}

/* ---------- chat: centered narrow column, soft bubbles ---------- */
#chat{flex:1;overflow-y:auto;padding:28px 24px 12px;scroll-behavior:smooth}
.thread{max-width:var(--col);margin:0 auto;display:flex;flex-direction:column;gap:4px}
.row{display:flex;margin:4px 0;animation:rise .35s var(--ease)}
.row.me{justify-content:flex-end}
.mini{display:none}
.msg{max-width:82%;padding:13px 18px;border-radius:24px;white-space:pre-wrap;
  word-break:break-word;font-size:15px;line-height:1.62}
.row.agent .msg{background:var(--agent)}
.row.me .msg{background:var(--me);color:var(--me-text)}
.welcome{text-align:center;padding:64px 10px 20px;animation:rise .5s var(--ease)}
.welcome .avatar{width:88px;height:88px;font-size:30px;margin:0 auto 18px}
.welcome .logo-mark{width:100%;height:100%}
.welcome h3{font-size:30px;margin:0 0 8px;letter-spacing:-.035em;font-weight:720}
.welcome p{color:var(--muted);margin:0 auto;max-width:460px;font-size:15px}
.chips{display:flex;flex-wrap:wrap;gap:8px;justify-content:center;padding:22px 0 6px}
.chip{border:1px solid var(--border);background:var(--surface);color:var(--muted);
  padding:9px 16px;border-radius:999px;font-size:13.5px;transition:all .2s}
.chip:hover{color:var(--text);background:var(--surface2);transform:translateY(-1px)}
.thinking{margin-bottom:8px;border-radius:16px;background:rgba(127,127,127,.10);
  font-size:12.5px;color:var(--muted);overflow:hidden}
.thinking summary{cursor:pointer;padding:8px 13px;font-weight:620;list-style:none;
  display:flex;align-items:center;gap:8px}
.thinking summary::-webkit-details-marker{display:none}
.thinking summary::before{content:"›";font-size:15px;line-height:1;transition:transform .2s}
.thinking[open] summary::before{transform:rotate(90deg)}
.thinking-lines{padding:2px 13px 10px 30px;display:flex;flex-direction:column;gap:3px;
  max-height:300px;overflow-y:auto;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  font-size:12px;white-space:pre-wrap;word-break:break-word}
.msg-body{white-space:pre-wrap;word-break:break-word}
.msg-col{display:flex;flex-direction:column;max-width:82%;min-width:0}
.msg-col .msg{max-width:100%}
.row.me .msg-col{align-items:flex-end}
.msg-actions{display:flex;gap:2px;margin-top:2px;min-height:26px}
.copy-btn{display:inline-flex;align-items:center;gap:5px;border:0;background:transparent;
  color:var(--muted);font-size:12px;font-weight:560;padding:5px 9px;border-radius:999px;
  opacity:0;transition:opacity .18s,background .18s,color .18s}
.copy-btn svg{width:14px;height:14px;flex:0 0 14px}
.copy-btn:hover{background:var(--surface2);color:var(--text)}
.copy-btn.copied{color:var(--ok);opacity:1}
.row:hover .copy-btn,.row:focus-within .copy-btn{opacity:1}
@media(hover:none){.copy-btn{opacity:.55}}
.code-wrap{position:relative;margin:10px 0}
.code-wrap pre{margin:0;padding-right:52px}
.code-copy{position:absolute;top:7px;right:7px;opacity:.55;background:var(--surface)}
.code-wrap:hover .code-copy,.code-copy:focus-visible{opacity:1}
.typing{display:inline-flex;gap:5px;padding:6px 2px;align-items:center}
.typing i{width:7px;height:7px;border-radius:50%;background:var(--muted);
  animation:blink 1.15s infinite}
.typing i:nth-child(2){animation-delay:.18s}.typing i:nth-child(3){animation-delay:.36s}
.approval{max-width:82%;margin:8px 0;padding:18px 20px;border-radius:24px;
  background:var(--surface);border:1px solid var(--border);
  box-shadow:var(--shadow-lg);animation:pop .35s var(--ease)}
.approval h4{margin:0 0 5px;font-size:14.5px}
.approval h4 span{color:var(--muted)}
pre{margin:10px 0;padding:12px 14px;border-radius:14px;background:var(--surface2);
  font-size:12.5px;white-space:pre-wrap;word-break:break-word;max-height:170px;
  overflow:auto;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
.approval .actions,.actions{display:flex;gap:8px;margin-top:13px;flex-wrap:wrap}
.btn{border:0;border-radius:999px;padding:10px 20px;font-weight:650;font-size:14px;
  transition:all .18s}
.btn.approve{color:var(--on-accent);background:var(--accent)}
.btn.approve:hover{filter:brightness(1.08)}
.btn.approve:active{transform:scale(.97)}
.btn.deny{background:var(--surface2);color:var(--danger)}
.btn:disabled{opacity:.45;cursor:default;transform:none!important;filter:none!important}


/* live activity chips: icon + label of what Rohost is doing now */
.stream-wrap{max-width:82%;min-width:0}
.stream-wrap .msg{max-width:100%}
.activity-chips{display:flex;flex-wrap:wrap;gap:6px;margin:2px 0 8px}
.activity-chip{display:inline-flex;align-items:center;gap:7px;padding:6px 13px 6px 10px;
  border-radius:999px;background:var(--surface2);color:var(--muted);
  font-size:12.5px;font-weight:560;animation:pop .3s var(--ease)}
.activity-chip svg{width:14px;height:14px;flex:0 0 14px}
.activity-chip .spin{width:13px;height:13px;flex:0 0 13px;border-radius:50%;
  border:2px solid var(--border);border-top-color:var(--muted);
  animation:spin .8s linear infinite}
.activity-chip.done{opacity:.75}
.activity-chip .tick{color:var(--ok);font-size:12px;font-weight:700}
@keyframes spin{to{transform:rotate(360deg)}}
.chip-row{display:flex;margin:4px 0}

/* ---------- composer: big pill ---------- */
.composer-wrap{padding:10px 24px 20px}
.composer{max-width:var(--col);margin:0 auto;display:flex;align-items:flex-end;
  gap:4px;background:var(--surface2);border:1px solid var(--border);
  border-radius:32px;padding:7px;transition:border-color .25s,box-shadow .25s}
.composer:focus-within{border-color:rgba(127,127,127,.45);box-shadow:var(--glow)}
.composer textarea{flex:1;border:0;outline:0;resize:none;background:transparent;
  color:var(--text);font:inherit;padding:12px 8px;max-height:150px}
.composer textarea::placeholder{color:var(--muted)}
.icon-btn{width:42px;height:42px;flex:0 0 42px;border:0;border-radius:50%;
  display:grid;place-items:center;background:transparent;color:var(--muted);
  transition:all .18s}
.icon-btn:hover{background:rgba(127,127,127,.16);color:var(--text)}
.icon-btn:active{transform:scale(.94)}
.icon-btn svg{width:20px;height:20px}
.send{color:var(--on-accent);background:var(--accent)}
.send:hover{color:var(--on-accent);filter:brightness(1.1)}
.send:disabled{opacity:.35;cursor:default;filter:none}
.hint{max-width:var(--col);margin:10px auto 0;text-align:center;font-size:12px;color:var(--muted)}

/* ---------- panels / sleek cards & options ---------- */
.panel{flex:1;overflow-y:auto;padding:30px 28px}
.panel-inner{max-width:var(--col);margin:0 auto}
.panel h3{font-size:26px;margin:0 0 6px;letter-spacing:-.03em;font-weight:720}
.panel .lede{color:var(--muted);margin:0 0 22px;font-size:14.5px}
.card{background:var(--surface);border:1px solid var(--border);
  border-radius:var(--radius);padding:19px 21px;margin-bottom:12px;
  animation:rise .35s var(--ease);transition:background .2s}
.card:hover{background:var(--surface-solid)}
.card .t{font-weight:650;letter-spacing:-.012em;font-size:15.5px}
.card .d{color:var(--muted);font-size:13.5px;margin-top:4px;
  white-space:pre-wrap;word-break:break-word}
.card .meta{color:var(--muted);font-size:12.5px;margin-top:11px}
.pill{display:inline-block;padding:3px 12px;border-radius:999px;font-size:12px;
  font-weight:650;background:var(--surface2);color:var(--muted)}
.empty{text-align:center;color:var(--muted);padding:52px 24px;font-size:14.5px;
  border:1px dashed var(--border);border-radius:var(--radius)}
.field{display:flex;gap:8px;margin-top:15px;flex-wrap:wrap}
.field input{flex:1;min-width:220px;padding:12px 17px;border-radius:999px;
  border:1px solid var(--border);background:var(--surface2);color:var(--text);
  font:inherit;font-size:14px;outline:0;transition:border-color .2s}
.field input:focus{border-color:rgba(127,127,127,.5)}
.path{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:13px;
  background:var(--surface2);padding:12px 15px;border-radius:14px;
  word-break:break-all;margin-top:12px}
.preset-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));
  gap:10px;margin-top:15px}
.preset{border:1px solid var(--border);border-radius:18px;padding:13px;
  background:var(--surface2);color:var(--text);text-align:left;transition:all .2s}
.preset:hover{transform:translateY(-2px)}
.preset[aria-pressed=true]{border-color:var(--muted);box-shadow:var(--glow)}
.preset .swatches{display:flex;gap:5px;margin-bottom:10px}
.preset .sw{width:22px;height:22px;border-radius:50%;border:1px solid var(--border)}
.preset .name{font-weight:650;font-size:14px}
.preset .desc{color:var(--muted);font-size:12.5px;margin-top:2px}
button:focus-visible,input:focus-visible,textarea:focus-visible,a:focus-visible{
  outline:2px solid var(--muted);outline-offset:2px}

/* ---------- live browser panel ---------- */
#browser-toggle{display:inline-flex;align-items:center;gap:8px;border:0;
  background:var(--surface2);color:var(--text);border-radius:999px;
  padding:9px 16px;font-size:13.5px;font-weight:620;margin-left:auto;transition:all .18s}
#browser-toggle:hover{filter:brightness(1.15)}
#browser-toggle .dot{margin:0}
#browser-panel{position:relative;z-index:2;width:0;flex:0 0 0;overflow:hidden;
  display:flex;flex-direction:column;background:var(--rail);
  border-left:1px solid transparent;
  transition:width .32s var(--ease),flex-basis .32s var(--ease)}
#browser-panel.open{width:430px;flex-basis:430px;border-left-color:var(--border)}
.bp-inner{width:430px;display:flex;flex-direction:column;height:100%;min-height:0}
.bp-head{display:flex;align-items:center;gap:10px;padding:18px 20px 12px}
.bp-head h3{font-size:16px;margin:0;font-weight:700}
.bp-head .icon-btn{margin-left:auto;width:36px;height:36px;flex-basis:36px}
.bp-page{padding:0 20px}
.bp-title{font-weight:650;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.bp-url{color:var(--muted);font-size:12.5px;white-space:nowrap;overflow:hidden;
  text-overflow:ellipsis;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
.bp-shot{margin:14px 20px 0;border:1px solid var(--border);border-radius:18px;
  overflow:hidden;background:var(--surface2);min-height:200px;display:grid;place-items:center}
.bp-shot img{width:100%;display:block}
.bp-shot .placeholder{color:var(--muted);font-size:13.5px;text-align:center;
  padding:44px 26px;line-height:1.65}
.bp-actions{padding:16px 20px 0;display:flex;gap:8px;flex-wrap:wrap}
.bp-note{padding:10px 20px 0;color:var(--muted);font-size:12.5px}
.bp-log{flex:1;overflow-y:auto;padding:16px 20px 20px;min-height:80px}
.bp-log .side-label{padding:0 0 8px}
.bp-entry{display:flex;gap:10px;padding:8px 11px;border-radius:12px;font-size:13px;align-items:baseline}
.bp-entry:nth-child(odd){background:var(--surface2)}
.bp-entry time{color:var(--muted);font-size:12px;flex:0 0 auto;
  font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
.bp-entry .what{font-weight:650;flex:0 0 auto}
.bp-entry .detail{color:var(--muted);word-break:break-word;min-width:0}
@media(max-width:1100px){
  #browser-panel.open{position:fixed;right:0;top:0;height:100%;z-index:20;
    width:min(430px,92vw);flex-basis:auto;box-shadow:var(--shadow-lg)}
  .bp-inner{width:min(430px,92vw)}
}
/* ---------- polish pass: sleek reference feel ---------- */
:root{--shadow:0 10px 30px -18px rgba(0,0,0,.55);
  --shadow-lg:0 24px 54px -22px rgba(0,0,0,.8);
  --border-strong:rgba(127,127,127,.32)}
body{font-size:15px;line-height:1.62}
aside{padding:22px 14px 16px}
html[data-sidebar=collapsed] #sidebar{width:66px;flex-basis:66px;padding:22px 9px 16px}
nav button{border-radius:16px;padding:10px 12px;font-size:14.5px}
nav button.active{box-shadow:inset 0 0 0 1px var(--border)}
.new-chat{padding:12px;box-shadow:var(--shadow)}
header{padding:16px 22px 10px}
header h2{padding:8px 17px;box-shadow:inset 0 0 0 1px var(--border)}
#chat{padding:34px 24px 14px}
.thread{gap:6px}
.row{margin:3px 0}
.msg{padding:14px 19px;border-radius:26px;line-height:1.66;
  box-shadow:0 1px 2px rgba(0,0,0,.14)}
.row.agent .msg{border-bottom-left-radius:10px}
.row.me .msg{border-bottom-right-radius:10px}
.msg-actions{min-height:28px;align-items:center}
.copy-btn{padding:5px 10px;border:1px solid transparent}
.copy-btn:hover{border-color:var(--border)}
/* tappable reply options: sleek dotted-outline buttons */
.option-row{display:flex;flex-wrap:wrap;gap:8px;margin:9px 0 2px;
  animation:rise .35s var(--ease)}
.option-btn{border:1.5px dotted var(--border-strong);background:transparent;
  color:var(--text);padding:10px 19px;border-radius:999px;font-size:14px;
  font-weight:560;line-height:1.35;text-align:left;max-width:100%;
  transition:all .18s var(--ease)}
.option-btn:hover:not(:disabled){background:var(--surface2);
  border-style:solid;transform:translateY(-1px)}
.option-btn:active:not(:disabled){transform:scale(.98)}
.option-btn:disabled{opacity:.45;cursor:default}
.option-btn.chosen{opacity:1;background:var(--accent);color:var(--on-accent);
  border:1.5px solid var(--accent);font-weight:650}
.welcome{padding:72px 10px 24px}
.welcome h3{font-size:32px;font-weight:730}
.chips{gap:9px;padding:26px 0 8px}
.chip{border:1.5px dotted var(--border-strong);background:transparent;
  padding:10px 18px;font-size:13.5px;color:var(--text)}
.chip:hover{border-style:solid;background:var(--surface2)}
.thinking{border-radius:18px;border:1px solid var(--border)}
.activity-chip{border:1px solid var(--border);padding:6px 14px 6px 11px}
.composer-wrap{padding:12px 24px 22px}
.composer{border-radius:34px;padding:8px;box-shadow:var(--shadow)}
.composer textarea{padding:13px 10px;font-size:15.5px;line-height:1.5}
.hint{margin-top:11px;font-size:12px;opacity:.85}
.panel{padding:36px 28px 44px}
.panel h3{font-size:28px}
.panel .lede{margin-bottom:26px}
.card{border-radius:26px;padding:22px 24px;margin-bottom:14px;
  box-shadow:0 1px 2px rgba(0,0,0,.12)}
.card:hover{border-color:var(--border-strong)}
.empty{padding:58px 28px;border-radius:26px;border-style:dotted;
  border-width:1.5px;line-height:1.7}
.approval{border-radius:26px;padding:20px 22px;
  border-color:var(--border-strong)}
.btn{padding:11px 22px}
.btn.deny{border:1px solid var(--border)}
.field input,.field select{padding:12px 17px;border-radius:999px;
  border:1px solid var(--border);background:var(--surface2);
  color:var(--text);font:inherit;font-size:14px;outline:0;
  transition:border-color .2s,box-shadow .2s}
.field select{flex:1;min-width:220px;appearance:none;-webkit-appearance:none;
  padding-right:42px;cursor:pointer;
  background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%239b9b9b' stroke-width='2.4' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E");
  background-repeat:no-repeat;background-position:right 16px center;
  background-size:16px}
.field select option{background:var(--surface-solid);color:var(--text)}
.field input:focus,.field select:focus{border-color:var(--border-strong);
  box-shadow:0 0 0 3px var(--accent-soft)}
.preset{border-radius:20px;padding:15px}
.preset[aria-pressed=true]{border-color:var(--border-strong)}
.skill-row{display:flex;gap:16px;padding:11px 2px;align-items:baseline;
  border-top:1px solid var(--border)}
.skill-row:first-child{border-top:0}
.skill-name{flex:0 0 150px;font-weight:650;font-size:14px;
  font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
.skill-desc{color:var(--muted);font-size:13.5px;min-width:0}
.skill-path{display:block;font-size:12px;opacity:.8;margin-top:2px;
  word-break:break-all;
  font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
@media(max-width:560px){.skill-row{flex-direction:column;gap:2px}
  .skill-name{flex:none}}
/* custom tooltips (JS moves title -> data-tip on chrome controls) */
[data-tip]{position:relative}
[data-tip]::after{content:attr(data-tip);position:absolute;z-index:60;
  left:50%;top:calc(100% + 9px);transform:translate(-50%,3px);
  padding:6px 12px;border-radius:999px;background:var(--surface2);
  color:var(--text);border:1px solid var(--border);font-size:12px;
  font-weight:560;line-height:1.3;white-space:nowrap;pointer-events:none;
  opacity:0;transition:opacity .16s,transform .16s var(--ease);
  box-shadow:var(--shadow)}
[data-tip]:hover::after,[data-tip]:focus-visible::after{
  opacity:1;transform:translate(-50%,0)}
html[data-sidebar=collapsed] #sidebar [data-tip]::after{
  left:calc(100% + 12px);top:50%;transform:translate(3px,-50%)}
html[data-sidebar=collapsed] #sidebar [data-tip]:hover::after,
html[data-sidebar=collapsed] #sidebar [data-tip]:focus-visible::after{
  transform:translate(0,-50%)}
#browser-panel [data-tip]::after{left:auto;right:0;transform:translate(0,3px)}
#browser-panel [data-tip]:hover::after{transform:none}
button:focus-visible,input:focus-visible,textarea:focus-visible,
a:focus-visible,select:focus-visible{
  outline:2px solid var(--border-strong);outline-offset:2px;
  box-shadow:0 0 0 4px var(--accent-soft)}
*{scrollbar-color:rgba(127,127,127,.35) transparent}
::-webkit-scrollbar{width:7px;height:7px}
::-webkit-scrollbar-track{background:transparent}
::-webkit-scrollbar-thumb{background:rgba(127,127,127,.28);
  border-radius:99px;border:2px solid transparent;background-clip:padding-box}
::-webkit-scrollbar-thumb:hover{background:rgba(127,127,127,.5);
  background-clip:padding-box}
@media(max-width:760px){
  aside{width:64px;flex-basis:64px;padding:18px 9px}
  html[data-sidebar=collapsed] #sidebar{width:64px;flex-basis:64px;padding:18px 9px}
  .brand .txt,nav button .lbl,.side-foot,.side-label,.chat-list,.new-chat,#copilot-pill{display:none}
  .brand{justify-content:center;padding-bottom:14px}
  nav button{justify-content:center;padding:12px 0;border-radius:50%}
  .badge{position:absolute;margin:0;transform:translate(14px,-12px)}
  header{padding:12px 14px}.msg{max-width:88%}.msg-col{max-width:88%}
  .approval{max-width:94%}
  #chat{padding:22px 14px 10px}.panel{padding:24px 16px}
  .composer-wrap{padding:8px 12px 16px}
  .welcome h3{font-size:27px}
  #copilot-pill-header-text{display:none}
}
/* wrapping guard: long messages never leave the screen; long
   unbroken tokens (URLs, paths, hashes) break inside the bubble */
html,body{overflow-x:hidden;max-width:100%}
main,.view,#chat,.thread,.panel,.panel-inner{min-width:0;max-width:100%}
#chat,.panel{overflow-x:hidden}
.thread>*{min-width:0}
.row{min-width:0;max-width:100%}
.msg-col,.stream-wrap{min-width:0;max-width:min(82%,100%)}
.msg,.msg-body{max-width:100%;min-width:0;overflow-wrap:anywhere;
  word-break:break-word}
.msg *{min-width:0;max-width:100%}
.msg a,.msg strong,.msg li{overflow-wrap:anywhere;word-break:break-word}
pre,.code-wrap{max-width:100%;min-width:0}
pre{overflow-x:auto;white-space:pre-wrap;overflow-wrap:anywhere;
  word-break:break-all}
.table-wrap{display:block;max-width:100%;overflow-x:auto;margin:10px 0;
  border:1px solid var(--border);border-radius:14px}
.table-wrap table{border-collapse:collapse;font-size:13.5px}
.table-wrap th,.table-wrap td{padding:8px 12px;text-align:left;
  border-bottom:1px solid var(--border);vertical-align:top;
  overflow-wrap:anywhere;word-break:break-word;min-width:90px}
.table-wrap tr:last-child td{border-bottom:0}
.thinking,.thinking-lines,.activity-chips,.activity-chip,.approval,
.option-row,.option-btn,.msg-actions{min-width:0;max-width:100%;
  overflow-wrap:anywhere;word-break:break-word}
.activity-chip,.option-btn{white-space:normal;text-align:left}
.card,.card .d,.path,.bp-entry,.bp-entry .detail{min-width:0;
  max-width:100%;overflow-wrap:anywhere;word-break:break-word}
.path{word-break:break-all}
.field>*{min-width:0}
.composer,.composer textarea{min-width:0}
img,svg,video{max-width:100%}
@media(max-width:760px){.msg-col,.stream-wrap{max-width:min(88%,100%)}}
</style></head><body>
<div id="thinking-avatar" data-tip="Rohost" role="status" aria-label="Rohost"><img class="logo-mark mascot m-bob mascot-layer on" id="mascot-front" src="/logo.png" alt="" aria-hidden="true"><img class="logo-mark mascot m-bob mascot-layer" id="mascot-back" src="/logo.png" alt="" aria-hidden="true"><span class="mascot-badge" id="mascot-badge" hidden></span><span class="mascot-status" id="mascot-status" aria-live="polite"></span></div>

<aside id="sidebar">
  <div class="brand"><div class="avatar"><img class="logo-mark mascot m-bob" src="/logo.png" alt="" aria-hidden="true"></div>
    <div class="txt"><h1>Rohost</h1><div class="sub">Personal agent</div></div>
  </div>
  <button class="new-chat" id="new-chat" title="New chat">+ <span class="lbl">New chat</span></button>
  <div class="side-label">Chats</div>
  <div class="chat-list" id="chat-list">
    <div class="chat-empty">No saved chats yet</div>
  </div>
  <div class="side-label">Workspace</div>
  <nav id="nav">
    <button type="button" data-view="chat" title="Chat" aria-label="Chat" class="active" onclick="showView(\'chat\')"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg><span class="lbl">Chat</span></button>
    <button type="button" data-view="goals" title="Goals" aria-label="Goals" onclick="showView(\'goals\')"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/></svg><span class="lbl">Goals</span><span class="badge" id="b-goals"></span></button>
    <button type="button" data-view="schedules" title="Schedules" aria-label="Schedules" onclick="showView(\'schedules\')"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/></svg><span class="lbl">Schedules</span><span class="badge" id="b-schedules"></span></button>
    <button type="button" data-view="approvals" title="Approvals" aria-label="Approvals" onclick="showView(\'approvals\')"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/></svg><span class="lbl">Approvals</span><span class="badge alert" id="b-approvals"></span></button>
    <button type="button" data-view="library" title="Library / Files" aria-label="Library / Files" onclick="showView(\'library\')"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg><span class="lbl">Library / Files</span><span class="badge" id="b-library"></span></button>
    <button type="button" data-view="memory" title="Memory" aria-label="Memory" onclick="showView(\'memory\')"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14a9 3 0 0 0 18 0V5"/><path d="M3 12a9 3 0 0 0 18 0"/></svg><span class="lbl">Memory</span><span class="badge" id="b-memory"></span></button>
    <button type="button" data-view="notifications" title="Notifications" aria-label="Notifications" onclick="showView(\'notifications\')"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/></svg><span class="lbl">Notifications</span><span class="badge" id="b-notifications"></span></button>
    <button type="button" data-view="settings" title="Settings" aria-label="Settings" onclick="showView(\'settings\')"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg><span class="lbl">Settings</span></button>
  </nav>
  <div class="link-pill" id="copilot-pill" role="status"
    aria-label="Copilot link status">
    <span class="dot checking" id="copilot-pill-dot"></span>
    <span id="copilot-pill-text">Checking Copilot…</span>
    <button type="button" class="link-btn" id="copilot-pill-link"
      style="display:none" onclick="showView('settings')">Link</button>
  </div>
  <div class="side-foot"><b><span class="dot"></span>Runs on this machine</b>
    Brain: Copilot. Memory, files and schedules stay local.
    <div style="margin-top:10px;padding-top:10px;border-top:1px solid var(--border)">
      Developed by <a href="https://github.com/rkrohit14092" target="_blank"
        rel="noopener" style="color:var(--accent);font-weight:650;text-decoration:none">Rohit Kumar</a>
    </div>
    <div id="side-version" style="margin-top:8px;font-size:11px;opacity:.75">Rohost __ROHOST_BUILD__</div></div>
</aside>

<main>
  <header><button type="button" id="sidebar-toggle" aria-expanded="true"
      aria-controls="sidebar" title="Collapse sidebar (Ctrl+B)"
      aria-label="Collapse sidebar">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M9.5 4v16"/><path class="chev" d="m16.5 9.5-2.5 2.5 2.5 2.5"/></svg></button>
    <h2 id="view-title">Chat</h2>
    <span class="link-pill" id="copilot-pill-header" role="status"
      aria-label="Copilot link status">
      <span class="dot checking" id="copilot-pill-header-dot"></span>
      <span id="copilot-pill-header-text">Checking Copilot…</span>
      <button type="button" class="link-btn" id="copilot-pill-header-link"
        style="display:none" onclick="showView('settings')">Link</button>
    </span>
    <button type="button" id="browser-toggle" aria-expanded="false"
      title="Watch Rohost's browser live">
      <span class="dot off" id="browser-dot"></span>Browser</button>
    <button class="icon-btn" id="theme"
      title="Toggle light / dark theme" aria-label="Toggle theme">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg></button>
  </header>

  <section class="view active" id="view-chat">
    <div id="chat"><div class="thread" id="thread">
      <div class="welcome" id="welcome">
        <div class="avatar"><img class="logo-mark mascot m-bob" src="/logo.png" alt="" aria-hidden="true"></div>
        <h3>Hi, I'm Rohost</h3>
        <p>Your personal agent, running on this machine. Give me a task,
           ask a question, or pick a starting point below.</p>
        <div class="chips" id="chips"></div>
      </div>
    </div></div>
    <div class="composer-wrap">
      <form class="composer" id="composer">
        <button type="button" class="icon-btn" id="attach" title="Attach a file"
          aria-label="Attach a file"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 5v14M5 12h14"/></svg></button>
        <input type="file" id="file" hidden>
        <textarea id="q" rows="1" placeholder="Message Rohost"
          autocomplete="off" aria-label="Message Rohost"></textarea>
        <button type="button" class="icon-btn" id="mic" title="Voice input"
          aria-label="Voice input"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" x2="12" y1="19" y2="22"/></svg></button>
        <button class="icon-btn send" id="send" title="Send" aria-label="Send">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/></svg></button>
      </form>
      <div class="hint">Enter to send · Shift+Enter for a new line ·
        Rohost asks before anything consequential ·
        <span id="build-stamp">Rohost __ROHOST_BUILD__</span></div>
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
    <h3>Settings</h3><p class="lede">Connect Rohost's brain — Copilot — once, on this machine.</p>
    <div class="card"><div class="t">Appearance</div>
      <div class="d">Pick a look. Your choice is remembered on this machine.</div>
      <div class="preset-grid" id="preset-grid" role="group"
        aria-label="Appearance preset">
        <button type="button" class="preset" data-preset-option="auto"
          aria-pressed="false">
          <span class="swatches"><span class="sw" style="background:#f6f3ee"></span><span class="sw" style="background:#0b0b0f"></span><span class="sw" style="background:#e4571e"></span></span>
          <span class="name">Auto</span>
          <span class="desc" style="display:block">Follow your system light / dark</span></button>
        <button type="button" class="preset" data-preset-option="neutral-dark"
          aria-pressed="false">
          <span class="swatches"><span class="sw" style="background:#0b0b0f"></span><span class="sw" style="background:#17171b"></span><span class="sw" style="background:#e4e4e7"></span></span>
          <span class="name">Neutral Dark</span>
          <span class="desc" style="display:block">True dark, no colour cast</span></button>
        <button type="button" class="preset" data-preset-option="midnight"
          aria-pressed="false">
          <span class="swatches"><span class="sw" style="background:#050914"></span><span class="sw" style="background:#0d1426"></span><span class="sw" style="background:#5b8cff"></span></span>
          <span class="name">Midnight</span>
          <span class="desc" style="display:block">Deep blue-black with blue accents</span></button>
        <button type="button" class="preset" data-preset-option="warm-light"
          aria-pressed="false">
          <span class="swatches"><span class="sw" style="background:#f6f3ee"></span><span class="sw" style="background:#fffdfa"></span><span class="sw" style="background:#e4571e"></span></span>
          <span class="name">Warm Light</span>
          <span class="desc" style="display:block">Soft cream with orange accents</span></button>
        <button type="button" class="preset" data-preset-option="clean-light"
          aria-pressed="false">
          <span class="swatches"><span class="sw" style="background:#f4f6fa"></span><span class="sw" style="background:#ffffff"></span><span class="sw" style="background:#2563eb"></span></span>
          <span class="name">Clean Light</span>
          <span class="desc" style="display:block">Crisp white with blue accents</span></button>
      </div>
    </div>
    <div class="card"><div class="t">Copilot</div>
      <div class="d" id="copilot-status">Checking…</div>
      <div id="copilot-install" style="display:none">
        <p class="d">Install the Copilot CLI first, then come back here:</p>
        <pre style="background:var(--surface2);padding:10px 12px;border-radius:10px">npm install -g @github/copilot</pre></div>
      <div class="actions" style="display:flex;gap:8px;margin-top:14px">
        <button class="btn approve" id="copilot-link">Link Copilot</button>
        <button class="btn deny" id="copilot-refresh" style="color:var(--text)">Refresh status</button></div>
      <pre id="copilot-output" style="display:none;background:var(--surface2);padding:12px;border-radius:10px;white-space:pre-wrap;word-break:break-word;margin-top:14px;font-size:13px"></pre>
      <p class="meta">Linking opens GitHub's device sign-in. Rohost never sees your password — you approve on GitHub, and the sign-in stays on this machine.</p>
    </div>
    <div class="card"><div class="t">Speed</div>
      <div class="d">Model and reasoning effort for replies. Auto + Low
        is the fast default; raise effort for harder work.</div>
      <div class="field">
        <select id="model-select" aria-label="Model">
          <option value="auto">Auto — fast routing (recommended)</option>
          <option value="default">Copilot default</option>
          <option value="claude-haiku-4.5">Claude Haiku 4.5 — small &amp; fast</option>
        </select>
        <input id="model-custom" type="text" autocomplete="off"
          spellcheck="false" placeholder="Custom model id (optional)"
          aria-label="Custom model id"></div>
      <div class="field">
        <select id="effort-select" aria-label="Reasoning effort">
          <option value="low">Effort: Low — fastest</option>
          <option value="medium">Effort: Medium</option>
          <option value="high">Effort: High</option>
          <option value="xhigh">Effort: Extra high</option>
          <option value="max">Effort: Max — slowest, deepest</option>
          <option value="default">Effort: Copilot default</option>
        </select>
        <button class="btn approve" id="model-save">Save</button></div>
      <p class="meta" id="model-note">Saved on this machine and used
        from your next message.</p>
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
    </div>
    <div class="card"><div class="t">Soul &amp; skills</div>
      <div class="d">Rohost's personality and playbooks. Edit the persona
        files to make Rohost yours — they are read on every work run and
        never overwritten.</div>
      <div class="side-label" style="padding-left:0">Persona files</div>
      <div id="persona-list"><div class="d">Loading…</div></div>
      <div class="side-label" style="padding-left:0">Built-in skills</div>
      <div id="skills-list"><div class="d">Loading…</div></div>
      <p class="meta">Skills are playbooks Copilot loads on demand.
        Also in your terminal: <span class="path"
        style="display:inline-block;margin:0;padding:2px 10px">rohost skills</span></p>
    </div>
        <div class="card"><div class="t">Saved sign-ins</div>
      <div class="d" id="signins-note">Passwords live only in your OS
        keychain — never in Rohost files, chat, or logs.</div>
      <div id="signins-list"><div class="d">Loading…</div></div>
    </div>
    <div class="card"><div class="t">Approved folders</div>
      <div class="d">Folders Rohost may read and write in without
        asking again. Mention a new folder in chat and Rohost will
        ask for approval first.</div>
      <div id="folders-list"><div class="d">Loading…</div></div>
    </div>
    <div class="card"><div class="t">About Rohost</div>
      <div class="d">Open-source personal agent. Brain: Copilot.
        Body, memory and files: this machine.</div>
      <p class="meta">Version <span id="about-version">__ROHOST_BUILD__</span></p>
      <p class="meta">Developed by
        <a href="https://github.com/rkrohit14092" target="_blank" rel="noopener"
          style="color:var(--accent);font-weight:650;text-decoration:none">Rohit Kumar</a>
        · github.com/rkrohit14092</p>
    </div></div></div></section>
</main>

<aside id="browser-panel" aria-label="Live browser">
  <div class="bp-inner">
    <div class="bp-head">
      <span class="dot off" id="bp-dot"></span>
      <h3>Browser</h3>
      <button type="button" class="icon-btn" id="browser-close"
        title="Close browser panel" aria-label="Close browser panel">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg></button>
    </div>
    <div class="bp-page">
      <div class="bp-title" id="bp-title">No page open yet</div>
      <div class="bp-url" id="bp-url">Rohost's browser will appear here when it acts on the web.</div>
    </div>
    <div class="bp-shot" id="bp-shot">
      <div class="placeholder" id="bp-placeholder">Nothing to show yet.<br>
        When Rohost opens a page, you will see it here live.</div>
      <img id="bp-img" alt="Current browser page" style="display:none">
    </div>
    <div class="bp-actions">
      <button type="button" class="btn approve" id="bp-takeover">Take over</button>
      <button type="button" class="btn deny" id="bp-handback"
        style="color:var(--text);display:none">Hand back to Rohost</button>
    </div>
    <div class="bp-note" id="bp-note">Take over opens the same browser in a
      window on this machine so you can act yourself. Rohost pauses until
      you hand it back.</div>
    <div class="bp-log">
      <div class="side-label">Recent browser actions</div>
      <div id="bp-entries"><div class="bp-entry">
        <span class="detail">No browser actions yet.</span></div></div>
    </div>
  </div>
</aside>

<div id="signin-overlay" style="display:none;position:fixed;inset:0;z-index:60;align-items:center;justify-content:center;padding:20px;background:rgba(0,0,0,.55)">
  <div class="card" style="max-width:420px;width:100%">
    <div class="t" id="signin-title">Sign in required</div>
    <div class="d" id="signin-desc"></div>
    <div class="field"><input id="signin-username" type="text"
      autocomplete="username" spellcheck="false" placeholder="Username"
      aria-label="Username"></div>
    <div class="field"><input id="signin-password" type="password"
      autocomplete="current-password" placeholder="Password"
      aria-label="Password"></div>
    <p class="meta" id="signin-note"></p>
    <p class="meta" id="signin-error" style="display:none;color:var(--danger,#e5484d);white-space:pre-wrap"></p>
    <div class="actions" style="display:flex;gap:8px;margin-top:14px">
      <button class="btn approve" id="signin-submit">Save &amp; sign in</button>
      <button class="btn deny" id="signin-cancel" style="color:var(--text)">Cancel</button>
    </div>
  </div>
</div>

<script>
/* Navigation first, defined before anything else can fail. */
var TITLES={chat:'Chat',goals:'Goals',schedules:'Schedules',
  approvals:'Approvals',memory:'Memory',notifications:'Notifications',
  library:'Library / Files',settings:'Settings'};
window.showView=function(view){
  try{
    document.querySelectorAll('#nav button').forEach(function(b){
      b.classList.toggle('active',b.dataset.view===view)});
    document.querySelectorAll('.view').forEach(function(v){
      v.classList.toggle('active',v.id==='view-'+view)});
    var t=document.getElementById('view-title');
    if(t)t.textContent=TITLES[view]||view;
    if(typeof refresh==='function')refresh();
    if(view==='settings'&&typeof copilotStatus==='function')copilotStatus();
    if(view==='settings'&&typeof loadSettings==='function')loadSettings();
  }catch(e){console.error('showView',e)}
};
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>(
  {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const thread=$('thread'),chat=$('chat'),q=$('q');
const shownApprovals=new Set();
let started=false;
let currentChatId=null,savedChats=[];

const SUGGESTIONS=[
  'What are my active goals?',
  'Summarise what you remember about me',
  'Plan my day around my goals',
  'Check in on my scheduled work',
  'Remember that I prefer short status updates'];
try{$('chips').innerHTML=SUGGESTIONS.map(s=>
  '<button class="chip" type="button">'+esc(s)+'</button>').join('');
document.querySelectorAll('.chip').forEach(c=>
  c.onclick=()=>{q.value=c.textContent;submit()})}catch(e){console.error(e)}

/* navigation */
document.querySelectorAll('#nav button').forEach(b=>
  b.addEventListener('click',()=>showView(b.dataset.view)));

/* sidebar collapse / expand (persisted, applied pre-paint in <head>) */
function syncSidebarToggle(){
  const collapsed=document.documentElement.dataset.sidebar==='collapsed';
  const btn=$('sidebar-toggle');if(!btn)return;
  btn.setAttribute('aria-expanded',String(!collapsed));
  btn.title=(collapsed?'Expand':'Collapse')+' sidebar (Ctrl+B)';
  btn.dataset.tip=btn.title;
  btn.setAttribute('aria-label',(collapsed?'Expand':'Collapse')+' sidebar');
}
function toggleSidebar(){
  const root=document.documentElement;
  const collapsed=root.dataset.sidebar!=='collapsed';
  if(collapsed)root.dataset.sidebar='collapsed';
  else delete root.dataset.sidebar;
  try{localStorage.setItem('rohost-sidebar',
    collapsed?'collapsed':'expanded')}catch(e){}
  syncSidebarToggle();
}
try{$('sidebar-toggle').onclick=toggleSidebar;syncSidebarToggle();
document.addEventListener('keydown',e=>{
  if((e.ctrlKey||e.metaKey)&&!e.altKey&&
     (e.key==='b'||e.key==='B')){
    const t=e.target;
    if(t&&(t.tagName==='INPUT'||t.tagName==='TEXTAREA'||
       t.isContentEditable))return;
    e.preventDefault();toggleSidebar();}
})}catch(e){console.error(e)}

/* chat */
function scroll(){chat.scrollTop=chat.scrollHeight}
function hideWelcome(){started=true;const w=$('welcome');
  if(w)w.style.display='none'}
function showWelcome(){started=false;const w=$('welcome');
  if(w)w.style.display=''}
function clearThread(){
  thread.querySelectorAll('.row,.approval').forEach(n=>n.remove());
  shownApprovals.clear();
}
/* saved chat history: sidebar list, load, new, delete, restore latest */
function chatWhen(iso){
  const d=new Date(iso);if(isNaN(d))return '';
  const now=new Date(),sameDay=d.toDateString()===now.toDateString();
  return sameDay?d.toLocaleTimeString([],{hour:'numeric',minute:'2-digit'})
    :d.toLocaleDateString([],{day:'numeric',month:'short'})+' '+
     d.toLocaleTimeString([],{hour:'numeric',minute:'2-digit'});
}
function renderChats(){
  const list=$('chat-list');list.innerHTML='';
  if(!savedChats.length){
    list.innerHTML='<div class="chat-empty">No saved chats yet</div>';return}
  savedChats.forEach(c=>{
    const row=document.createElement('div');
    row.className='chat-row'+(c.id===currentChatId?' active':'');
    const item=document.createElement('button');
    item.type='button';item.className='chat-item';
    item.title=c.title||'New chat';
    const title=document.createElement('span');
    title.className='chat-title';title.textContent=c.title||'New chat';
    const when=document.createElement('span');
    when.className='chat-when';when.textContent=chatWhen(c.updated);
    item.append(title,when);
    item.onclick=()=>openChat(c.id);
    const del=document.createElement('button');
    del.type='button';del.className='chat-del';del.textContent='×';
    del.title='Delete chat';del.setAttribute('aria-label','Delete chat');
    del.onclick=e=>{e.stopPropagation();deleteChat(c.id,c.title)};
    row.append(item,del);list.appendChild(row);
  });
}
async function loadChats(restoreLatest){
  try{
    const r=await(await fetch('/api/chats')).json();
    savedChats=r.chats||[];renderChats();
    if(restoreLatest&&currentChatId===null&&!started&&savedChats.length)
      await openChat(savedChats[0].id);
  }catch(e){console.error('loadChats',e)}
}
async function openChat(id){
  try{
    const r=await fetch('/api/chats/'+id);
    if(!r.ok)return;
    const c=(await r.json()).chat;if(!c)return;
    currentChatId=c.id;clearThread();
    if(c.messages&&c.messages.length){
      hideWelcome();
      c.messages.forEach(m=>
        addMsg(m.text,m.role==='user'?'me':'agent'));
    }else showWelcome();
    renderChats();showView('chat');scroll();
  }catch(e){console.error('openChat',e)}
}
async function newChat(){
  showView('chat');
  const cur=savedChats.find(c=>c.id===currentChatId);
  if(cur&&!cur.message_count){clearThread();showWelcome();q.focus();return}
  try{
    const r=await(await fetch('/api/chats',{method:'POST',
      headers:{'Content-Type':'application/json'},body:'{}'})).json();
    currentChatId=r.chat?r.chat.id:null;
  }catch(e){currentChatId=null}
  clearThread();showWelcome();await loadChats();q.focus();
}
async function deleteChat(id,title){
  if(!confirm('Delete "'+(title||'New chat')+'"? '+
    'Its saved history on this machine will be removed.'))return;
  try{await fetch('/api/chats/'+id,{method:'DELETE'})}catch(e){}
  if(id===currentChatId){
    currentChatId=null;clearThread();showWelcome();
    await loadChats(true);
  }else await loadChats();
}
async function saveNotice(role,text){
  if(currentChatId===null)return;
  try{await fetch('/api/chats/'+currentChatId+'/messages',
    {method:'POST',headers:{'Content-Type':'application/json'},
     body:JSON.stringify({role,text})});loadChats()}catch(e){}
}
/* copy buttons: exact message text, clipboard with fallback */
const COPY_ICON='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '+
  'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'+
  '<rect x="9" y="9" width="12" height="12" rx="2"/>'+
  '<path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>';
const TICK_ICON='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '+
  'stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">'+
  '<path d="m4 12.5 5 5L20 6.5"/></svg>';
async function copyText(text){
  try{
    if(navigator.clipboard&&window.isSecureContext){
      await navigator.clipboard.writeText(text);return true;
    }
    throw new Error('clipboard unavailable');
  }catch(e){
    const ta=document.createElement('textarea');
    ta.value=text;ta.setAttribute('readonly','');
    ta.style.position='fixed';ta.style.opacity='0';
    document.body.appendChild(ta);ta.select();
    let ok=false;
    try{ok=document.execCommand('copy')}catch(e2){}
    ta.remove();return ok;
  }
}
function makeCopyBtn(getText,label){
  const b=document.createElement('button');
  b.type='button';b.className='copy-btn';
  b.title=label||'Copy message';b.setAttribute('aria-label',b.title);
  b.innerHTML=COPY_ICON+'<span>Copy</span>';
  b.onclick=async()=>{
    const ok=await copyText(getText());
    b.innerHTML=(ok?TICK_ICON:COPY_ICON)+
      '<span>'+(ok?'Copied':'Copy failed')+'</span>';
    b.classList.toggle('copied',ok);
    clearTimeout(b._copyTimer);
    b._copyTimer=setTimeout(()=>{
      b.innerHTML=COPY_ICON+'<span>Copy</span>';
      b.classList.remove('copied')},1600);
  };
  return b;
}
/* tappable options: a reply ending in a clear bounded choice carries
   one final line  [[options: First choice | Second choice]]
   (the convention taught in the prompt). Render sleek dotted-outline
   buttons under the bubble; tapping one sends that exact text. */
function parseOptions(raw){
  const m=String(raw).match(/\[\[options:\s*([^\]]+)\]\]\s*$/);
  if(!m)return{text:String(raw),options:[]};
  const options=m[1].split('|').map(s=>s.trim()).filter(Boolean)
    .slice(0,4);
  return{text:String(raw).slice(0,m.index).replace(/\s+$/,''),
    options:options.length>1?options:[]};
}
let submitting=false;
function appendOptions(col,options){
  if(!options||!options.length||!col)return;
  col.querySelector('.option-row')?.remove();
  const rowEl=document.createElement('div');
  rowEl.className='option-row';
  rowEl.setAttribute('role','group');
  rowEl.setAttribute('aria-label','Reply options');
  options.forEach(text=>{
    const b=document.createElement('button');
    b.type='button';b.className='option-btn';b.textContent=text;
    b.onclick=()=>{
      if(submitting)return;
      rowEl.querySelectorAll('button').forEach(x=>{
        x.disabled=true;x.classList.toggle('chosen',x===b)});
      q.value=text;submit();
    };
    rowEl.appendChild(b);
  });
  const actions=col.querySelector('.msg-actions');
  if(actions)col.insertBefore(rowEl,actions);
  else col.appendChild(rowEl);
}
/* plain text, except markdown tables which scroll inside their
   own wrapper so a wide table never pushes the page sideways */
function appendTextOrTables(el,part){
  const lines=part.split('\\n');
  let buf=[];
  const flush=()=>{if(buf.length){
    el.appendChild(document.createTextNode(buf.join('\\n')));buf=[]}};
  const cells=s=>s.trim().replace(/^\\||\\|$/g,'').split('|')
    .map(c=>c.trim());
  for(let n=0;n<lines.length;n++){
    if(lines[n].includes('|')&&n+1<lines.length&&
       /^\\s*\\|?[\\s:|-]+\\|?\\s*$/.test(lines[n+1])&&
       lines[n+1].includes('-')){
      flush();
      const wrap=document.createElement('div');
      wrap.className='table-wrap';
      const table=document.createElement('table');
      const head=document.createElement('tr');
      cells(lines[n]).forEach(c=>{
        const th=document.createElement('th');th.textContent=c;
        head.appendChild(th)});
      table.appendChild(head);n+=2;
      while(n<lines.length&&lines[n].includes('|')&&lines[n].trim()){
        const tr=document.createElement('tr');
        cells(lines[n]).forEach(c=>{
          const td=document.createElement('td');td.textContent=c;
          tr.appendChild(td)});
        table.appendChild(tr);n++}
      n--;wrap.appendChild(table);el.appendChild(wrap);
    }else buf.push(lines[n]);
  }
  flush();
}
/* render ``` fenced blocks as code with their own copy button;
   everything else stays plain text (textContent only, no HTML) */
function renderRich(el,raw){
  const parsed=parseOptions(raw);
  raw=parsed.text;
  el.dataset.options=JSON.stringify(parsed.options);
  el.dataset.copyText=raw;
  const parts=String(raw).split(/```[^\\n`]*\\n?/);
  el.textContent='';
  parts.forEach((part,i)=>{
    if(i%2===1){
      const code=part.replace(/\\n$/,'');
      const wrap=document.createElement('div');wrap.className='code-wrap';
      const pre=document.createElement('pre');pre.textContent=code;
      const btn=makeCopyBtn(()=>code,'Copy code');
      btn.classList.add('code-copy');
      wrap.appendChild(pre);wrap.appendChild(btn);el.appendChild(wrap);
    }else if(part){
      appendTextOrTables(el,part);
    }
  });
}
function addMsg(text,who,opts){
  hideWelcome()
  const row=document.createElement('div');row.className='row '+who;
  row.innerHTML='<div class="mini">'+(who==='me'?'You':'R')+'</div>'+
    '<div class="msg-col"><div class="msg"></div>'+
    '<div class="msg-actions"></div></div>';
  if(who==='me')row.querySelector('.mini').textContent='›';
  const msg=row.querySelector('.msg');
  renderRich(msg,text);
  if(!opts||opts.copy!==false){
    row.querySelector('.msg-actions').appendChild(
      makeCopyBtn(()=>msg.dataset.copyText??msg.textContent));
  }
  if(who==='agent'){
    try{appendOptions(row.querySelector('.msg-col'),
      JSON.parse(msg.dataset.options||'[]'))}catch(e){}
  }
  thread.appendChild(row);scroll();return msg;
}
function revealCopy(msg){
  /* for placeholder bubbles (typing/upload) once final text is set */
  const actions=msg.closest('.msg-col')?.querySelector('.msg-actions');
  if(actions&&!actions.children.length){
    delete msg.dataset.copyText;
    actions.appendChild(
      makeCopyBtn(()=>msg.dataset.copyText??msg.textContent));
  }
}
/* thinking state: body.working grows the top-center mascot avatar
   to double size (54px idle -> 108px); the pill below it shows the
   live activity ("Thinking…", "Opening page…", "Running tests…"). */
/* mascot variants per task: idle logo, thinking, browsing, coding,
   success (3s after done); approval waiting = thinking + badge */
const MASCOT_STATES={idle:'/logo.png',thinking:'/mascot/thinking.png',
  browsing:'/mascot/browsing.png',coding:'/mascot/coding.png',
  success:'/mascot/success.png'};
Object.values(MASCOT_STATES).forEach(src=>{const i=new Image();i.src=src});
let workingCount=0,activityState='thinking',approvalWaiting=0;
let mascotState='idle',successUntil=0,successTimer=null;
let statusLabel='Thinking',browserUsedInTask=false;
const STATUS_TEXT={'Opening browser':'Opening page…',
  'Waiting for your approval':'Waiting for approval…'};
function setStatus(label){
  if(label)statusLabel=label;
  const el=document.getElementById('mascot-status');
  if(!el)return;
  el.textContent=approvalWaiting>0?'Waiting for approval…'
    :(STATUS_TEXT[statusLabel]||(statusLabel+'…'));
}
function paintMascot(state){
  if(state===mascotState)return;mascotState=state;
  const front=document.getElementById('mascot-front'),
    back=document.getElementById('mascot-back');
  if(!front||!back)return;
  const showing=front.classList.contains('on')?front:back;
  const hidden=showing===front?back:front;
  hidden.src=MASCOT_STATES[state]||MASCOT_STATES.idle;
  hidden.classList.add('on');showing.classList.remove('on');
  document.getElementById('thinking-avatar').dataset.state=state;
}
function refreshMascot(){
  const badge=document.getElementById('mascot-badge');
  if(badge){badge.hidden=!approvalWaiting;
    badge.textContent=approvalWaiting||''}
  if(approvalWaiting>0)paintMascot('thinking');
  else if(workingCount>0)paintMascot(activityState);
  else if(Date.now()<successUntil)paintMascot('success');
  else paintMascot('idle');
}
function setApprovalWaiting(n){
  approvalWaiting=Math.max(0,n||0);
  document.getElementById('thinking-avatar')
    .classList.toggle('waiting',approvalWaiting>0);
  setStatus();refreshMascot();
}
function mascotForChip(icon,label){
  if(icon==='browser')browserUsedInTask=true;
  if(icon==='browser'||label==='Researching')activityState='browsing';
  else if(['test','file','run','upload'].includes(icon))
    activityState='coding';
  else if(label)activityState='thinking';
  if(label)setStatus(label);
  refreshMascot();
}
function setWorking(on,ok){
  workingCount=Math.max(0,workingCount+(on?1:-1));
  const active=workingCount>0;
  document.body.classList.toggle('working',active);
  const avatar=document.getElementById('thinking-avatar');
  if(avatar){
    avatar.dataset.tip=active?'Rohost is working…':'Rohost';
    avatar.setAttribute('aria-label',active?'Rohost is working':'Rohost');
  }
  if(on){activityState='thinking';successUntil=0;
    document.body.classList.remove('celebrating');
    clearTimeout(successTimer);setStatus('Thinking');}
  else if(!active&&ok!==false){
    /* success mascot + "Done ✓" pill briefly, avatar stays big */
    successUntil=Date.now()+3000;
    document.body.classList.add('celebrating');
    const el=document.getElementById('mascot-status');
    if(el&&!approvalWaiting)el.textContent='Done ✓';
    clearTimeout(successTimer);
    successTimer=setTimeout(()=>{
      document.body.classList.remove('celebrating');refreshMascot();
    },3050);
  }else if(!active)document.body.classList.remove('celebrating');
  refreshMascot();
}
function addTyping(){
  setWorking(true);
  const m=addMsg('','agent',{copy:false});
  m.innerHTML='<span class="typing"><i></i><i></i><i></i></span> '+
    '<span class="elapsed">Thinking… 0s</span>';
  const t0=Date.now(),el=m.querySelector('.elapsed');
  m._timer=setInterval(()=>{if(el)el.textContent=
    'Thinking… '+Math.round((Date.now()-t0)/1000)+'s'},1000);
  scroll();return m;
}
function stopTyping(m){
  if(m&&m._timer){clearInterval(m._timer);m._timer=null;setWorking(false)}
}

/* live activity chips derived from activity/browser/approval events */
const CHIP_ICONS={
  think:'<path d="M12 3l1.9 5.6L19.5 10l-5.6 1.9L12 17.5l-1.9-5.6L4.5 10l5.6-1.4z"/>',
  browser:'<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a15 15 0 0 1 0 18M12 3a15 15 0 0 0 0 18"/>',
  test:'<path d="M9 3h6M10 3v6l-5.5 9A2 2 0 0 0 6.2 21h11.6a2 2 0 0 0 1.7-3L14 9V3"/>',
  file:'<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/>',
  search:'<circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>',
  run:'<path d="m5 7 5 5-5 5M12 19h7"/>',
  shield:'<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
  memory:'<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14a8 3 0 0 0 16 0V5"/><path d="M4 12a8 3 0 0 0 16 0"/>',
  clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  goal:'<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
  upload:'<path d="M12 16V4m0 0 4 4m-4-4L8 8"/><path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3"/>'};
function chipFor(text){
  const t=String(text||'').trim();
  /* Human labels only: internal/raw events (model.call_start,
     assistant.idle, JSON, Done (exit 0), tool results) stay in the
     thinking area, never chips. */
  if(!t||/^(model\.|assistant\.|session\.|tool\.|result\b|done\b|finished\b|✓|✗)/i.test(t))
    return null;
  const low=t.toLowerCase();
  const rules=[
    [/browser_open|browser_act|▶[^\\n]*browser/,'browser','Opening browser'],
    [/approv|permission/,'shield','Waiting for your approval'],
    [/test|pytest|unittest|smoke/,'test','Running tests'],
    [/▶\\s*(view|read|cat)/,'file','Reading files'],
    [/▶\\s*(edit|write|create|apply_patch)/,'file','Working on files'],
    [/upload|attach|saving (the )?file/,'upload','Saving file'],
    [/remember/,'memory','Saving to memory'],
    [/memory|recall/,'memory','Checking memory'],
    [/schedul|remind/,'clock','Scheduling'],
    [/goal/,'goal','Checking goals'],
    [/search|research|look(ing)? up/,'search','Researching'],
    [/check|verif|inspect|review/,'search','Checking'],
    [/file|folder|document/,'file','Working on files'],
    [/▶\\s*(shell|bash|run|exec)|shell|command/,'run','Running command'],
    [/think|plan:|reason|starting copilot/,'think','Thinking']];
  for(const [re,icon,label] of rules)if(re.test(low))return{icon,label};
  return null;
}
function makeChip(icon,label,done){
  const c=document.createElement('span');
  c.className='activity-chip'+(done?' done':'');
  c.dataset.label=label;
  c.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '+
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'+
    (CHIP_ICONS[icon]||CHIP_ICONS.think)+'</svg><span></span>'+
    (done?'<span class="tick">✓</span>':'<span class="spin"></span>');
  c.children[1].textContent=label;
  return c;
}
function finishChips(wrap){
  wrap.querySelectorAll('.activity-chip:not(.done)').forEach(c=>{
    c.classList.add('done');
    const sp=c.querySelector('.spin');
    if(sp){const tick=document.createElement('span');
      tick.className='tick';tick.textContent='✓';sp.replaceWith(tick);}
  });
}
function addActivityChip(text,done){
  hideWelcome();
  const row=document.createElement('div');row.className='chip-row';
  const wrap=document.createElement('div');wrap.className='activity-chips';
  const c=chipFor(text);
  if(c)mascotForChip(c.icon,c.label);
  if(!c)return wrap;
  wrap.appendChild(makeChip(c.icon,c.label,!!done));
  row.appendChild(wrap);thread.appendChild(row);scroll();
  return wrap;
}

function addStreamingMsg(){
  hideWelcome();setWorking(true);
  const row=document.createElement('div');row.className='row agent';
  row.innerHTML='<div class="mini">R</div><div class="stream-wrap">'+
    '<div class="activity-chips"></div><div class="msg">'+
    '<details class="thinking" open><summary>'+
    '<span class="typing"><i></i><i></i><i></i></span>'+
    '<span class="thinking-label">Thinking… 0s</span></summary>'+
    '<div class="thinking-lines"></div></details>'+
    '<div class="msg-body"></div></div>'+
    '<div class="msg-actions"></div></div>';
  thread.appendChild(row);scroll();
  const chips=row.querySelector('.activity-chips');
  chips.appendChild(makeChip('think','Thinking'));
  const box=row.querySelector('.thinking'),
    label=row.querySelector('.thinking-label'),
    lines=row.querySelector('.thinking-lines'),
    body=row.querySelector('.msg-body'),t0=Date.now();
  const timer=setInterval(()=>{label.textContent=
    'Thinking… '+Math.round((Date.now()-t0)/1000)+'s'},1000);
  return {
    activity(text){
      const c=chipFor(text);
      if(c)mascotForChip(c.icon,c.label);
      const last=chips.lastElementChild;
      if(c&&(!last||last.dataset.label!==c.label)){
        finishChips(chips);
        chips.appendChild(makeChip(c.icon,c.label));
        /* activity is now a full live log: keep only recent chips,
           every line stays readable in the thinking area below */
        while(chips.children.length>6)chips.firstElementChild.remove();
      }
      const line=document.createElement('div');
      line.textContent=text;lines.appendChild(line);
      lines.scrollTop=lines.scrollHeight;scroll();
    },
    chunk(text){body.textContent+=text;scroll()},
    finish(reply){
      clearInterval(timer);setWorking(false);
      if(reply!=null)renderRich(body,reply);
      else body.dataset.copyText=body.textContent;
      const actions=row.querySelector('.msg-actions');
      if(actions&&!actions.children.length&&body.textContent){
        actions.appendChild(makeCopyBtn(
          ()=>body.dataset.copyText??body.textContent));
      }
      try{appendOptions(row.querySelector('.stream-wrap'),
        JSON.parse(body.dataset.options||'[]'))}catch(e){}
      label.textContent='Thinking / activity';
      box.querySelector('.typing')?.remove();
      box.open=false;finishChips(chips);scroll();
    },
    fail(text){this.finish(text)}
  };
}
async function submit(){
  const text=q.value.trim();if(!text||submitting)return;
  submitting=true;browserUsedInTask=false;
  q.value='';q.style.height='auto';$('send').disabled=true;
  addMsg(text,'me');
  const stream=addStreamingMsg();
  let sawEvent=false,finished=false;
  try{
    const ctl=new AbortController();
    const timer=setTimeout(()=>ctl.abort(),600000);
    try{
      const resp=await fetch('/api/ask/stream',{method:'POST',
        signal:ctl.signal,headers:{'Content-Type':'application/json'},
        body:JSON.stringify({text,conversation_id:currentChatId})});
      if(!resp.ok||!resp.body||!resp.body.getReader)
        throw new Error('stream unavailable');
      const reader=resp.body.getReader(),decoder=new TextDecoder();
      let buffer='';
      for(;;){
        const {done,value}=await reader.read();
        if(done)break;
        buffer+=decoder.decode(value,{stream:true});
        let cut;
        while((cut=buffer.indexOf('\\n\\n'))>=0){
          const block=buffer.slice(0,cut);buffer=buffer.slice(cut+2);
          const line=block.split('\\n').find(l=>l.startsWith('data:'));
          if(!line)continue;
          let event;try{event=JSON.parse(line.slice(5))}catch(e){continue}
          sawEvent=true;
          if(event.type==='start'&&event.conversation_id)
            currentChatId=event.conversation_id;
          else if(event.type==='activity')stream.activity(event.text);
          else if(event.type==='chunk')stream.chunk(event.text);
          else if(event.type==='done'){
            if(event.conversation_id)currentChatId=event.conversation_id;
            stream.finish(event.reply||'');finished=true;
          }
        }
      }
    }finally{clearTimeout(timer)}
    if(!finished)
      stream.finish(sawEvent
        ? 'The reply stream ended early. Your message was saved — '+
          'reload to see the saved conversation.'
        : 'Rohost returned an empty reply. '+
          'Check Settings: is Copilot linked?');
  }catch(e){
    if(!sawEvent){
      /* streaming endpoint unreachable: fall back to plain ask */
      try{
        const r=await(await fetch('/api/ask',{method:'POST',
          headers:{'Content-Type':'application/json'},
          body:JSON.stringify({text,conversation_id:currentChatId})})).json();
        if(r.conversation_id)currentChatId=r.conversation_id;
        stream.finish(r.reply||'Rohost returned an empty reply. '+
          'Check Settings: is Copilot linked?');
      }catch(e2){
        stream.fail('Something went wrong reaching Rohost. '
          +'Your message may not have been saved — '
          +'check that Rohost is still running, then retry.');
      }
    }else{
      stream.fail((e&&e.name==='AbortError')
        ? 'That took too long and timed out. Copilot may not be linked '+
          'yet — open Settings and use "Link Copilot", then try again.'
        : 'Something went wrong reaching Rohost. '+
          'Your message was saved — reload to see the conversation.');
    }
  }
  closeBrowserAfterTask();
  submitting=false;
  $('send').disabled=false;q.focus();scroll();refresh();loadChats();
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
  addMsg('Attaching '+f.name+'…','me');
  const upChip=addActivityChip('Saving file '+f.name);
  const wait=addTyping();
  await saveNotice('user','Attaching '+f.name+'…');
  try{
    await fetch('/api/upload?name='+encodeURIComponent(f.name),
      {method:'POST',body:f});
    stopTyping(wait);
    wait.textContent='Saved "'+f.name+'" to your local workspace. '+
      'Ask me anything about it.';
  }catch(err){stopTyping(wait);wait.textContent='Upload failed — please try again.'}
  revealCopy(wait);
  finishChips(upChip);saveNotice('assistant',wait.textContent);
  e.target.value='';scroll();
};

/* approvals */
function approvalCard(a,inline){
  const d=document.createElement('div');
  d.className=inline?'approval':'card';
  const shown={};Object.keys(a.payload||{}).forEach(k=>{
    if(k[0]!=='_')shown[k]=a.payload[k]});
  d.innerHTML='<h4>Permission needed — <span>'+esc(a.action)+'</span></h4>'+
    '<pre>'+esc(JSON.stringify(shown,null,2))+'</pre>'+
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
    const note=(approve?'Approved. ':'Denied. ')+(r.reply||'');
    addMsg(note,'agent');saveNotice('assistant',note);
  }catch(e){addMsg('Could not record that decision: '+e,'agent')}
  refresh();
}


/* secure sign-in card: appears live via the state poll; the
   password POSTs only to this localhost backend -> OS keychain */
let signinCardId=null;
function renderSigninCard(req,vaultInfo){
  const ov=$('signin-overlay');if(!ov)return;
  if(!req){if(signinCardId!==null){signinCardId=null;
    $('signin-password').value='';ov.style.display='none'}return}
  if(signinCardId===req.id)return;
  signinCardId=req.id;
  const store=(vaultInfo&&vaultInfo.store)||'OS keychain';
  $('signin-title').textContent='Sign in to '+req.site;
  $('signin-desc').textContent='Rohost reached the '+req.site+
    ' sign-in page and needs your credentials to continue. '+
    'The page is live in the Browser panel.';
  $('signin-note').textContent='Saved in '+store+
    ' on this machine only — never in chat, files, or logs.';
  $('signin-error').style.display='none';
  $('signin-username').value='';$('signin-password').value='';
  ov.style.display='flex';
  if(typeof setBrowserPanel==='function')setBrowserPanel(true);
  $('signin-username').focus();
}
async function submitSignin(){
  if(signinCardId===null)return;
  const username=$('signin-username').value.trim();
  const pw=$('signin-password');const password=pw.value;pw.value='';
  try{
    const r=await(await fetch('/api/signin',{method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({id:signinCardId,username,password})})).json();
    if(r.error){const e=$('signin-error');e.textContent=r.error;
      e.style.display='';return}
    signinCardId=null;$('signin-overlay').style.display='none';
    addMsg(r.note||'Signing in…','agent');
  }catch(e){const el=$('signin-error');
    el.textContent='Could not reach Rohost: '+e;el.style.display=''}
  refresh();
}
$('signin-submit').onclick=submitSignin;
$('signin-password').addEventListener('keydown',e=>{
  if(e.key==='Enter')submitSignin()});
$('signin-cancel').onclick=async()=>{
  if(signinCardId===null)return;
  $('signin-password').value='';
  try{await fetch('/api/signin',{method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({id:signinCardId,cancel:true})})}catch(e){}
  signinCardId=null;$('signin-overlay').style.display='none';refresh();
};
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
  badge('b-approvals',s.approvals.length+(s.signin_requests||[]).length);
  setApprovalWaiting(s.approvals.length+(s.signin_requests||[]).length);
  renderSigninCard((s.signin_requests||[])[0]||null,s.vault);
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
    hideWelcome();addActivityChip('Waiting for your approval');
    thread.appendChild(approvalCard(a,true));scroll();
  });
}
/* appearance presets + theme toggle, persisted */
const PRESET_THEME={'neutral-dark':'dark','midnight':'dark',
  'warm-light':'light','clean-light':'light'};
function currentPreset(){
  return document.documentElement.dataset.preset||'auto'}
function applyPreset(name){
  const root=document.documentElement;
  if(name==='auto'||!PRESET_THEME[name]){
    name='auto';delete root.dataset.preset;delete root.dataset.theme;
    try{localStorage.setItem('rohost-preset','auto');
      localStorage.removeItem('rohost-theme')}catch(e){}
  }else{
    root.dataset.preset=name;root.dataset.theme=PRESET_THEME[name];
    try{localStorage.setItem('rohost-preset',name);
      localStorage.setItem('rohost-theme',PRESET_THEME[name])}catch(e){}
  }
  document.querySelectorAll('[data-preset-option]').forEach(b=>
    b.setAttribute('aria-pressed',
      b.dataset.presetOption===name?'true':'false'));
}
document.querySelectorAll('[data-preset-option]').forEach(b=>
  b.onclick=()=>applyPreset(b.dataset.presetOption));
try{applyPreset(currentPreset())}catch(e){console.error(e)}
$('theme').onclick=()=>{
  const cur=document.documentElement.dataset.theme||
    (matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light');
  applyPreset(cur==='dark'?'warm-light':'neutral-dark');
};
/* new chat: start a fresh saved conversation */
$('new-chat').onclick=newChat;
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
/* Copilot link status: sidebar + header pill, kept in sync with Settings */
let loginTimer=null;
function renderCopilotPill(state,text,btnLabel,title){
  [['copilot-pill-dot','copilot-pill-text','copilot-pill-link','copilot-pill'],
   ['copilot-pill-header-dot','copilot-pill-header-text',
    'copilot-pill-header-link','copilot-pill-header']].forEach(ids=>{
    const dot=$(ids[0]),label=$(ids[1]),btn=$(ids[2]),pill=$(ids[3]);
    if(!dot||!label)return;
    dot.className='dot '+(state==='linked'?'':state==='not_linked'?'warn':
      state==='checking'?'checking':'off');
    label.textContent=text;
    if(pill)pill.title=title||'';
    if(btn){btn.style.display=btnLabel?'':'none';
      if(btnLabel)btn.textContent=btnLabel;}
  });
}
async function copilotStatus(){
  try{const s=await(await fetch('/api/copilot')).json();
    if(s.state==='linked'||s.linked){
      renderCopilotPill('linked','Copilot linked',null,
        'Copilot is linked on this machine');
      $('copilot-status').innerHTML='<span class="dot"></span>'+
        esc(s.hint||'Copilot linked.');
    }else if(s.installed){
      renderCopilotPill('not_linked','Copilot not linked','Link',
        'Copilot is installed but not linked yet');
      $('copilot-status').innerHTML='<span class="dot warn"></span>'+
        esc(s.hint||'Copilot is installed but not linked yet.')+
        ' Use the button below to link it.';
    }else{
      renderCopilotPill('not_installed','Copilot not installed','Install',
        'Install first: npm install -g @github/copilot');
      $('copilot-status').innerHTML='<span class="dot off"></span>'+
        esc(s.hint||'Copilot CLI is not installed yet.');
    }
    $('copilot-install').style.display=s.installed?'none':'block';
    $('copilot-link').disabled=!s.installed;
    $('copilot-link').textContent=s.linked?'Re-link Copilot':'Link Copilot';
  }catch(e){
    renderCopilotPill('unknown','Copilot status unknown','Link',
      'Could not check Copilot status');
    $('copilot-status').textContent='Could not check Copilot status: '+e;
  }
}
async function pollLogin(){
  try{const s=await(await fetch('/api/copilot/login')).json();
    const out=$('copilot-output');
    out.style.display='block';
    out.textContent=s.output.join('\\n')||'Starting sign-in…';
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
try{copilotStatus()}catch(e){console.error(e)}
setInterval(()=>{try{copilotStatus()}catch(e){}},15000);
/* settings: working folder */
async function loadSettings(){
  try{const s=await(await fetch('/api/settings')).json();
    $('home-current').textContent=s.home;
    $('home-path').value=s.home;
    const known=['auto','default','claude-haiku-4.5'];
    if(known.includes(s.model)){$('model-select').value=s.model;
      $('model-custom').value='';}
    else{$('model-select').value='auto';
      $('model-custom').value=s.model||'';}
    if(s.effort)$('effort-select').value=s.effort;
    const pl=$('persona-list'),sl=$('skills-list');
    if(pl)pl.innerHTML=(s.persona||[]).map(p=>
      '<div class="skill-row"><span class="skill-name">'+esc(p.file)+
      '</span><span class="skill-desc">'+esc(p.description)+
      '<span class="skill-path">'+esc(p.path)+'</span></span></div>'
      ).join('')||'<div class="d">No persona files yet.</div>';
    if(sl)sl.innerHTML=(s.skills||[]).map(k=>
      '<div class="skill-row"><span class="skill-name">'+esc(k.name)+
      '</span><span class="skill-desc">'+esc(k.description)+
      '</span></div>').join('')||'<div class="d">No skills found.</div>';
    const fl=$('folders-list');
    if(fl){fl.innerHTML=(s.approved_folders||[]).map(f=>
      '<div class="skill-row"><span class="skill-name">'+esc(f)+
      '</span><span class="skill-desc"><button class="btn deny" '+
      'data-folder-revoke="'+esc(f)+'" style="color:var(--text)">'+
      'Revoke</button></span></div>').join('')||
      '<div class="d">No approved folders yet.</div>';
      fl.querySelectorAll('[data-folder-revoke]').forEach(b=>{
        b.onclick=async()=>{try{await fetch('/api/folders/revoke',
          {method:'POST',headers:{'Content-Type':'application/json'},
           body:JSON.stringify({path:b.dataset.folderRevoke})})}catch(e){}
          loadSettings()};});}
    const sg=$('signins-list');
    if(sg){const v=s.vault||{};
      $('signins-note').textContent=v.available?
        'Passwords live only in '+(v.store||'your OS keychain')+
        ' — never in Rohost files, chat, or logs.':
        'No '+(v.store||'OS keychain')+' available, so Rohost will '+
        'not store passwords. Run pip install -e . and restart.';
      sg.innerHTML=(s.signins||[]).map(r=>
        '<div class="skill-row"><span class="skill-name">'+esc(r.site)+
        '</span><span class="skill-desc">Username: '+esc(r.username)+
        ' <button class="btn deny" data-signin-del="'+esc(r.site)+
        '" style="color:var(--text)">Delete</button></span></div>'
        ).join('')||'<div class="d">No saved sign-ins yet.</div>';
      sg.querySelectorAll('[data-signin-del]').forEach(b=>{
        b.onclick=async()=>{try{await fetch('/api/signins/delete',
          {method:'POST',headers:{'Content-Type':'application/json'},
           body:JSON.stringify({site:b.dataset.signinDel})})}catch(e){}
          loadSettings()};});}
  }catch(e){$('home-current').textContent='Could not load settings: '+e}
}
$('model-save').onclick=async()=>{
  const model=$('model-custom').value.trim()||$('model-select').value;
  $('model-save').disabled=true;
  try{const r=await(await fetch('/api/settings/model',{method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({model,effort:$('effort-select').value})})).json();
    $('model-note').textContent=r.error?('Could not save: '+r.error):
      ('Saved — model '+r.model+', effort '+r.effort+
       '. Used from your next message.');
  }catch(e){$('model-note').textContent='Could not save: '+e}
  $('model-save').disabled=false;
};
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
try{loadSettings()}catch(e){console.error(e)}
/* live browser panel: screenshot/state every 1s while active
   (backend captures a fresh frame each second), slower when idle.
   Auto-opens when browsing starts; when the task is done the
   browser tab is closed and the panel collapses. */
let browserOpen=false,browserTimer=null,shotUrl=null,browserSeen=null;
let browserClosedFor=null,browserWasActive=false,browserTakeover=false;
async function closeBrowserAfterTask(){
  if(!browserUsedInTask&&!browserWasActive)return;
  browserUsedInTask=false;
  if(browserTakeover)return;  /* user is driving; never yank it away */
  setTimeout(async()=>{  /* final page visible briefly, then closes */
    if(browserTakeover||workingCount>0)return;
    try{await fetch('/api/browser/close',{method:'POST',
      headers:{'Content-Type':'application/json'},body:'{}'})}catch(e){}
    setBrowserPanel(false);browserState();
  },800);
}
function renderBrowser(s){
  const live=s.active||s.takeover;
  browserTakeover=!!s.takeover;
  $('browser-dot').className='dot '+(live?'':'off');
  $('bp-dot').className='dot '+(live?'':'off');
  $('bp-title').textContent=s.takeover?'You have taken over':
    (s.title||(s.active?'Browser open':'No page open yet'));
  $('bp-url').textContent=s.url||
    "Rohost's browser will appear here when it acts on the web.";
  $('bp-takeover').style.display=s.takeover?'none':'';
  $('bp-handback').style.display=s.takeover?'':'none';
  $('bp-takeover').disabled=!s.installed;
  if(!s.installed){
    $('bp-placeholder').style.display='block';
    $('bp-img').style.display='none';
    $('bp-placeholder').innerHTML='Browser actions need Playwright.<br>'+
      'Install it on this machine, then restart Rohost:'+
      '<pre style="text-align:left;margin-top:12px">'+
      esc(s.install_hint||"pip install -e .")+'</pre>';
    $('bp-note').textContent='Once installed, Rohost can open pages here '+
      'and you can watch or take over.';
  }else if(s.error){
    $('bp-note').textContent=s.error;
  }else{
    $('bp-note').textContent=s.takeover
      ? 'You are driving. Rohost browser actions are paused until you hand back.'
      : 'Take over opens the same browser in a window on this machine so '+
        'you can act yourself. Rohost pauses until you hand it back.';
  }
  const acts=s.actions||[];
  const sig=acts.length?JSON.stringify(acts[acts.length-1]):'';
  if(browserSeen===null)browserSeen=sig;
  else if(sig&&sig!==browserSeen){browserSeen=sig;
    const a=acts[acts.length-1];
    addActivityChip(a.action+' '+(a.detail||''),true);
    /* browser activity started: show the live panel */
    if(live&&!browserOpen&&browserClosedFor!==sig)setBrowserPanel(true);}
  if(live&&!browserWasActive&&!browserOpen&&browserClosedFor===null)
    setBrowserPanel(true);
  /* task done / browser closed: panel collapses on its own */
  if(!live&&browserWasActive&&browserOpen){
    setBrowserPanel(false);
    $('bp-img').style.display='none';
    $('bp-placeholder').style.display='block';
  }
  browserWasActive=live;
  const rows=acts.slice().reverse();
  $('bp-entries').innerHTML=rows.length?rows.map(a=>
    '<div class="bp-entry"><time>'+esc(a.time)+'</time>'+
    '<span class="what">'+esc(a.action)+'</span>'+
    '<span class="detail">'+esc(a.detail)+'</span></div>').join('')
    :'<div class="bp-entry"><span class="detail">'+
     'No browser actions yet.</span></div>';
}
async function browserState(){
  try{renderBrowser(await(await fetch('/api/browser/state')).json())}
  catch(e){}
}
async function browserShot(){
  if(!browserOpen)return;
  try{
    const r=await fetch('/api/browser/screenshot');
    if(r.status===204||!r.ok)return;
    const blob=await r.blob();
    if(shotUrl)URL.revokeObjectURL(shotUrl);
    shotUrl=URL.createObjectURL(blob);
    $('bp-img').src=shotUrl;$('bp-img').style.display='block';
    $('bp-placeholder').style.display='none';
  }catch(e){}
}
function setBrowserPanel(open){
  browserOpen=open;
  $('browser-panel').classList.toggle('open',open);
  $('browser-toggle').setAttribute('aria-expanded',open?'true':'false');
  if(browserTimer){clearInterval(browserTimer);browserTimer=null}
  if(open){browserState();browserShot();
    /* live: fresh frame + state every 1s while panel is open */
    browserTimer=setInterval(()=>{browserState();browserShot()},1000)}
}
$('browser-toggle').onclick=()=>setBrowserPanel(!browserOpen);
$('browser-close').onclick=()=>{browserClosedFor=browserSeen;setBrowserPanel(false)};
async function setTakeover(on){
  $('bp-takeover').disabled=true;$('bp-handback').disabled=true;
  $('bp-note').textContent=on?'Opening the browser window for you…'
    :'Handing the browser back to Rohost…';
  try{renderBrowser(await(await fetch('/api/browser/takeover',
    {method:'POST',headers:{'Content-Type':'application/json'},
     body:JSON.stringify({on})})).json())}
  catch(e){$('bp-note').textContent='Could not change takeover: '+e}
  $('bp-takeover').disabled=false;$('bp-handback').disabled=false;
  browserState();browserShot();
}
$('bp-takeover').onclick=()=>setTakeover(true);
$('bp-handback').onclick=()=>setTakeover(false);
try{browserState()}catch(e){console.error(e)}
/* closed panel: poll state 1s so browsing auto-opens promptly */
setInterval(()=>{if(!browserOpen)browserState()},1000);
/* sleek tooltips: native title -> custom pill tooltip on chrome */
try{document.querySelectorAll(
  '#sidebar [title],header [title],.composer [title],'+
  '#browser-panel [title]').forEach(el=>{
    el.dataset.tip=el.title;el.removeAttribute('title')});
}catch(e){console.error(e)}
try{refresh();refreshFiles();loadChats(true)}catch(e){console.error(e)}
setInterval(()=>{refresh()},4000);
setInterval(()=>{refreshFiles()},15000);q.focus();
</script></body></html>"""


def render_page() -> str:
    """The UI page with the build stamp filled in (footer + About)."""
    return PAGE.replace("__ROHOST_BUILD__", version_stamp())


_login = {"running": False, "output": []}
_login_lock = threading.Lock()


_last_copilot_state: str | None = None
_gh_auth_cache: tuple[float, bool] = (0.0, False)


def _copilot_config_account() -> str | None:
    """Account recorded by a completed Copilot sign-in, if any.

    Copilot keeps its token in the OS keychain (or, without a keychain,
    plaintext in the same file), but records who signed in as
    ``loggedInUsers`` / ``lastLoggedInUser`` in
    ``$COPILOT_HOME/config.json`` (default ``~/.copilot/config.json``,
    JSON with ``//`` comments). Only the account name is read here —
    never any token value.
    """
    home = os.environ.get("COPILOT_HOME")
    config = (Path(home).expanduser() if home
              else Path.home() / ".copilot") / "config.json"
    try:
        raw = config.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    # Strip // and /* */ comments outside strings so json can parse it.
    stripped = re.sub(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/',
                      lambda m: m.group(0) if m.group(0).startswith('"')
                      else "", raw, flags=re.S)
    try:
        data = json.loads(stripped)
    except ValueError:
        data = None
    if isinstance(data, dict):
        last = data.get("lastLoggedInUser") or data.get("last_logged_in_user")
        if isinstance(last, dict) and last.get("login"):
            return str(last["login"])
        users = data.get("loggedInUsers") or data.get("logged_in_users")
        if isinstance(users, list):
            for user in users:
                if isinstance(user, dict) and user.get("login"):
                    return str(user["login"])
            if users:
                return ""
        # Plaintext-token fallback (no keychain): a token field present
        # means a sign-in completed; its value is never read out.
        if any(isinstance(data.get(k), str) and data[k]
               for k in ("token", "oauthToken", "accessToken")):
            return ""
        return None
    # Unparseable config: fall back to looking for the sign-in record.
    match = re.search(r'"loggedInUsers"\s*:\s*\[\s*\{[^}]*?"login"\s*:\s*'
                      r'"([^"]+)"', raw, re.S)
    return match.group(1) if match else None


def _gh_auth_linked() -> bool:
    """Copilot falls back to a `gh` sign-in; check it (cached 60s).

    Only the exit code is used — output is captured and discarded, so
    no token ever reaches a log or the UI.
    """
    global _gh_auth_cache
    now = time.monotonic()
    if now - _gh_auth_cache[0] < 60:
        return _gh_auth_cache[1]
    linked = False
    if shutil.which("gh"):
        try:
            linked = subprocess.run(
                ["gh", "auth", "status"], capture_output=True,
                timeout=3).returncode == 0
        except Exception:  # noqa: BLE001 — a failed probe means "unknown"
            linked = False
    _gh_auth_cache = (now, linked)
    return linked


def copilot_status() -> dict:
    """Is Copilot installed, and is the link up?

    Linked means one of the sign-ins Copilot itself would use is
    present: a token environment variable, a completed `copilot login`
    recorded in its config, or a `gh` sign-in it falls back to. This
    cannot prove the token is still valid or licensed — only a real
    Copilot run proves that.
    """
    global _last_copilot_state
    installed = shutil.which("copilot") is not None
    linked, account, source = False, None, None
    if installed:
        if any(os.environ.get(name) for name in
               ("COPILOT_GITHUB_TOKEN", "GH_TOKEN", "GITHUB_TOKEN")):
            linked, source = True, "token environment variable"
        else:
            account = _copilot_config_account()
            if account is not None:
                linked, source = True, "copilot login"
            elif _gh_auth_linked():
                linked, source = True, "gh sign-in"
    state = ("linked" if linked else
             "not_linked" if installed else "not_installed")
    if state != _last_copilot_state:
        detail = {"linked": "Copilot linked"
                  + (f" as {account}" if account else "")
                  + (f" ({source})" if source else ""),
                  "not_linked": "Copilot installed but not linked",
                  "not_installed": "Copilot not installed"}[state]
        log("copilot", "status: " + detail)
        _last_copilot_state = state
    if linked:
        hint = "Copilot linked" + (f" as {account}" if account else "") + "."
    elif installed:
        hint = "Copilot CLI found on this machine, but not linked yet."
    else:
        hint = "Copilot CLI is not installed yet."
    return {"installed": installed, "linked": linked, "state": state,
            "account": account or None, "source": source, "hint": hint}


def start_copilot_login() -> dict:
    with _login_lock:
        return _start_copilot_login()


def _start_copilot_login() -> dict:
    if _login["running"]:
        log("copilot", "link already in progress")
        return {"running": True, "output": _login["output"]}
    if not shutil.which("copilot"):
        log("copilot", "link requested but Copilot CLI not installed")
        return {"running": False,
                "output": ["Copilot CLI not installed. Install it first: "
                           "npm install -g @github/copilot"]}
    _login.update(running=True, output=[])
    log("copilot", "link started — waiting for approval on GitHub")

    def run():
        try:
            proc = subprocess.Popen(["copilot", "login"],
                                    stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True,
                                    encoding="utf-8", errors="replace")
            import time as _t
            deadline = _t.monotonic() + 900
            for line in proc.stdout:
                _login["output"] = (_login["output"] + [line.rstrip()])[-200:]
                if _t.monotonic() > deadline:
                    proc.kill()
                    _login["output"].append(
                        "Login timed out after 15 minutes — try again.")
                    break
            proc.wait()
            _login["output"].append(
                "Done." if proc.returncode == 0 else
                f"Login exited with code {proc.returncode}.")
            log("copilot", f"link finished (exit {proc.returncode})")
        except Exception as e:  # noqa: BLE001
            _login["output"].append(f"Could not start login: {e}")
            log("copilot", f"link error: {e}")
        finally:
            _login["running"] = False

    threading.Thread(target=run, daemon=True).start()
    return {"running": True, "output": _login["output"]}


def _browser_readiness() -> dict:
    try:
        from .browser import readiness
        return readiness()
    except Exception as e:  # noqa: BLE001
        return {"playwright": False, "chromium": False, "ready": False,
                "detail": f"browser check failed: {e}",
                "fix": ["playwright install chromium"], "hint": None}


def _saved_signins() -> list:
    try:
        from .signins import saved_signins
        return saved_signins()
    except Exception:  # noqa: BLE001
        return []


def _vault_info() -> dict:
    try:
        from .signins import vault_info
        return vault_info()
    except Exception:  # noqa: BLE001
        return {"available": False, "store": "OS keychain"}


def _approved_folders() -> list:
    try:
        from .folders import approved_folders
        return approved_folders()
    except Exception:  # noqa: BLE001
        return []


def settings_payload() -> dict:
    from .config import get
    from .layout import init_layout
    from .skills import builtin_skills, persona_files
    from .store import home
    init_layout()  # seed persona files so the paths below exist
    return {"home": str(home()),
            "version": build_info(),
            "skills": builtin_skills(),
            "persona": persona_files(),
            "daily_run_cap": get("daily_run_cap", "50"),
            "quiet_hours": get("quiet_hours", "22-7"),
            "role": get("role", ""),
            "model": copilot.model_setting(),
            "effort": copilot.effort_setting(),
            "browser": _browser_readiness(),
            "signins": _saved_signins(),
            "approved_folders": _approved_folders(),
            "vault": _vault_info()}


def set_model_settings(model: str, effort: str) -> dict:
    """Persist the Speed settings (model + reasoning effort)."""
    from .config import set_value
    model = (model or "").strip()[:80]
    effort = (effort or "").strip().lower()
    if effort and effort != "default" and effort not in copilot.EFFORTS:
        return {"error": f"effort must be one of {', '.join(copilot.EFFORTS)}"}
    set_value("model", model or "default")
    set_value("effort", effort or "default")
    log("settings", f"model={model or 'default'} "
                    f"effort={effort or 'default'}")
    return {"model": copilot.model_setting(),
            "effort": copilot.effort_setting()}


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
        log("settings", f"working folder change failed: {e}")
        return {"error": str(e)}
    set_value("home", str(target))
    log("settings", f"working folder set to {target}")
    return {"home": str(target),
            "note": "Restart the app to fully switch to the new working "
                    "folder. Existing data was not moved."}


def state_payload(store: Store) -> dict:
    # Pending credential cards ride the same poll as approvals, so
    # the secure sign-in card appears live during a run. Rows carry
    # site/url/title only — never a username or password.
    return {"goals": store.goal_list(), "schedules": store.schedule_list(),
            "memories": store.recall(limit=20),
            "approvals": store.approval_list(),
            "signin_requests": store.signin_request_list(),
            "vault": _vault_info(),
            "notifications": store.notification_list(10)}


CLEAN_ERROR = ("Something went wrong while Copilot was working on that. "
               "Your message was saved — please try again. If it keeps "
               "happening, check Settings: is Copilot linked?")



def _folder_approval_events(store: Store, text: str):
    """Approval cards for folders mentioned in the request.

    Copilot headless cannot answer its own directory-permission
    prompt, so a mentioned folder (e.g. D:\\test) is approved here
    first, remembered, and passed via --add-dir. Yields activity
    events; returns (add_dirs, denied_paths) via StopIteration value
    — callers use `yield from`.
    """
    from .folders import (approve_folder, default_add_dirs,
                          unapproved_paths)
    denied = []
    for path in unapproved_paths(text):
        aid = store.approval_add(
            f"Allow Rohost to read and write files in {path}?",
            {"kind": "folder_access", "path": path,
             "description": ("Rohost will work in this folder and "
                             "remember your approval. Revoke any "
                             "time in Settings → Approved folders."),
             "_waiting": True})
        try:
            from .notify import notify
            notify(store, "Rohost needs your permission",
                   f"Approve folder access in the Rohost UI: {path}")
        except Exception:  # noqa: BLE001 — card exists even if ping fails
            pass
        yield {"type": "activity",
               "text": f"Waiting for your approval to access {path}"}
        try:
            wait = max(1.0, float(os.environ.get(
                "ROHOST_APPROVAL_TIMEOUT", "600")))
        except ValueError:
            wait = 600.0
        deadline = time.monotonic() + wait
        decision = None
        while time.monotonic() < deadline:
            status = store.approval_status(aid)
            if status in ("approved", "denied"):
                decision = status
                break
            if status is None:
                break
            time.sleep(0.5)
        if decision == "approved":
            store.approval_claim(aid)
            approve_folder(path)
            store.approval_finish(aid, ok=True)
            yield {"type": "activity",
                   "text": f"Folder approved: {path}"}
        else:
            if decision is None:
                store.approval_expire(aid)
            denied.append(path)
            yield {"type": "activity",
                   "text": f"Folder access not approved: {path}"}
    return default_add_dirs(), denied

def _permission_card(store: Store, event: dict) -> str | None:
    """Turn a mid-run permission denial into an approval card.

    Copilot already denied that one call headlessly; approving the
    card remembers the folder/tool so the next run is pre-approved
    instead of spamming "permission denied / interactive mode".
    Returns an activity line, or None if nothing needs approving
    (already approved, or a card for it is already pending)."""
    path = (event.get("path") or "").strip()
    rule = (event.get("rule") or "").strip()
    pending = store.approval_list()
    if path:
        from .folders import is_approved
        if is_approved(path):
            return None
        if any((a.get("payload") or {}).get("kind") == "folder_access"
               and (a.get("payload") or {}).get("path") == path
               for a in pending):
            return None
        store.approval_add(
            f"Allow Rohost to read and write files in {path}?",
            {"kind": "folder_access", "path": path,
             "description": ("Copilot was denied this folder during "
                             "the run. Approve and Rohost remembers "
                             "it for future runs. Revoke any time in "
                             "Settings → Approved folders.")})
        what = path
    elif rule:
        if rule in copilot.DEFAULT_ALLOW \
                or rule in copilot.approved_tool_rules():
            return None
        if any((a.get("payload") or {}).get("kind") == "tool_access"
               and (a.get("payload") or {}).get("rule") == rule
               for a in pending):
            return None
        store.approval_add(
            f"Allow Rohost to use {rule} without asking?",
            {"kind": "tool_access", "rule": rule,
             "description": ("Copilot was denied this during the "
                             "run. Approve and future runs are "
                             "pre-approved for it.")})
        what = rule
    else:
        return None
    try:
        from .notify import notify
        notify(store, "Rohost needs your permission",
               f"Approve in the Rohost UI: {what}")
    except Exception:  # noqa: BLE001 — card exists even if ping fails
        pass
    return f"Approval card shown for: {what}"


def _recent_context(store: Store, conversation_id, text: str) -> list:
    """Recent turns before the current message, for classification.

    The current user message is already saved when generation
    starts, so drop that trailing copy: a follow-up like "any
    comment on that?" must be judged against the Bitbucket turn
    before it, not against itself."""
    if conversation_id is None:
        return []
    try:
        chat = store.conversation_get(conversation_id) or {}
    except Exception:  # noqa: BLE001 — context is an aid, not a gate
        return []
    messages = list(chat.get("messages") or [])
    if messages and messages[-1].get("role") == "user" \
            and messages[-1].get("text") == text:
        messages.pop()
    return messages[-6:]


def _reply_events(store: Store, text: str, conversation_id=None):
    """Yield activity/chunk events, ending with a done event whose text
    is the authoritative full reply. Never raises: errors become the
    reply, so they are shown and saved like any other answer."""
    log("chat", f'ask received: "{snippet(text)}" ({len(text or "")} chars)')
    started = time.monotonic()
    # Pin/resume this chat's one Copilot session up front, so even a
    # fast-path first message belongs to the same session every later
    # message in the chat will use.
    session_id = store.conversation_session(conversation_id) \
        if conversation_id is not None else None
    if conversation_id is not None:
        log("chat", f"conversation #{conversation_id} -> Copilot "
                    f"session {copilot.session_short(session_id)}")
    fast = quick_reply(text)
    if fast is not None:
        log("chat", f"fast-path reply in "
                    f"{(time.monotonic()-started)*1000:.0f}ms (no Copilot run)")
        yield {"type": "chunk", "text": fast}
        yield {"type": "done", "code": 0, "text": fast}
        return
    if brain() != "local" and not copilot.copilot_available():
        log("chat", "no reply — Copilot not linked yet")
        reply = ("Hi! I'm Rohost, but my brain isn't linked yet. "
                 "Open Settings and click \"Link Copilot\" "
                 "(install first with: npm install -g @github/copilot), "
                 "approve on GitHub, then ask me again.")
        yield {"type": "activity", "text": "Copilot is not linked yet"}
        yield {"type": "chunk", "text": reply}
        yield {"type": "done", "code": 127, "text": reply}
        return
    context = _recent_context(store, conversation_id, text)
    simple = copilot.is_simple_chat(text, context)
    # Simple chat: no memory/goal dump, no agent/MCP load (handled in
    # copilot.build_command) — just the resumed session + the message.
    memories, goals = ([], []) if simple else \
        (store.recall(limit=12), store.goal_list())
    run_text, add_dirs = text, None
    if not simple and brain() != "local":
        add_dirs, denied = yield from _folder_approval_events(store, text)
        if denied:
            run_text = (text + "\n\n[Folder access was not approved "
                        "for: " + ", ".join(denied) + ". Do not try to "
                        "access those folders; explain that Rohost "
                        "needs the user's folder approval in the UI.]")
    try:
        if brain() == "local":
            yield {"type": "activity", "text": "Starting local model…"}
            code, out = run_local(text, memories, goals)
            if out:
                yield {"type": "chunk", "text": out}
            yield {"type": "done", "code": code, "text": out}
            return
        done = None
        partial: list[str] = []
        try:
            for event in copilot.run_stream(run_text, memories, goals,
                                            session_id=session_id,
                                            add_dirs=add_dirs,
                                            context=context):
                if event["type"] == "done":
                    done = event
                    if conversation_id is not None and \
                            event.get("session_id"):
                        store.conversation_set_session(
                            conversation_id, event["session_id"])
                elif event["type"] == "permission":
                    # Denied mid-run: surface an approval card in
                    # chat (polled live) instead of raw spam.
                    card = _permission_card(store, event)
                    if card:
                        yield {"type": "activity", "text": card}
                else:
                    if event["type"] == "chunk":
                        partial.append(event["text"])
                    yield event
        except subprocess.TimeoutExpired:
            raise
        except Exception as e:  # noqa: BLE001
            if partial:
                # Reply already typing: keep it, note the interruption
                # cleanly instead of replacing it with a raw error.
                log("chat", f"stream interrupted after "
                            f"{len(''.join(partial))} chars: {e}")
                out = ("".join(partial).rstrip() +
                       "\n\n[The reply was interrupted — please ask "
                       "again if it looks incomplete.]")
                yield {"type": "done", "code": 1, "text": out}
                return
            # Streaming failed before any reply text (e.g. the old
            # Windows pipe crash): fall back to a plain non-stream run
            # rather than showing the raw error.
            log("chat", f"stream failed before any chunk ({e}); "
                        f"falling back to non-stream run")
            yield {"type": "activity",
                   "text": "Streaming unavailable — retrying…"}
            code, out = copilot.run(run_text, memories, goals,
                                    session_id=session_id,
                                    add_dirs=add_dirs,
                                    context=context)
            if out:
                yield {"type": "chunk", "text": out}
            done = {"code": code, "text": out}
        code, out = (done or {}).get("code", 1), (done or {}).get("text", "")
    except subprocess.TimeoutExpired:
        log("chat", "ask timed out")
        reply = ("That took too long and timed out. Copilot may not be "
                 "linked yet — open Settings and use "
                 "\"Link Copilot\", then try again.")
        yield {"type": "chunk", "text": reply}
        yield {"type": "done", "code": 124, "text": reply}
        return
    except Exception as e:  # noqa: BLE001
        log("chat", f"ask error: {e}")
        yield {"type": "chunk", "text": CLEAN_ERROR}
        yield {"type": "done", "code": 1, "text": CLEAN_ERROR}
        return
    if not (out or "").strip():
        log("chat", f"empty reply (exit {code})")
        reply = ("Copilot returned an empty reply (exit "
                 f"{code}). It may not be linked yet — open Settings and "
                 "use \"Link Copilot\", then try again.")
        yield {"type": "chunk", "text": reply}
        yield {"type": "done", "code": code, "text": reply}
        return
    log("chat", f"reply sent ({len(out)} chars) in "
                f"{time.monotonic()-started:.1f}s total")
    yield {"type": "done", "code": code, "text": out}


def _reply_for(store: Store, text: str) -> str:
    """Generate one reply (fast-path, local brain, or Copilot)."""
    reply = ""
    for event in _reply_events(store, text):
        if event["type"] == "done":
            reply = event["text"]
    return reply


def chat_ask_stream(store: Store, text: str, conversation_id=None):
    """Stream one exchange, persisting both sides of it.

    The user message is saved before generating, so it survives even if
    Copilot times out or errors; the assistant's final full reply —
    fast-path, streamed, or an error message — is saved at the end.
    An unknown/missing conversation_id starts a fresh saved conversation.
    Events: start, activity, chunk, done (with reply + conversation_id).
    """
    text = "" if text is None else str(text)
    chat = store.conversation_get(conversation_id) \
        if conversation_id is not None else None
    if chat is None:
        chat = store.conversation_create()
    cid = chat["id"]
    store.conversation_add_message(cid, "user", text)
    yield {"type": "start", "conversation_id": cid}
    reply = ""
    try:
        for event in _reply_events(store, text, cid):
            if event["type"] == "done":
                reply = event["text"]
            else:
                yield event
    except Exception as e:  # noqa: BLE001 — errors are saved too
        log("chat", f"ask error: {e}")
        reply = CLEAN_ERROR
        yield {"type": "chunk", "text": reply}
    store.conversation_add_message(cid, "assistant", reply)
    saved = store.conversation_get(cid) or {}
    yield {"type": "done", "reply": reply, "conversation_id": cid,
           "chat": {k: saved.get(k) for k in
                    ("id", "title", "created", "updated", "message_count")}}


def chat_ask(store: Store, text: str,
             conversation_id=None) -> tuple[str, int]:
    reply, cid = "", None
    for event in chat_ask_stream(store, text, conversation_id):
        if event["type"] == "done":
            reply, cid = event["reply"], event["conversation_id"]
    return reply, cid


def ask(store: Store, text: str, conversation_id=None) -> str:
    reply, _cid = chat_ask(store, text, conversation_id)
    return reply


def probe_existing_server(host: str, port: int,
                          timeout: float = 0.8) -> dict | None:
    """What is already listening on host:port, if anything.

    Returns None when nothing answers (port free), a build-info dict
    (``app == "rohost"``) for a Rohost server — including older builds
    with no /api/version, recognised by their page title — or
    ``{"app": "other"}`` when some other program holds the port.
    """
    def get(path: str) -> tuple[int, str]:
        conn = http.client.HTTPConnection(host, port, timeout=timeout)
        try:
            conn.request("GET", path,
                         headers={"User-Agent": "rohost-probe"})
            resp = conn.getresponse()
            body = resp.read(65536).decode("utf-8", "replace")
            return resp.status, body
        finally:
            conn.close()

    try:
        status, body = get("/api/version")
    except OSError:
        return None  # connection refused / unreachable: port is free
    if status == 200:
        try:
            data = json.loads(body)
        except ValueError:
            data = None
        if isinstance(data, dict) and data.get("app") == "rohost":
            return {**data, "legacy": False}
    # Something is listening but it is not a current Rohost build.
    # Older Rohost builds serve the page for every path, so check it.
    try:
        _status, body = get("/")
    except OSError:
        return {"app": "other", "stamp": None}
    if "<title>Rohost" in body:
        return {"app": "rohost", "legacy": True,
                "stamp": "older build (no version stamp)"}
    return {"app": "other", "stamp": None}


def serve_ui(host: str = "127.0.0.1", port: int = 8765) -> int:
    url = f"http://{host}:{port}"
    existing = probe_existing_server(host, port)
    if existing is not None and existing.get("app") == "rohost":
        # The classic stale-UI trap: an old `rohost ui` in another
        # terminal still owns the port, so the browser keeps showing
        # old code no matter how often the user pulls/reinstalls.
        log("server", f"WARNING: Rohost is already running at {url} "
                      f"({existing.get('stamp') or 'unknown build'}) — "
                      "probably an older `rohost ui` still open in "
                      "another terminal.")
        log("server", f"This terminal's build is {version_stamp()}, "
                      "but it will NOT take over the port, so your "
                      "browser will keep showing the already-running "
                      "server.")
        log("server", "To load the new build: stop the old server "
                      "(Ctrl-C in its terminal), then run `rohost ui` "
                      f"again — or run this one elsewhere: "
                      f"`rohost ui --port {port + 1}`.")
        return 0
    if existing is not None:
        log("server", f"ERROR: port {port} is already used by another "
                      f"program (not Rohost). Close it, or run "
                      f"`rohost ui --port {port + 1}`.")
        return 1
    store = Store()
    try:
        store.expire_stale()
    except Exception:  # noqa: BLE001
        pass
    try:
        from .browser import log_readiness
        log_readiness()
    except Exception:  # noqa: BLE001 — never block startup
        pass

    class Handler(BaseHTTPRequestHandler):
        _status = 0

        def send_response(self, code, message=None):
            self._status = code
            super().send_response(code, message)

        def log_message(self, format, *args):  # noqa: A002
            # One clean line per request; query string dropped so nothing
            # sensitive in a URL ever reaches the terminal log.
            path = (self.path or "").split("?", 1)[0]
            log("http", f"{self.command} {path} -> {self._status}")

        def log_error(self, format, *args):  # noqa: A002
            log("http", "error: " + (format % args))

        def _guard(self) -> bool:
            # Localhost binding alone does not stop a visited web page
            # POSTing here (CSRF) or DNS rebinding reading replies.
            host = (self.headers.get("Host") or "").split(":")[0].lower()
            if host not in ("127.0.0.1", "localhost", "::1", "[::1]"):
                self._json({"error": "forbidden host"}, 403)
                return False
            origin = self.headers.get("Origin") or ""
            if origin:
                from urllib.parse import urlparse as _up
                oh = (_up(origin).hostname or "").lower()
                if oh not in ("127.0.0.1", "localhost", "::1"):
                    self._json({"error": "forbidden origin"}, 403)
                    return False
            return True

        def _no_cache(self):
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            # Never let the browser cache the page or API replies:
            # after an update, a cached page looks exactly like
            # "the update did nothing".
            self.send_header("Cache-Control",
                             "no-store, no-cache, must-revalidate, "
                             "max-age=0")
            self.send_header("Pragma", "no-cache")
            self.send_header("Expires", "0")

        def _send(self, body: bytes, ctype: str, status: int = 200):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self._no_cache()
            self.end_headers()
            self.wfile.write(body)

        def _json(self, payload: dict, status: int = 200):
            self._send(json.dumps(payload).encode("utf-8"),
                       "application/json; charset=utf-8", status=status)

        def _chat_route(self):
            """(conversation_id, tail) for /api/chats/<id>[/tail], else None."""
            parts = urlparse(self.path).path.strip("/").split("/")
            if len(parts) >= 3 and parts[:2] == ["api", "chats"]:
                try:
                    return int(parts[2]), parts[3:]
                except ValueError:
                    return None
            return None

        def do_GET(self):
            if not self._guard():
                return
            path = urlparse(self.path).path
            if path in ("/logo.png", "/favicon.png", "/favicon.ico"):
                name = "favicon.png" if "favicon" in path else "logo.png"
                try:
                    self._send((Path(__file__).with_name(name))
                               .read_bytes(), "image/png")
                except OSError:
                    self._send(b"", "image/png", status=404)
            elif path.startswith("/mascot/") and path.endswith(".png"):
                name = path[len("/mascot/"):-len(".png")]
                if name not in ("thinking", "browsing", "coding",
                                "success"):
                    self._send(b"", "image/png", status=404)
                else:
                    try:
                        self._send((Path(__file__).parent / "mascot"
                                    / (name + ".png")).read_bytes(),
                                   "image/png")
                    except OSError:
                        self._send(b"", "image/png", status=404)
            elif path == "/api/version":
                self._json(build_info())
            elif path == "/api/files":
                from .store import home
                files = []
                for sub in ("workspace/user", "workspace/your_files"):
                    base = home() / sub
                    if base.exists():
                        for f in sorted(base.rglob("*")):
                            if f.is_file() and not f.is_symlink():
                                try:
                                    size = f.stat().st_size
                                except OSError:
                                    continue
                                files.append({"name": f.name,
                                              "path": str(f.relative_to(home())),
                                              "size": size})
                self._send(json.dumps({"files": files[:100]}).encode("utf-8"),
                           "application/json; charset=utf-8")
            elif path == "/api/copilot":
                self._send(json.dumps(copilot_status()).encode("utf-8"),
                           "application/json; charset=utf-8")
            elif path == "/api/copilot/login":
                self._send(json.dumps({"running": _login["running"],
                                       "output": _login["output"]}).encode("utf-8"),
                           "application/json; charset=utf-8")
            elif path == "/api/settings":
                self._send(json.dumps(settings_payload()).encode("utf-8"),
                           "application/json; charset=utf-8")
            elif path == "/api/state":
                self._send(json.dumps(state_payload(store)).encode("utf-8"),
                           "application/json; charset=utf-8")
            elif path == "/api/browser/state":
                from .browser import state as browser_state
                self._send(json.dumps(browser_state()).encode("utf-8"),
                           "application/json; charset=utf-8")
            elif path == "/api/browser/screenshot":
                from .browser import screenshot_png
                png = screenshot_png()
                if png:
                    log("browser", f"screenshot served ({len(png)} bytes)")
                    self._send(png, "image/png")
                else:
                    log("browser", "screenshot requested but none "
                                   "captured yet (204)")
                    self._send(b"", "image/png", status=204)
            elif urlparse(self.path).path == "/api/chats":
                self._json({"chats": store.conversation_list()})
            elif self._chat_route() is not None:
                cid, tail = self._chat_route()
                chat = store.conversation_get(cid) if not tail else None
                if chat is None:
                    self._json({"error": "conversation not found"}, 404)
                else:
                    self._json({"chat": chat})
            elif path.startswith("/api/"):
                self._json({"error": "not found"}, 404)
            else:
                self._send(render_page().encode("utf-8"),
                           "text/html; charset=utf-8")

        def do_POST(self):
            if not self._guard():
                return
            try:
                self._post()
            except Exception as e:  # noqa: BLE001 — never drop the socket
                log("http", f"POST error: {e}")
                try:
                    self._json({"error": "Rohost could not handle that "
                                         "request. See terminal log."}, 500)
                except Exception:  # noqa: BLE001
                    pass

        def _post(self):
            if self.path.startswith("/api/upload"):
                data = {}
            else:
                try:
                    length = int(self.headers.get("Content-Length", 0))
                except ValueError:
                    length = 0
                if length < 0 or length > 2_000_000:
                    self._json({"error": "request too large"}, 413)
                    return
                try:
                    data = json.loads((self.rfile.read(length) or b"{}")
                                      .decode("utf-8", "replace"))
                except ValueError:
                    self._json({"error": "invalid JSON"}, 400)
                    return
                if not isinstance(data, dict):
                    self._json({"error": "expected a JSON object"}, 400)
                    return
            path = urlparse(self.path).path
            if path == "/api/settings/model":
                self._json(set_model_settings(data.get("model", ""),
                                              data.get("effort", "")))
            elif path == "/api/settings/home":
                self._send(json.dumps(set_home(data.get("path", ""))).encode("utf-8"),
                           "application/json; charset=utf-8")
            elif path == "/api/copilot/login":
                self._send(json.dumps(start_copilot_login()).encode("utf-8"),
                           "application/json; charset=utf-8")
            elif urlparse(self.path).path == "/api/chats":
                self._json({"chat": store.conversation_create()})
            elif (self._chat_route() is not None
                  and self._chat_route()[1] == ["messages"]):
                cid, _tail = self._chat_route()
                role = data.get("role", "assistant")
                if role not in ("user", "assistant") or not isinstance(
                        data.get("text"), str):
                    self._json({"error": "role/text invalid"}, 400)
                    return
                saved = store.conversation_add_message(
                    cid, role, data.get("text", ""))
                if saved is None:
                    self._json({"error": "conversation not found"}, 404)
                else:
                    self._json({"message": saved, "conversation_id": cid})
            elif path in ("/api/ask/stream", "/api/ask") and not str(
                    data.get("text") or "").strip():
                self._json({"error": "message is empty"}, 400)
                return
            elif path == "/api/ask/stream":
                # Server-sent events: activity + chunk events as Copilot
                # produces them, then done with the full saved reply.
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self._no_cache()
                self.send_header("X-Accel-Buffering", "no")
                self.end_headers()
                try:
                    for event in chat_ask_stream(
                            store, data.get("text", ""),
                            data.get("conversation_id")):
                        self.wfile.write(
                            ("data: " + json.dumps(event) + "\n\n").encode("utf-8"))
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    log("chat", "stream client disconnected")
            elif path == "/api/ask":
                try:
                    reply, cid = chat_ask(
                        store, data.get("text", ""),
                        data.get("conversation_id"))
                except Exception as e:  # noqa: BLE001
                    log("chat", f"ask error: {e}")
                    reply, cid = CLEAN_ERROR, None
                chat = store.conversation_get(cid) if cid else None
                self._json({"reply": reply, "conversation_id": cid,
                            "chat": ({k: chat[k] for k in
                                      ("id", "title", "created", "updated",
                                       "message_count")} if chat else None)})
            elif path == "/api/approve":
                if not isinstance(data.get("id"), int):
                    self._json({"error": "approval id required"}, 400)
                    return
                decided = store.approval_decide(data["id"], bool(data.get("approve")))
                reply = "denied"
                if decided and decided["status"] == "approved":
                    a = decided["payload"]
                    if a.get("_waiting"):
                        # A live MCP call is waiting on this decision
                        # and will execute + continue the same run.
                        reply = ("Rohost is continuing with that action "
                                 "now.")
                    elif (handled := execute_approved(
                            store, decided)) is not None:
                        reply = handled
                    elif store.approval_claim(data["id"]):
                        log("approval", f"#{data['id']} executing "
                                        f"{decided['action']}")
                        from .browser import browse
                        result = browse(
                            a["url"], action=a.get("action", "click"),
                            selector=a.get("selector", ""),
                            value=a.get("value", ""), confirm=True)
                        store.approval_finish(
                            data["id"], ok="error" not in result)
                        reply = str(result)[:2000]
                    else:
                        reply = "Already being executed."
                self._send(json.dumps({"reply": reply}).encode("utf-8"),
                           "application/json; charset=utf-8")
            elif self.path.startswith("/api/upload"):
                from .layout import init_layout
                from .store import home
                from pathlib import Path as _P
                raw = (parse_qs(urlparse(self.path).query)
                       .get("name") or ["file"])[0]
                name = _P(raw.replace("\\", "/")).name.strip() or "file"
                try:
                    length = int(self.headers.get("Content-Length", 0))
                except ValueError:
                    length = 0
                if length > 50_000_000:
                    self._json({"error": "file too large (50 MB max)"}, 413)
                    return
                blob = self.rfile.read(max(0, length))
                folder = init_layout(home()) / "workspace" / "user"
                dest = folder / name
                stem, suffix, n = dest.stem, dest.suffix, 1
                while dest.exists():
                    dest = folder / f"{stem} ({n}){suffix}"
                    n += 1
                dest.write_bytes(blob)
                name = dest.name
                log("upload", f"{name} saved ({len(blob)} bytes)")
                self._send(json.dumps({"saved": str(dest)}).encode("utf-8"),
                           "application/json; charset=utf-8")
            elif path == "/api/browser/takeover":
                from .browser import set_takeover
                on = bool(data.get("on"))
                log("browser", "takeover requested" if on
                    else "hand-back requested")
                self._send(json.dumps(set_takeover(on)).encode("utf-8"),
                           "application/json; charset=utf-8")
            elif path == "/api/browser/close":
                # Task finished: close the browser tab/page and
                # clear panel state (profile/session kept).
                from .browser import close_browser
                log("browser", "close requested (task done)")
                self._send(json.dumps(close_browser()).encode("utf-8"),
                           "application/json; charset=utf-8")
            elif path == "/api/signin":
                # Secure credential card submit. Localhost only (the
                # server binds 127.0.0.1); the password goes straight
                # into the OS keychain and is never logged or echoed.
                from .signins import cancel_signin, submit_signin
                if data.get("cancel"):
                    self._json(cancel_signin(store, data.get("id")))
                else:
                    self._json(submit_signin(
                        store, data.get("id"),
                        data.get("username", ""),
                        data.get("password", "")))
            elif path == "/api/signins/delete":
                from .signins import delete_signin, saved_signins
                site = str(data.get("site", ""))
                deleted = delete_signin(site) if site else False
                self._json({"ok": deleted, "signins": saved_signins()})
            elif path == "/api/folders/revoke":
                from .folders import revoke_folder
                folder = str(data.get("path", ""))
                folders = revoke_folder(folder) if folder else \
                    _approved_folders()
                self._json({"ok": bool(folder),
                            "approved_folders": folders})
            elif path == "/api/notifications/read":
                self._json({"ok": True,
                            "marked": store.notifications_mark_read()})
            elif path == "/api/remember":
                text = data.get("text")
                if not isinstance(text, str) or not text.strip():
                    self._json({"error": "text required"}, 400)
                    return
                store.remember(text.strip())
                log("memory", f"remembered ({len(text)} chars)")
                self._send(b'{"ok":true}', "application/json; charset=utf-8")
            else:
                self.send_response(404)
                self._no_cache()
                self.end_headers()

        def do_DELETE(self):
            if not self._guard():
                return
            route = self._chat_route()
            if route is not None and not route[1]:
                if store.conversation_delete(route[0]):
                    self._json({"ok": True, "conversation_id": route[0]})
                else:
                    self._json({"error": "conversation not found"}, 404)
            else:
                self._json({"error": "not found"}, 404)

    class Server(ThreadingHTTPServer):
        # No SO_REUSEADDR: on some platforms it lets a second server
        # bind the same port silently, and the browser may keep
        # talking to the old one.
        allow_reuse_address = False
        daemon_threads = True

    try:
        server = Server((host, port), Handler)
    except OSError as e:
        log("server", f"ERROR: could not start on {url} ({e}). "
                      "Something else may have just taken the port — "
                      f"try `rohost ui --port {port + 1}`.")
        return 1
    log("server", f"Rohost {version_stamp()} UI: {url} "
                  "(local only, Ctrl-C to stop)")
    log("server", "action log on — every request/action prints here")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log("server", "stopped")
    return 0
