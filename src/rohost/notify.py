"""Notifications: how background work reaches the user.

Every notification is stored (UI feed + `rohost notify`), and optionally
pushed out: desktop notification (notify-send / osascript) and a webhook
(ROHOST_NOTIFY_WEBHOOK — Slack/Teams/Discord incoming webhook URL).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import urllib.request

from .log import log


def notify(store, title: str, body: str = "") -> int:
    nid = store.notification_add(title, body)
    log("notify", f"#{nid} {title}")
    # Quiet hours 22:00-07:00: store silently, no desktop/webhook ping
    # unless it needs permission.
    import datetime
    from .config import get as _cfg
    try:
        q0, q1 = (int(x) for x in _cfg("quiet_hours", "22-7").split("-", 1))
    except Exception:
        q0, q1 = 22, 7
    hour = datetime.datetime.now().hour
    quiet = (hour >= q0 or hour < q1) if q0 > q1 else (q0 <= hour < q1)
    if quiet and "permission" not in title.lower():
        return nid
    _desktop(title, body)
    _webhook(title, body)
    return nid


def _desktop(title: str, body: str) -> None:
    try:
        if shutil.which("notify-send"):
            subprocess.run(["notify-send", title, body[:200]],
                           timeout=5, check=False)
        elif os.name == "nt" and shutil.which("powershell"):
            ps = ("[Windows.UI.Notifications.ToastNotificationManager,"
                  "Windows.UI.Notifications,ContentType=WindowsRuntime]"
                  " > $null; $t=[Windows.UI.Notifications."
                  "ToastNotificationManager]::GetTemplateContent("
                  "[Windows.UI.Notifications.ToastTemplateType]::"
                  "ToastText02); $x=$t.GetElementsByTagName('text');"
                  f"$x.Item(0).AppendChild($t.CreateTextNode({json.dumps(title)}))>$null;"
                  f"$x.Item(1).AppendChild($t.CreateTextNode({json.dumps(body[:200])}))>$null;"
                  "[Windows.UI.Notifications.ToastNotificationManager]::"
                  "CreateToastNotifier('Rohost').Show("
                  "[Windows.UI.Notifications.ToastNotification]::new($t))")
            subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                           timeout=8, check=False)
        elif shutil.which("osascript"):
            script = (f'display notification {json.dumps(body[:200])} '
                      f'with title {json.dumps(title)}')
            subprocess.run(["osascript", "-e", script], timeout=5, check=False)
    except Exception:
        pass


def _webhook(title: str, body: str) -> None:
    from .config import get as _cfg
    url = _cfg("notify_webhook", "")
    if not url:
        return
    payload = json.dumps({"text": f"*{title}*\n{body}"}).encode("utf-8")
    req = urllib.request.Request(url, data=payload,
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        urllib.request.urlopen(req, timeout=10)
    except Exception:
        pass
