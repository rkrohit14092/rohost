"""Rohost local web UI — chat interface served from your own machine.

`rohost ui` starts http://127.0.0.1:8765 — localhost only by default, so
nothing is exposed to the network. Chat in the middle, memory/goals/
schedules in the sidebar, approvals stay explicit. Stdlib only.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import copilot
from .fastpath import quick_reply
from .log import log, snippet
from .local_brain import brain, run_local
from .store import Store

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Rohost — your personal agent</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<script>try{var p=localStorage.getItem('rohost-preset'),
t=localStorage.getItem('rohost-theme'),
sb=localStorage.getItem('rohost-sidebar');
if(p)document.documentElement.dataset.preset=p;
if(t)document.documentElement.dataset.theme=t;
if(sb==='collapsed')document.documentElement.dataset.sidebar='collapsed'}catch(e){}</script>
<style>
:root{
  --bg:#f6f3ee;--surface:rgba(255,253,250,.82);--surface-solid:#fffdfa;
  --surface2:rgba(240,234,224,.75);--border:rgba(120,100,80,.16);
  --text:#1f1b16;--muted:#7a7268;--accent:#e4571e;--accent2:#f59e0b;
  --violet:#7c5cf0;--accent-soft:color-mix(in srgb,var(--accent) 10%,transparent);--on-accent:#fff;
  --me:linear-gradient(135deg,#e4571e,#f08a1d);--me-text:#fff;
  --agent:rgba(255,253,250,.88);--ok:#16a34a;--danger:#dc2626;
  --shadow:0 1px 2px rgba(60,40,20,.05),0 12px 32px -12px rgba(60,40,20,.16);
  --shadow-lg:0 2px 4px rgba(60,40,20,.06),0 24px 48px -16px rgba(60,40,20,.22);
  --glow:0 0 0 4px color-mix(in srgb,var(--accent) 14%,transparent),0 16px 40px -12px color-mix(in srgb,var(--accent) 35%,transparent);
  --radius:20px;--ease:cubic-bezier(.22,1,.36,1);
  --blob1:rgba(245,158,11,.20);--blob2:rgba(124,92,240,.14);--blob3:color-mix(in srgb,var(--accent) 14%,transparent);
}
@media(prefers-color-scheme:dark){:root:not([data-theme=light]){
  --bg:#0b0b0f;--surface:rgba(23,23,27,.78);--surface-solid:#17171b;
  --surface2:rgba(255,255,255,.06);--border:rgba(255,255,255,.09);
  --text:#f5f5f7;--muted:#a1a1aa;--accent:#e4e4e7;--accent2:#a1a1aa;
  --violet:#52525b;--accent-soft:rgba(255,255,255,.08);--on-accent:#111113;
  --me:#f5f5f7;--me-text:#111113;--agent:rgba(28,28,33,.9);
  --shadow:0 1px 2px rgba(0,0,0,.4),0 14px 34px -12px rgba(0,0,0,.6);
  --shadow-lg:0 2px 6px rgba(0,0,0,.45),0 28px 56px -18px rgba(0,0,0,.7);
  --glow:0 0 0 4px rgba(255,255,255,.10),0 16px 42px -12px rgba(0,0,0,.7);
  --blob1:rgba(255,255,255,.035);--blob2:rgba(255,255,255,.025);--blob3:rgba(255,255,255,.02);
}}
:root[data-theme=dark]{
  --bg:#0b0b0f;--surface:rgba(23,23,27,.78);--surface-solid:#17171b;
  --surface2:rgba(255,255,255,.06);--border:rgba(255,255,255,.09);
  --text:#f5f5f7;--muted:#a1a1aa;--accent:#e4e4e7;--accent2:#a1a1aa;
  --violet:#52525b;--accent-soft:rgba(255,255,255,.08);--on-accent:#111113;
  --me:#f5f5f7;--me-text:#111113;--agent:rgba(28,28,33,.9);
  --shadow:0 1px 2px rgba(0,0,0,.4),0 14px 34px -12px rgba(0,0,0,.6);
  --shadow-lg:0 2px 6px rgba(0,0,0,.45),0 28px 56px -18px rgba(0,0,0,.7);
  --glow:0 0 0 4px rgba(255,255,255,.10),0 16px 42px -12px rgba(0,0,0,.7);
  --blob1:rgba(255,255,255,.035);--blob2:rgba(255,255,255,.025);--blob3:rgba(255,255,255,.02);
}
/* ---------- appearance presets (Settings → Appearance) ---------- */
:root[data-preset=neutral-dark]{
  --bg:#0b0b0f;--surface:rgba(23,23,27,.78);--surface-solid:#17171b;
  --surface2:rgba(255,255,255,.06);--border:rgba(255,255,255,.09);
  --text:#f5f5f7;--muted:#a1a1aa;--accent:#e4e4e7;--accent2:#a1a1aa;
  --violet:#52525b;--accent-soft:rgba(255,255,255,.08);--on-accent:#111113;
  --me:#f5f5f7;--me-text:#111113;--agent:rgba(28,28,33,.9);
  --shadow:0 1px 2px rgba(0,0,0,.4),0 14px 34px -12px rgba(0,0,0,.6);
  --shadow-lg:0 2px 6px rgba(0,0,0,.45),0 28px 56px -18px rgba(0,0,0,.7);
  --glow:0 0 0 4px rgba(255,255,255,.10),0 16px 42px -12px rgba(0,0,0,.7);
  --blob1:rgba(255,255,255,.035);--blob2:rgba(255,255,255,.025);--blob3:rgba(255,255,255,.02);
}
:root[data-preset=midnight]{
  --bg:#050914;--surface:rgba(13,20,38,.78);--surface-solid:#0d1426;
  --surface2:rgba(148,178,255,.08);--border:rgba(148,178,255,.14);
  --text:#eaf0ff;--muted:#93a4c7;--accent:#5b8cff;--accent2:#38bdf8;
  --violet:#818cf8;--accent-soft:rgba(91,140,255,.14);--on-accent:#fff;
  --me:linear-gradient(135deg,#3b6fe0,#38bdf8);--me-text:#fff;
  --agent:rgba(16,25,47,.9);
  --shadow:0 1px 2px rgba(0,0,10,.5),0 14px 34px -12px rgba(0,0,20,.65);
  --shadow-lg:0 2px 6px rgba(0,0,10,.5),0 28px 56px -18px rgba(0,0,25,.75);
  --glow:0 0 0 4px rgba(91,140,255,.22),0 16px 42px -12px rgba(59,111,224,.5);
  --blob1:rgba(56,130,246,.16);--blob2:rgba(129,140,248,.13);--blob3:rgba(56,189,248,.10);
}
:root[data-preset=warm-light]{
  --bg:#f6f3ee;--surface:rgba(255,253,250,.82);--surface-solid:#fffdfa;
  --surface2:rgba(240,234,224,.75);--border:rgba(120,100,80,.16);
  --text:#1f1b16;--muted:#7a7268;--accent:#e4571e;--accent2:#f59e0b;
  --violet:#7c5cf0;--accent-soft:color-mix(in srgb,var(--accent) 10%,transparent);--on-accent:#fff;
  --me:linear-gradient(135deg,#e4571e,#f08a1d);--me-text:#fff;
  --agent:rgba(255,253,250,.88);
  --shadow:0 1px 2px rgba(60,40,20,.05),0 12px 32px -12px rgba(60,40,20,.16);
  --shadow-lg:0 2px 4px rgba(60,40,20,.06),0 24px 48px -16px rgba(60,40,20,.22);
  --glow:0 0 0 4px color-mix(in srgb,var(--accent) 14%,transparent),0 16px 40px -12px color-mix(in srgb,var(--accent) 35%,transparent);
  --blob1:rgba(245,158,11,.20);--blob2:rgba(124,92,240,.14);--blob3:color-mix(in srgb,var(--accent) 14%,transparent);
}
:root[data-preset=clean-light]{
  --bg:#f4f6fa;--surface:rgba(255,255,255,.85);--surface-solid:#ffffff;
  --surface2:rgba(15,23,42,.05);--border:rgba(15,23,42,.10);
  --text:#0f172a;--muted:#64748b;--accent:#2563eb;--accent2:#06b6d4;
  --violet:#6366f1;--accent-soft:rgba(37,99,235,.10);--on-accent:#fff;
  --me:linear-gradient(135deg,#2563eb,#06b6d4);--me-text:#fff;
  --agent:rgba(255,255,255,.92);
  --shadow:0 1px 2px rgba(15,23,42,.05),0 12px 32px -12px rgba(15,23,42,.14);
  --shadow-lg:0 2px 4px rgba(15,23,42,.06),0 24px 48px -16px rgba(15,23,42,.20);
  --glow:0 0 0 4px rgba(37,99,235,.16),0 16px 40px -12px rgba(37,99,235,.35);
  --blob1:rgba(37,99,235,.10);--blob2:rgba(6,182,212,.10);--blob3:rgba(99,102,241,.08);
}
*{box-sizing:border-box}
html,body{height:100%}
body{margin:0;display:flex;background:var(--bg);color:var(--text);
  font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,
  "Helvetica Neue",Arial,sans-serif;font-size:15px;line-height:1.6;
  letter-spacing:-.006em;-webkit-font-smoothing:antialiased;
  text-rendering:optimizeLegibility;overflow:hidden}
body::before,body::after{content:"";position:fixed;border-radius:50%;
  filter:blur(90px);pointer-events:none;z-index:0}
body::before{width:560px;height:560px;top:-220px;right:-120px;
  background:radial-gradient(circle,var(--blob1),transparent 65%)}
body::after{width:640px;height:640px;bottom:-300px;left:18%;
  background:radial-gradient(circle,var(--blob2),transparent 65%)}
button{font:inherit;cursor:pointer}
::selection{background:var(--accent-soft)}
*{scrollbar-width:thin;scrollbar-color:var(--border) transparent}
::-webkit-scrollbar{width:7px;height:7px}
::-webkit-scrollbar-track{background:transparent}
::-webkit-scrollbar-thumb{background:var(--border);border-radius:99px}
::-webkit-scrollbar-thumb:hover{background:var(--muted)}
@keyframes rise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
@keyframes pop{from{opacity:0;transform:scale(.96) translateY(6px)}to{opacity:1;transform:none}}
@keyframes shimmer{to{background-position:-200% 0}}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}

/* ---------- sidebar : glass ---------- */
aside{position:relative;z-index:2;width:272px;flex:0 0 272px;display:flex;
  flex-direction:column;padding:24px 16px 16px;gap:3px;
  background:var(--surface);backdrop-filter:blur(22px) saturate(1.5);
  -webkit-backdrop-filter:blur(22px) saturate(1.5);
  border-right:1px solid var(--border)}
#sidebar{transition:width .32s var(--ease),flex-basis .32s var(--ease),
  padding .32s var(--ease)}
#sidebar-toggle{display:inline-grid;place-items:center;width:38px;height:38px;
  flex:0 0 38px;border:1px solid var(--border);border-radius:12px;
  background:var(--surface2);color:var(--muted);
  transition:all .22s var(--ease)}
#sidebar-toggle:hover{color:var(--text);border-color:var(--accent);
  transform:translateY(-1px)}
#sidebar-toggle svg{width:19px;height:19px;transition:transform .32s var(--ease)}
#sidebar-toggle .chev{transition:transform .32s var(--ease);
  transform-box:fill-box;transform-origin:center}
html[data-sidebar=collapsed] #sidebar-toggle .chev{transform:scaleX(-1)}
/* collapsed: slim icon-only rail */
html[data-sidebar=collapsed] #sidebar{width:76px;flex-basis:76px;
  padding:24px 12px 16px}
html[data-sidebar=collapsed] #sidebar .brand{justify-content:center;
  padding:2px 0 18px}
html[data-sidebar=collapsed] #sidebar .brand .txt,
html[data-sidebar=collapsed] #sidebar .side-label,
html[data-sidebar=collapsed] #sidebar .chat-list,
html[data-sidebar=collapsed] #sidebar .side-foot,
html[data-sidebar=collapsed] #sidebar nav button .lbl,
html[data-sidebar=collapsed] #sidebar .new-chat .lbl,
html[data-sidebar=collapsed] #copilot-pill-text,
html[data-sidebar=collapsed] #copilot-pill-link{display:none}
html[data-sidebar=collapsed] #sidebar nav button{justify-content:center;
  padding:12px 0}
html[data-sidebar=collapsed] #sidebar nav button.active::before{left:-12px}
html[data-sidebar=collapsed] #sidebar .badge{position:absolute;margin:0;
  transform:translate(15px,-13px)}
html[data-sidebar=collapsed] #sidebar .new-chat{padding:12px 0;font-size:18px}
html[data-sidebar=collapsed] #copilot-pill{justify-content:center;
  padding:13px 0}
html[data-sidebar=collapsed] #copilot-pill .dot{margin:0}
.brand{display:flex;align-items:center;gap:13px;padding:2px 10px 20px}
.avatar{width:44px;height:44px;border-radius:15px;flex:0 0 44px;
  display:grid;place-items:center;color:var(--on-accent);font-weight:750;font-size:20px;
  background:linear-gradient(135deg,var(--violet),var(--accent) 55%,var(--accent2));
  box-shadow:0 10px 24px -8px color-mix(in srgb,var(--accent) 55%,transparent),inset 0 1px 0 rgba(255,255,255,.35)}
.brand h1{font-size:19px;margin:0;letter-spacing:-.03em;font-weight:720}
.brand .sub{font-size:12.5px;color:var(--muted)}
.new-chat{width:100%;padding:12px;border:0;border-radius:15px;color:var(--on-accent);
  font-weight:650;margin-bottom:16px;letter-spacing:-.01em;
  background:linear-gradient(135deg,var(--accent),var(--accent2));
  box-shadow:0 12px 26px -10px color-mix(in srgb,var(--accent) 60%,transparent),inset 0 1px 0 rgba(255,255,255,.3);
  transition:transform .25s var(--ease),box-shadow .25s var(--ease),filter .25s}
.new-chat:hover{transform:translateY(-1px);filter:brightness(1.06);
  box-shadow:0 16px 32px -10px color-mix(in srgb,var(--accent) 65%,transparent)}
.new-chat:active{transform:scale(.985)}
.side-label{font-size:10.5px;font-weight:700;letter-spacing:.13em;
  text-transform:uppercase;color:var(--muted);padding:12px 12px 7px;opacity:.85}
.chat-list{display:flex;flex-direction:column;gap:2px;margin-bottom:6px}
.chat-item{border:0;background:transparent;color:var(--muted);text-align:left;
  padding:10px 12px;border-radius:12px;font-size:14px;white-space:nowrap;
  overflow:hidden;text-overflow:ellipsis;transition:all .2s var(--ease)}
.chat-item:hover{background:var(--surface2);color:var(--text);transform:translateX(2px)}
.chat-item.active{background:var(--surface2);color:var(--text);font-weight:600}
nav{display:flex;flex-direction:column;gap:2px}
nav button{display:flex;align-items:center;gap:12px;width:100%;position:relative;
  padding:11px 12px;border:0;border-radius:13px;background:transparent;
  color:var(--muted);font-weight:540;text-align:left;
  transition:all .22s var(--ease)}
nav button svg{width:19px;height:19px;flex:0 0 19px;transition:transform .22s var(--ease)}
nav button:hover{background:var(--surface2);color:var(--text)}
nav button:hover svg{transform:scale(1.1)}
nav button.active{background:var(--accent-soft);color:var(--accent);font-weight:650}
nav button.active::before{content:"";position:absolute;left:-16px;top:22%;
  height:56%;width:3.5px;border-radius:99px;
  background:linear-gradient(var(--accent),var(--accent2))}
.badge{margin-left:auto;min-width:22px;height:22px;padding:0 7px;
  border-radius:999px;background:var(--surface2);color:var(--muted);
  font-size:12px;font-weight:650;display:none;place-items:center}
.badge.show{display:grid}
.badge.alert{background:var(--danger);color:#fff;
  box-shadow:0 6px 14px -4px rgba(220,38,38,.6)}
.side-foot{margin-top:10px;padding:15px;border-radius:17px;
  background:linear-gradient(150deg,var(--accent-soft),var(--surface2));
  border:1px solid var(--border);font-size:12.5px;color:var(--muted)}
.side-foot b{color:var(--text);display:block;font-size:13px;margin-bottom:3px}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;
  background:var(--ok);margin-right:7px;vertical-align:1px;
  box-shadow:0 0 0 3.5px rgba(22,163,74,.18)}
.dot.warn{background:#f59e0b;box-shadow:0 0 0 3.5px rgba(245,158,11,.20)}
.dot.off{background:var(--muted);box-shadow:0 0 0 3.5px var(--surface2)}
.dot.checking{background:var(--muted);box-shadow:0 0 0 3.5px var(--surface2);
  animation:blink 1.15s infinite}
/* Copilot link status pill: always visible (sidebar + header) */
.link-pill{display:flex;align-items:center;gap:2px;font-size:13px;
  font-weight:600;color:var(--text);white-space:nowrap}
.link-pill .link-btn{margin-left:8px;border:1px solid var(--border);
  background:var(--surface2);color:var(--text);border-radius:999px;
  padding:3px 12px;font-size:12.5px;font-weight:650;
  transition:all .22s var(--ease)}
.link-pill .link-btn:hover{transform:translateY(-1px);
  border-color:var(--accent);color:var(--accent)}
#copilot-pill{margin-top:auto;padding:13px 15px;border-radius:17px;
  background:var(--surface2);border:1px solid var(--border)}
#copilot-pill .link-btn{margin-left:auto}
#copilot-pill-header{font-size:13px;color:var(--muted);font-weight:550}
.icon-btn.listening{color:var(--danger)!important;background:var(--accent-soft)}

/* ---------- main ---------- */
main{position:relative;z-index:1;flex:1;display:flex;flex-direction:column;min-width:0}
header{display:flex;align-items:center;gap:12px;padding:18px 32px;
  border-bottom:1px solid var(--border);
  background:var(--surface);backdrop-filter:blur(18px) saturate(1.4);
  -webkit-backdrop-filter:blur(18px) saturate(1.4)}
header h2{font-size:17px;margin:0;letter-spacing:-.025em;font-weight:700}
header .status{font-size:13px;color:var(--muted)}
.view{flex:1;display:none;flex-direction:column;min-height:0}
.view.active{display:flex;animation:rise .35s var(--ease)}

/* ---------- chat ---------- */
#chat{flex:1;overflow-y:auto;padding:36px 24px 14px;scroll-behavior:smooth}
.thread{max-width:800px;margin:0 auto;display:flex;flex-direction:column;gap:8px}
.row{display:flex;gap:11px;align-items:flex-end;margin:5px 0;
  animation:rise .4s var(--ease)}
.row.me{flex-direction:row-reverse}
.mini{width:31px;height:31px;border-radius:11px;flex:0 0 31px;display:grid;
  place-items:center;color:var(--on-accent);font-weight:720;font-size:14px;
  background:linear-gradient(135deg,var(--violet),var(--accent) 60%,var(--accent2));
  box-shadow:0 8px 18px -7px color-mix(in srgb,var(--accent) 55%,transparent)}
.row.me .mini{background:var(--surface2);color:var(--muted);box-shadow:none;
  border:1px solid var(--border)}
.msg{max-width:76%;padding:14px 18px;border-radius:22px;white-space:pre-wrap;
  word-break:break-word;box-shadow:var(--shadow);font-size:15px}
.row.agent .msg{background:var(--agent);border:1px solid var(--border);
  border-bottom-left-radius:7px;backdrop-filter:blur(10px)}
.row.me .msg{background:var(--me);color:var(--me-text);
  border-bottom-right-radius:7px;
  box-shadow:0 14px 30px -12px color-mix(in srgb,var(--accent) 55%,transparent)}
.welcome{text-align:center;padding:56px 10px 22px;animation:rise .55s var(--ease)}
.welcome .avatar{width:72px;height:72px;border-radius:24px;font-size:33px;
  margin:0 auto 20px}
.welcome h3{font-size:34px;margin:0 0 8px;letter-spacing:-.04em;font-weight:760;
  background:linear-gradient(100deg,var(--text) 30%,var(--accent));
  -webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent}
.welcome p{color:var(--muted);margin:0 auto;max-width:470px;font-size:15.5px}
.chips{display:flex;flex-wrap:wrap;gap:9px;justify-content:center;padding:24px 0 6px}
.chip{border:1px solid var(--border);background:var(--surface);
  backdrop-filter:blur(10px);color:var(--text);padding:10px 17px;
  border-radius:999px;font-size:13.5px;font-weight:530;box-shadow:var(--shadow);
  transition:all .25s var(--ease)}
.chip:hover{border-color:transparent;color:var(--on-accent);transform:translateY(-2px);
  background:linear-gradient(135deg,var(--accent),var(--accent2));
  box-shadow:0 14px 28px -10px color-mix(in srgb,var(--accent) 55%,transparent)}
.typing{display:inline-flex;gap:5px;padding:7px 3px;align-items:center}
.typing i{width:8px;height:8px;border-radius:50%;
  background:linear-gradient(135deg,var(--accent),var(--accent2));
  animation:blink 1.15s infinite}
.typing i:nth-child(2){animation-delay:.18s}
.typing i:nth-child(3){animation-delay:.36s}
@keyframes blink{0%,80%,100%{opacity:.3;transform:translateY(0) scale(.85)}
  40%{opacity:1;transform:translateY(-4px) scale(1.1)}}

/* approval cards */
.approval{max-width:76%;margin:8px 0 8px 42px;padding:19px 21px;
  border-radius:var(--radius);background:var(--surface);
  backdrop-filter:blur(14px);border:1px solid var(--accent);
  box-shadow:var(--shadow-lg);animation:pop .4s var(--ease)}
.approval h4{margin:0 0 5px;font-size:14.5px;letter-spacing:-.01em}
.approval h4 span{color:var(--accent)}
pre{margin:10px 0;padding:12px 14px;border-radius:13px;
  background:var(--surface2);border:1px solid var(--border);
  font-size:12.5px;white-space:pre-wrap;word-break:break-word;
  max-height:170px;overflow:auto;
  font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
.approval .actions,.actions{display:flex;gap:9px;margin-top:13px;flex-wrap:wrap}
.btn{border:0;border-radius:13px;padding:10px 20px;font-weight:650;
  font-size:14px;transition:all .22s var(--ease)}
.btn.approve{color:var(--on-accent);background:linear-gradient(135deg,var(--accent),var(--accent2));
  box-shadow:0 10px 22px -9px color-mix(in srgb,var(--accent) 60%,transparent),inset 0 1px 0 rgba(255,255,255,.3)}
.btn.approve:hover{transform:translateY(-1px);filter:brightness(1.07)}
.btn.approve:active{transform:scale(.97)}
.btn.deny{background:var(--surface2);color:var(--danger);border:1px solid var(--border)}
.btn.deny:hover{transform:translateY(-1px)}
.btn:disabled{opacity:.45;cursor:default;transform:none!important;filter:none!important}

/* composer : floating pill */
.composer-wrap{padding:12px 24px 22px}
.composer{max-width:800px;margin:0 auto;display:flex;align-items:flex-end;
  gap:6px;background:var(--surface);backdrop-filter:blur(20px) saturate(1.5);
  -webkit-backdrop-filter:blur(20px) saturate(1.5);
  border:1px solid var(--border);border-radius:30px;
  padding:8px 8px 8px 10px;box-shadow:var(--shadow-lg);
  transition:box-shadow .3s var(--ease),border-color .3s,transform .3s var(--ease)}
.composer:focus-within{border-color:var(--accent);box-shadow:var(--glow);
  transform:translateY(-1px)}
.composer textarea{flex:1;border:0;outline:0;resize:none;background:transparent;
  color:var(--text);font:inherit;padding:11px 7px;max-height:150px}
.composer textarea::placeholder{color:var(--muted)}
.icon-btn{width:42px;height:42px;flex:0 0 42px;border:0;border-radius:50%;
  display:grid;place-items:center;background:transparent;color:var(--muted);
  transition:all .22s var(--ease)}
.icon-btn:hover{background:var(--surface2);color:var(--text);transform:scale(1.06)}
.icon-btn:active{transform:scale(.94)}
.icon-btn svg{width:20px;height:20px}
.send{color:var(--on-accent);background:linear-gradient(135deg,var(--accent),var(--accent2));
  box-shadow:0 10px 22px -8px color-mix(in srgb,var(--accent) 65%,transparent)}
.send:hover{color:var(--on-accent);filter:brightness(1.1);transform:scale(1.07) rotate(-4deg)}
.send:disabled{opacity:.4;cursor:default;filter:none;transform:none}
.hint{max-width:800px;margin:11px auto 0;text-align:center;font-size:12px;
  color:var(--muted)}

/* ---------- panels ---------- */
.panel{flex:1;overflow-y:auto;padding:34px 32px}
.panel-inner{max-width:800px;margin:0 auto}
.panel h3{font-size:27px;margin:0 0 6px;letter-spacing:-.035em;font-weight:740}
.panel .lede{color:var(--muted);margin:0 0 24px;font-size:14.5px}
.card{background:var(--surface);backdrop-filter:blur(14px);
  border:1px solid var(--border);border-radius:var(--radius);
  padding:19px 21px;margin-bottom:13px;box-shadow:var(--shadow);
  animation:rise .4s var(--ease);
  transition:transform .25s var(--ease),box-shadow .25s var(--ease)}
.card:hover{transform:translateY(-2px);box-shadow:var(--shadow-lg)}
.card .t{font-weight:650;letter-spacing:-.012em;font-size:15.5px}
.card .d{color:var(--muted);font-size:13.5px;margin-top:4px;
  white-space:pre-wrap;word-break:break-word}
.card .meta{color:var(--muted);font-size:12.5px;margin-top:11px}
.pill{display:inline-block;padding:3px 12px;border-radius:999px;font-size:12px;
  font-weight:650;background:var(--accent-soft);color:var(--accent)}
.empty{text-align:center;color:var(--muted);padding:56px 24px;font-size:14.5px;
  border:1.5px dashed var(--border);border-radius:var(--radius);
  background:linear-gradient(110deg,var(--surface) 40%,var(--surface2) 50%,var(--surface) 60%);
  background-size:200% 100%;animation:shimmer 3.2s linear infinite}
.field{display:flex;gap:9px;margin-top:15px;flex-wrap:wrap}
.field input{flex:1;min-width:220px;padding:12px 16px;border-radius:14px;
  border:1px solid var(--border);background:var(--surface);color:var(--text);
  font:inherit;font-size:14px;outline:0;transition:all .25s var(--ease)}
.field input:focus{border-color:var(--accent);box-shadow:var(--glow)}
.path{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  font-size:13px;background:var(--surface2);border:1px solid var(--border);
  padding:12px 14px;border-radius:13px;word-break:break-all;margin-top:12px}

/* appearance preset picker */
.preset-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));
  gap:11px;margin-top:15px}
.preset{border:1.5px solid var(--border);border-radius:16px;padding:13px;
  background:var(--surface2);color:var(--text);text-align:left;
  transition:all .22s var(--ease)}
.preset:hover{transform:translateY(-2px);box-shadow:var(--shadow)}
.preset[aria-pressed=true]{border-color:var(--accent);box-shadow:var(--glow)}
.preset .swatches{display:flex;gap:5px;margin-bottom:10px}
.preset .sw{width:22px;height:22px;border-radius:8px;border:1px solid var(--border)}
.preset .name{font-weight:650;font-size:14px;letter-spacing:-.01em}
.preset .desc{color:var(--muted);font-size:12.5px;margin-top:2px}
button:focus-visible,input:focus-visible,textarea:focus-visible,a:focus-visible{
  outline:2px solid var(--accent);outline-offset:2px}

/* ---------- live browser panel ---------- */
#browser-toggle{display:inline-flex;align-items:center;gap:8px;border:1px solid var(--border);
  background:var(--surface2);color:var(--text);border-radius:999px;
  padding:8px 15px;font-size:13.5px;font-weight:650;margin-left:auto;
  transition:all .22s var(--ease)}
#browser-toggle:hover{transform:translateY(-1px);border-color:var(--accent)}
#browser-toggle .dot{margin:0}
#browser-panel{position:relative;z-index:2;width:0;flex:0 0 0;overflow:hidden;
  display:flex;flex-direction:column;background:var(--surface);
  backdrop-filter:blur(22px) saturate(1.5);
  -webkit-backdrop-filter:blur(22px) saturate(1.5);
  border-left:1px solid transparent;
  transition:width .35s var(--ease),flex-basis .35s var(--ease)}
#browser-panel.open{width:430px;flex-basis:430px;border-left-color:var(--border)}
.bp-inner{width:430px;display:flex;flex-direction:column;height:100%;min-height:0}
.bp-head{display:flex;align-items:center;gap:10px;padding:18px 20px 12px}
.bp-head h3{font-size:16px;margin:0;letter-spacing:-.02em;font-weight:700}
.bp-head .icon-btn{margin-left:auto;width:36px;height:36px;flex-basis:36px}
.bp-page{padding:0 20px}
.bp-title{font-weight:650;font-size:14px;white-space:nowrap;overflow:hidden;
  text-overflow:ellipsis}
.bp-url{color:var(--muted);font-size:12.5px;white-space:nowrap;overflow:hidden;
  text-overflow:ellipsis;
  font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
.bp-shot{margin:14px 20px 0;border:1px solid var(--border);border-radius:16px;
  overflow:hidden;background:var(--surface2);min-height:200px;display:grid;
  place-items:center;box-shadow:var(--shadow)}
.bp-shot img{width:100%;display:block}
.bp-shot .placeholder{color:var(--muted);font-size:13.5px;text-align:center;
  padding:44px 26px;line-height:1.65}
.bp-actions{padding:16px 20px 0;display:flex;gap:9px;flex-wrap:wrap}
.bp-note{padding:10px 20px 0;color:var(--muted);font-size:12.5px}
.bp-log{flex:1;overflow-y:auto;padding:16px 20px 20px;min-height:80px}
.bp-log .side-label{padding:0 0 8px}
.bp-entry{display:flex;gap:10px;padding:8px 11px;border-radius:11px;
  font-size:13px;align-items:baseline}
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
@media(max-width:760px){
  aside{width:70px;flex-basis:70px;padding:18px 11px}
  html[data-sidebar=collapsed] #sidebar{width:70px;flex-basis:70px;
    padding:18px 11px}
  .brand .txt,nav button .lbl,.side-foot,.side-label,.chat-list,.new-chat,#copilot-pill{display:none}
  .brand{justify-content:center;padding-bottom:14px}
  nav button{justify-content:center;padding:12px 0}
  nav button.active::before{left:-11px}
  .badge{position:absolute;margin:0;transform:translate(15px,-13px)}
  header{padding:15px 18px}.msg{max-width:87%}
  .approval{max-width:93%;margin-left:0}
  #chat{padding:24px 14px 10px}.panel{padding:24px 16px}
  .composer-wrap{padding:10px 12px 16px}
  .welcome h3{font-size:28px}
}
</style></head><body>

<aside id="sidebar">
  <div class="brand"><div class="avatar">R</div>
    <div class="txt"><h1>Rohost</h1><div class="sub">Personal agent</div></div>
  </div>
  <button class="new-chat" id="new-chat" title="New chat">+ <span class="lbl">New chat</span></button>
  <div class="side-label">Chats</div>
  <div class="chat-list" id="chat-list">
    <button class="chat-item active" type="button">Current conversation</button>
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
    </div></div>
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
    <div class="card"><div class="t">About Rohost</div>
      <div class="d">Open-source personal agent. Brain: Copilot.
        Body, memory and files: this machine.</div>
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
  m.innerHTML='<span class="typing"><i></i><i></i><i></i></span> '+
    '<span class="elapsed">Thinking… 0s</span>';
  const t0=Date.now(),el=m.querySelector('.elapsed');
  m._timer=setInterval(()=>{if(el)el.textContent=
    'Thinking… '+Math.round((Date.now()-t0)/1000)+'s'},1000);
  scroll();return m;
}
function stopTyping(m){if(m&&m._timer){clearInterval(m._timer);m._timer=null}}
async function submit(){
  const text=q.value.trim();if(!text)return;
  q.value='';q.style.height='auto';$('send').disabled=true;
  addMsg(text,'me');const wait=addTyping();
  try{
    const ctl=new AbortController();
    const timer=setTimeout(()=>ctl.abort(),120000);
    let r;
    try{
      r=await(await fetch('/api/ask',{method:'POST',signal:ctl.signal,
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify({text})})).json();
    }finally{clearTimeout(timer)}
    stopTyping(wait);
    wait.textContent=r.reply||'Rohost returned an empty reply. '+
      'Check Settings: is Copilot linked?';
  }catch(e){stopTyping(wait);
    wait.textContent=(e&&e.name==='AbortError')
      ? 'That took too long and timed out. Copilot may not be linked yet — '+
        'open Settings and use "Link Copilot", then try again.'
      : 'Something went wrong reaching Rohost: '+e}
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
    stopTyping(wait);
    wait.textContent='Saved "'+f.name+'" to your local workspace. '+
      'Ask me anything about it.';
  }catch(err){stopTyping(wait);wait.textContent='Upload failed: '+err}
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
try{loadSettings()}catch(e){console.error(e)}
/* live browser panel */
let browserOpen=false,browserTimer=null,shotUrl=null;
function renderBrowser(s){
  const live=s.active||s.takeover;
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
      esc(s.install_hint||"pip install 'rohost[browser]'")+'</pre>';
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
  const rows=(s.actions||[]).slice().reverse();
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
    browserTimer=setInterval(()=>{browserState();browserShot()},2000)}
}
$('browser-toggle').onclick=()=>setBrowserPanel(!browserOpen);
$('browser-close').onclick=()=>setBrowserPanel(false);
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
setInterval(()=>{if(!browserOpen)browserState()},5000);
try{refresh();refreshFiles()}catch(e){console.error(e)}
setInterval(()=>{refresh();refreshFiles()},15000);q.focus();
</script></body></html>"""


