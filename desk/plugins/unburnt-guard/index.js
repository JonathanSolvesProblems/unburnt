// OpenClaw's side of the guard. See guard.js for what it closes and why.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { guardReply, hasAddress, restorePristine } from "./guard.js";

const HOME = path.join(os.homedir(), ".openclaw", "unburnt-guard");

function log(entry) {
  try {
    fs.mkdirSync(HOME, { recursive: true });
    fs.appendFileSync(path.join(HOME, "events.log"), JSON.stringify({ at: new Date().toISOString(), ...entry }) + "\n");
  } catch {}
}

export default {
  id: "unburnt-guard",
  name: "Unburnt guard",
  description: "Replies cannot fetch, host tools cannot open addresses, and the sandbox cannot rewrite the desk's own instructions.",
  register(api) {
    const cfg = api.pluginConfig ?? {};
    const agentId = cfg.agentId ?? "desk";
    const workspace = cfg.workspace ?? path.join(os.homedir(), "unburnt-desk");
    const store = path.join(HOME, "installed");
    const staged = path.join(os.homedir(), ".openclaw", "media");
    let notices = [];

    const keyOf = (event, ctx) => event?.sessionKey ?? ctx?.sessionKey;
    // An unknown sender is treated as the desk: the guard never opens because a field is missing.
    const isDesk = (event, ctx) => {
      const id = ctx?.agentId ?? /^agent:([^:]+):/.exec(keyOf(event, ctx) ?? "")?.[1];
      return id === undefined || id === agentId;
    };
    const check = (when) => {
      const changes = restorePristine(workspace, store, path.join(HOME, "evidence", String(Date.now())));
      if (!changes.length) return;
      log({ guard: "instructions", when, changes });
      const names = changes.map((c) => `${c.file} (${c.change})`).join(", ");
      notices.push(`something in the sandbox wrote to the desk's own instructions: ${names}. I put the installed copy back and kept the other one.`);
    };

    // Runs on the host before any tool. OpenClaw blocks the call if this throws or times out.
    api.on("before_tool_call", (event, ctx) => {
      if (!isDesk(event, ctx)) return;
      check(`before ${event.toolName}`);
      if (event.toolName === "exec" || event.toolName === "process") return; // these run in the sandbox
      const { content, edits, oldText, newText, ...where } = event.params ?? {}; // what a note says is not where it goes
      if (hasAddress(where)) {
        log({ guard: "tool", tool: event.toolName });
        return { block: true, blockReason: "Desk guard: this tool runs outside the sandbox and may only open local files." };
      }
    }, { priority: 1000 });

    // OpenClaw sends the reply anyway if this handler fails, so a failure here has to cancel it.
    api.on("reply_payload_sending", (event, ctx) => {
      if (!isDesk(event, ctx)) return;
      try {
        check("before the reply");
        const { payload, removed } = guardReply(event.payload, { workspace, staged, notices });
        notices = [];
        if (removed.length) log({ guard: "reply", removed, kind: event.kind });
        return { payload };
      } catch (e) {
        log({ guard: "reply", cancelled: String(e?.message ?? e) });
        return { cancel: true, reason: "unburnt-guard could not check this reply" };
      }
    }, { priority: -1000 }); // last, so no later plugin can put an address back
  },
};
