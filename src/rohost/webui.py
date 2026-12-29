"""Rohost local web UI — chat interface served from your own machine.

`rohost ui` starts http://127.0.0.1:8765 — localhost only by default, so
nothing is exposed to the network. Chat in the middle, memory/goals/
schedules in the sidebar, approvals stay explicit. Stdlib only.
"""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import copilot
from .local_brain import brain, run_local
from .store import Store

PAGE = """<!doctype html><html><head><meta charset="utf-8">
<title>Rohost</title><meta name="viewport" content="width=device-width,initial-scale=1">
<style>
*{box-sizing:border-box}body{margin:0;font-family:system-ui,sans-serif;
display:flex;height:100vh;background:#0f1115;color:#e8eaf0}
aside{width:280px;border-right:1px solid #262b36;padding:16px;overflow:auto}
main{flex:1;display:flex;flex-direction:column}
h1{font-size:20px;margin:0 0 4px}h2{font-size:12px;text-transform:uppercase;
letter-spacing:.08em;color:#8b93a7;margin:20px 0 8px}
.sub{color:#8b93a7;font-size:13px}.item{font-size:14px;padding:6px 0;
border-bottom:1px solid #1c2029}
#chat{flex:1;overflow:auto;padding:24px;max-width:820px;width:100%;margin:auto}
.msg{margin:12px 0;padding:12px 16px;border-radius:16px;white-space:pre-wrap;
line-height:1.5;max-width:85%}
.me{background:#2b5cff;color:#fff;margin-left:auto}
.agent{background:#1a1e27}
form{display:flex;gap:8px;padding:16px;max-width:820px;width:100%;margin:auto}
input{flex:1;padding:14px;border-radius:14px;border:1px solid #262b36;
background:#151922;color:#e8eaf0;font-size:15px}
button{padding:14px 20px;border-radius:14px;border:0;background:#2b5cff;
color:#fff;font-size:15px;cursor:pointer}
@media(max-width:700px){aside{display:none}}
</style></head><body>
<aside><h1>Rohost</h1><div class="sub">Brain: Muse<br>Body: this machine</div>
<h2>Goals</h2><div id="goals"></div><h2>Scheduled</h2><div id="sched"></div>
<h2>Notifications</h2><div id="notifs"></div><h2>Approvals</h2><div id="approvals"></div><h2>Memory</h2><div id="mem"></div><h2>Upload</h2><input type="file" id="up"></aside>
<main><div id="chat"><div class="msg agent">Namaste. Main Rohost hun — tumhari machine par rehta hun, Copilot se sochta hun. Kya karna hai?</div></div>
<form id="f"><input id="q" placeholder="Rohost ko kaam do…" autocomplete="off">
<button>Send</button></form></main>
<script>
const chat=document.getElementById('chat');
function add(t,c){const d=document.createElement('div');d.className='msg '+c;
d.textContent=t;chat.appendChild(d);chat.scrollTop=chat.scrollHeight;return d}
async function state(){const s=await(await fetch('/api/state')).json();
const fill=(id,rows,f)=>document.getElementById(id).innerHTML=
rows.length?rows.map(r=>'<div class="item">'+f(r)+'</div>').join(''):
'<div class="sub">—</div>';
fill('goals',s.goals,g=>g.title);fill('sched',s.schedules,j=>j.name+' · '+j.schedule);
fill('mem',s.memories,m=>m.text);fill('notifs',s.notifications,n=>n.title);
document.getElementById('approvals').innerHTML=s.approvals.length?
s.approvals.map(a=>'<div class="item">'+a.action+' '+JSON.stringify(a.payload)+
' <button onclick="decide('+a.id+',true)">Approve</button> '+
'<button onclick="decide('+a.id+',false)">Deny</button></div>').join(''):
'<div class="sub">—</div>'}
async function decide(id,approve){const r=await(await fetch('/api/approve',
{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({id,approve})})).json();add(r.reply,'agent');state()}
document.getElementById('up').onchange=async e=>{const f=e.target.files[0];
await fetch('/api/upload?name='+encodeURIComponent(f.name),
{method:'POST',body:f});add('File saved: '+f.name,'agent')}
document.getElementById('f').onsubmit=async e=>{e.preventDefault();
const q=document.getElementById('q');const text=q.value.trim();if(!text)return;
q.value='';add(text,'me');const wait=add('Soch raha hun…','agent');
const r=await(await fetch('/api/ask',{method:'POST',
headers:{'Content-Type':'application/json'},body:JSON.stringify({text})})).json();
wait.textContent=r.reply;state()};
state();
</script></body></html>"""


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
            if self.path == "/api/state":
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
            if self.path == "/api/ask":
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