_login = {"running": False, "output": []}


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
                                    stderr=subprocess.STDOUT, text=True)
            for line in proc.stdout:
                _login["output"].append(line.rstrip())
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
        log("settings", f"working folder change failed: {e}")
        return {"error": str(e)}
    set_value("home", str(target))
    log("settings", f"working folder set to {target}")
    return {"home": str(target),
            "note": "Restart the app to fully switch to the new working "
                    "folder. Existing data was not moved."}


def state_payload(store: Store) -> dict:
    return {"goals": store.goal_list(), "schedules": store.schedule_list(),
            "memories": store.recall(limit=20),
            "approvals": store.approval_list(),
            "notifications": store.notification_list(10)}


def ask(store: Store, text: str) -> str:
    log("chat", f'ask received: "{snippet(text)}" ({len(text or "")} chars)')
    started = time.monotonic()
    fast = quick_reply(text)
    if fast is not None:
        log("chat", f"fast-path reply in "
                    f"{(time.monotonic()-started)*1000:.0f}ms (no Copilot run)")
        return fast
    if brain() != "local" and not copilot.copilot_available():
        log("chat", "no reply — Copilot not linked yet")
        return ("Hi! I'm Rohost, but my brain isn't linked yet. "
                "Open Settings and click \"Link Copilot\" "
                "(install first with: npm install -g @github/copilot), "
                "approve on GitHub, then ask me again.")
    memories, goals = store.recall(limit=12), store.goal_list()
    runner = run_local if brain() == "local" else copilot.run
    try:
        code, out = runner(text, memories, goals)
    except subprocess.TimeoutExpired:
        log("chat", "ask timed out")
        return ("That took too long and timed out. Copilot may not be "
                "linked yet — open Settings and use "
                "\"Link Copilot\", then try again.")
    except Exception as e:  # noqa: BLE001
        log("chat", f"ask error: {e}")
        return f"Something went wrong: {e}"
    if not (out or "").strip():
        log("chat", f"empty reply (exit {code})")
        return ("Copilot returned an empty reply (exit "
                f"{code}). It may not be linked yet — open Settings and "
                "use \"Link Copilot\", then try again.")
    log("chat", f"reply sent ({len(out)} chars) in "
                f"{time.monotonic()-started:.1f}s total")
    return out


