---
name: unburnt-blocklog
description: "After the desk agent replies in Mattermost, post what OpenShell blocked during that run in the same thread"
metadata:
  { "openclaw": { "events": ["message:sent"], "requires": { "bins": ["python3", "openshell"] } } }
---

# Unburnt block log

The desk agent opens tip files inside an OpenShell sandbox with no network. It cannot see
what OpenShell refused on its behalf, so its notes cannot say. This hook runs on the gateway
host: when a reply from an `agent:desk:` session lands in Mattermost, it starts
`~/unburnt-bin/blocklog.py`, which waits for the rest of the reply, reads OpenShell's OCSF log,
matches each denied connection to the file being rendered at that moment, and posts one table
in the same thread. It posts once per thread unless new denials appear.

It reads no message content. Errors go to `~/.openclaw/unburnt-blocklog/errors.log`.
