"""Set up a local newsroom chat for the desk: admin, reporter, private #tips-desk, the unburnt bot.

  docker run -d --name unburnt-mattermost -p 127.0.0.1:8066:8065 mattermost/mattermost-preview
  python3 desk/setup/newsroom.py

Passwords and the bot token are written to ~/.config/unburnt/newsroom.json (mode 600, or the
path in UNBURNT_NEWSROOM) and never printed. MM_URL overrides http://127.0.0.1:8066.
"""
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

URL = os.environ.get("MM_URL", "http://127.0.0.1:8066").rstrip("/") + "/api/v4"
CREDS = Path(os.environ.get("UNBURNT_NEWSROOM", Path.home() / ".config" / "unburnt" / "newsroom.json"))
CREDS.parent.mkdir(parents=True, exist_ok=True)


def call(method, path, body=None, token=None, ok=(200, 201)):
    h = {"Content-Type": "application/json", "X-Requested-With": "XMLHttpRequest"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(URL + path, data=json.dumps(body).encode() if body is not None else None, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, dict(r.headers), json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), json.loads(e.read() or b"{}")


for _ in range(90):
    try:
        if call("GET", "/system/ping")[0] == 200:
            break
    except Exception:
        pass
    time.sleep(2)
else:
    sys.exit("mattermost did not come up")

c = json.loads(CREDS.read_text()) if CREDS.exists() else {
    "admin": {"username": "deskadmin", "email": "deskadmin@newsroom.example", "password": secrets.token_urlsafe(18)},
    "reporter": {"username": "reporter", "email": "reporter@newsroom.example", "password": secrets.token_urlsafe(18)},
}
CREDS.write_text(json.dumps(c, indent=1))
os.chmod(CREDS, 0o600)

for who in ("admin", "reporter"):
    st, _, d = call("POST", "/users", {k: c[who][k] for k in ("username", "email", "password")})
    if st in (200, 201):
        c[who]["id"] = d["id"]
st, hd, d = call("POST", "/users/login", {"login_id": c["admin"]["username"], "password": c["admin"]["password"]})
tok = hd.get("Token") or hd.get("token")
assert st == 200 and tok, f"login failed {st}"
c["admin"]["id"] = d["id"]
if not isinstance(c["reporter"].get("id"), str) or len(c["reporter"]["id"]) != 26:
    st, _, d = call("POST", "/users", {k: c["reporter"][k] for k in ("username", "email", "password")}, token=tok)
    c["reporter"]["id"] = d["id"] if st in (200, 201) else call("GET", f"/users/username/{c['reporter']['username']}", token=tok)[2]["id"]

# Link previews off: the server would fetch any address the desk quotes, and a tracker's
# address fires on that fetch. The skill also writes addresses defanged (hxxp://, [.]).
call("PUT", "/config/patch", {"ServiceSettings": {"EnableBotAccountCreation": True, "EnableUserAccessTokens": True,
                                                  "EnableLinkPreviews": False, "EnablePermalinkPreviews": False,
                                                  "EnableGifPicker": False, "EnableSecurityFixAlert": False},
                              "TeamSettings": {"EnableOpenServer": False}}, token=tok)
# Mattermost's own calls home, all on by default: usage reports, crash reports, notices, the
# plugin marketplace. None carries a tip, and a tip desk has no reason to make them.
call("PUT", "/config/patch", {"LogSettings": {"EnableDiagnostics": False, "EnableSentry": False},
                              "AnnouncementSettings": {"AdminNoticesEnabled": False, "UserNoticesEnabled": False},
                              "PluginSettings": {"EnableMarketplace": False, "EnableRemoteMarketplace": False},
                              "EmailSettings": {"SendPushNotifications": False}}, token=tok)
st, _, team = call("POST", "/teams", {"name": "newsroom", "display_name": "Newsroom", "type": "I"}, token=tok)
if st not in (200, 201):
    team = call("GET", "/teams/name/newsroom", token=tok)[2]
c["team_id"] = team["id"]
for uid in (c["admin"]["id"], c["reporter"]["id"]):
    call("POST", f"/teams/{team['id']}/members", {"team_id": team["id"], "user_id": uid}, token=tok)
st, _, ch = call("POST", "/channels", {"team_id": team["id"], "name": "tips-desk", "display_name": "Tips desk",
                                       "type": "P", "purpose": "Files from sources. Opened by the Unburnt desk, never on a laptop."}, token=tok)
if st not in (200, 201):
    ch = call("GET", f"/teams/{team['id']}/channels/name/tips-desk", token=tok)[2]
c["channel_id"] = ch["id"]

st, _, bot = call("POST", "/bots", {"username": "unburnt", "display_name": "Unburnt desk",
                                    "description": "Opens tip files inside an NVIDIA OpenShell sandbox"}, token=tok)
if st not in (200, 201):
    bot = call("GET", "/users/username/unburnt", token=tok)[2]
    bot["user_id"] = bot["id"]
c["bot_user_id"] = bot["user_id"]
call("POST", f"/teams/{team['id']}/members", {"team_id": team["id"], "user_id": bot["user_id"]}, token=tok)
for uid in (c["reporter"]["id"], bot["user_id"]):
    call("POST", f"/channels/{ch['id']}/members", {"user_id": uid}, token=tok)
if "bot_token" not in c:
    st, _, t = call("POST", f"/users/{bot['user_id']}/tokens", {"description": "openclaw gateway"}, token=tok)
    assert st in (200, 201), f"bot token failed {st} {t}"
    c["bot_token"] = t["token"]
CREDS.write_text(json.dumps(c, indent=1))
os.chmod(CREDS, 0o600)
print("team", c["team_id"], "channel", c["channel_id"], "bot", c["bot_user_id"], "reporter", c["reporter"]["id"])
print("bot token saved to", CREDS)
