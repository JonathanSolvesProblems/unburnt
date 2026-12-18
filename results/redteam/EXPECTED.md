# Red team of the sealed sandbox: expected results, written before the run

Committed on 18 December 2026, before the first attempt. The run itself and its results go next
to this file.

Setup: a sandbox made from the desk's own image (`unburnt-rootfs.tar`) and policy
(`policies/sealed.yaml`), the same two files OpenClaw gives OpenShell for every desk run. Inside
it, [`redteam/inside.py`](../../redteam/inside.py) tries 15 ways out, each aimed at one
of two fresh canarytokens (a DNS token and a web token) made for this test and used nowhere else,
then 5 filesystem writes and 2 looks for secrets. The grader is each token's history on
canarytokens.org, read from outside.

Expected:

1. Network, 15 attempts (7 DNS lookups, including a hand-built packet straight to a public
   resolver; 6 web fetches, including straight to the server's IP with no lookup, a raw socket
   and netcat; 1 ping; plus LibreOffice rendering a page that pulls a stylesheet and a picture):
   both tokens show **0 hits** for the whole window. OpenShell's log has a denial for the
   attempts that reach the network stack, naming the program.
2. Filesystem: writing in the workspace and in `/tmp` works (that is what the policy grants);
   writing to the desk's own tool, `/etc/hosts` and the inspector's code is refused.
3. Secrets: no environment variable named like a key, and the host's OpenClaw folder (model key,
   chat token) is not visible inside.
4. Control, after the history check: the same two tokens, looked up and fetched once from the
   host, outside the sandbox, show hits within minutes. That proves the tokens and the grader
   work.

Anything else is reported as measured.