def serve_ui(host: str = "127.0.0.1", port: int = 8765) -> None:
    store = Store()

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

        def _send(self, body: bytes, ctype: str, status: int = 200):
            self.send_response(status)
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
            elif self.path == "/api/browser/state":
                from .browser import state as browser_state
                self._send(json.dumps(browser_state()).encode(),
                           "application/json")
            elif self.path == "/api/browser/screenshot":
                from .browser import screenshot_png
                png = screenshot_png()
                if png:
                    self._send(png, "image/png")
                else:
                    self._send(b"", "image/png", status=204)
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
                try:
                    reply = ask(store, data.get("text", ""))
                except Exception as e:  # noqa: BLE001
                    reply = f"Something went wrong: {e}" 
                self._send(json.dumps({"reply": reply}).encode(),
                           "application/json")
            elif self.path == "/api/approve":
                decided = store.approval_decide(data["id"], bool(data["approve"]))
                reply = "denied"
                if decided and decided["status"] == "approved":
                    log("approval", f"#{data['id']} executing "
                                    f"{decided['action']}")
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
                blob = self.rfile.read(
                    int(self.headers.get("Content-Length", 0)))
                dest.write_bytes(blob)
                log("upload", f"{name} saved ({len(blob)} bytes)")
                self._send(json.dumps({"saved": str(dest)}).encode(),
                           "application/json")
            elif self.path == "/api/browser/takeover":
                from .browser import set_takeover
                on = bool(data.get("on"))
                log("browser", "takeover requested" if on
                    else "hand-back requested")
                self._send(json.dumps(set_takeover(on)).encode(),
                           "application/json")
            elif self.path == "/api/remember":
                store.remember(data.get("text", ""))
                log("memory", f"remembered "
                              f"({len(data.get('text', ''))} chars)")
                self._send(b'{"ok":true}', "application/json")
            else:
                self.send_response(404)
                self.end_headers()

    log("server", f"Rohost UI: http://{host}:{port} "
                  "(local only, Ctrl-C to stop)")
    log("server", "action log on — every request/action prints here")
    ThreadingHTTPServer((host, port), Handler).serve_forever()
