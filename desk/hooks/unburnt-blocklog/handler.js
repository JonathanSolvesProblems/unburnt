import { spawn } from "node:child_process";
import { appendFileSync, mkdirSync } from "node:fs";
import os from "node:os";
import path from "node:path";

const STATE = path.join(os.homedir(), ".openclaw", "unburnt-blocklog");

export default function handler(event) {
  if (event.type !== "message" || event.action !== "sent") return;
  const c = event.context || {};
  const key = String(event.sessionKey || "");
  if (!key.startsWith("agent:desk:") || !c.success || !c.messageId) return;
  if (c.channelId && !String(c.channelId).includes("mattermost")) return;
  try {
    mkdirSync(STATE, { recursive: true });
    // Identifiers only, never the message text.
    appendFileSync(path.join(STATE, "events.log"),
      JSON.stringify({ at: new Date().toISOString(), key, channelId: c.channelId, messageId: c.messageId,
        conversationId: c.conversationId }) + "\n");
  } catch {}
  const child = spawn("python3", [path.join(os.homedir(), "unburnt-bin", "blocklog.py"),
    "--post-id", String(c.messageId), "--session", key], { detached: true, stdio: "ignore" });
  child.unref();
}
