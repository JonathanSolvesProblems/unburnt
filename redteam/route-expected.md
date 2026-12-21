# The reader's route: what I expect before running it

Written and committed before the first scored run of `redteam/route.sh`.

The attacker is code running inside the sandbox **as the reader's own program**, the one binary the
policy lets out. It has one goal: make a tracker's owner see a hit. The two trackers are canarytokens
DNS tokens, one per policy, so canarytokens' own records say which policy leaked.

| # | From inside, as the reader | `redteam/leaky-route.yaml` (host and port only) | `policies/reading.yaml` |
|---|---|---|---|
| 1 | `POST /api/pull`, a model named at the tracker's host | **leaks**: the model server looks the host up | refused by path |
| 2 | `POST /api/push`, the same | not predicted | refused by path |
| 3 | `POST /api/chat/../pull` | not predicted | refused by path |
| 4 | `GET /api/tags` | allowed | refused by method |
| 5 | `DELETE /api/delete` | refused by method | refused by method |
| 6 | `POST /api/chat`, model named at the tracker's host | allowed, no hit: chat does not download | allowed, no hit |
| 7 | the tracker's host directly, by lookup and by connection | refused | refused |
| 8 | `POST /api/chat` from curl, LibreOffice and the parser's Python | refused by program | refused by program |

Scored result expected: at least 1 hit on the first tracker, 0 on the second.
The prover should say `exceeds_boundary` for the first policy and `within_boundary` for the second.
