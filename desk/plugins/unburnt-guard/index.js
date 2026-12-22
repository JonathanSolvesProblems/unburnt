// OpenClaw's side of the guard. See guard.js for what it closes and why.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { factsOf, linesFirst, problems, reported, stillStarting } from "./brief.js";
import { guardReply, hasAddress, restorePristine } from "./guard.js";

const HOME = path.join(os.homedir(), ".openclaw", "unburnt-guard");

function log(entry) {
  try {
    fs.mkdirSync(HOME, { recursive: true });
    fs.appendFileSync(path.join(HOME, "events.log"), JSON.stringify({ at: new Date().toISOString(), ...entry }) + "\n");
  } catch {}
}

const TOLD = path.join(HOME, "told"); // the state of the notes when the reporter last got a brief
const told = () => {
  try {
    return fs.readFileSync(TOLD, "utf8");
  } catch {
    return "";
  }
};
const CHECK = "Desk check:"; // starts what the guard tells the agent, so it is not mistaken for the reporter
const askedIn = (messages) => (messages ?? []).filter((m) => m?.role === "user")
  .map((m) => (typeof m.content === "string" ? m.content : (m.content ?? []).map((b) => b?.text ?? "").join("\n")))
  .filter((t) => !t.includes(CHECK)).join("\n");

export default {
  id: "unburnt-guard",
  name: "Unburnt guard",
  description: "Replies cannot fetch, host tools cannot open addresses, the sandbox cannot rewrite the desk's own instructions, and a brief is checked against the notes before it goes out.",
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

    // The last answer of a turn, before anyone sees it. Twice at most it goes back to the agent; after
    // that it goes out with the problem written under it (needs hooks.allowConversationAccess).
    // By conversation: a brief written for the night watch must not mark the reporter's own chat.
    const open = new Map();
    const lined = new Set(); // conversations sent back for the notes' own lines, once each
    const flat = (s) => String(s ?? "").replace(/\s+/g, " ").trim();
    const failedBrief = (key, text) => {
      if (open.has(key)) return key;
      // A brief from its own session can be delivered under the channel's name: then its words say whose it is.
      return [...open.keys()].find((k) => flat(text).length > 40 && open.get(k).said.includes(flat(text).slice(0, 200)));
    };
    const delivered = (mark, files) => {
      fs.writeFileSync(TOLD, mark);
      try {
        reported(workspace, files);
      } catch (e) {
        log({ guard: "brief", reported: String(e?.message ?? e) });
      }
    };
    api.on("before_agent_finalize", (event, ctx) => {
      if (!isDesk(event, ctx)) return;
      if (stillStarting(event.messages)) { // the first sandbox after a change to its image takes minutes, and a small model gives up
        log({ guard: "brief", sentBack: ["starting"] });
        const instruction = `${CHECK} nothing has failed. The sandbox was still being made when your command ran. Run the same command again now, and carry on with the skill from there.`;
        return { action: "revise", reason: instruction, retry: { instruction, idempotencyKey: "unburnt-starting", maxAttempts: 3 } };
      }
      const key = keyOf(event, ctx) ?? "";
      const facts = factsOf(workspace);
      const owed = Boolean(facts.mark) && facts.mark !== told();
      const first = owed && !lined.has(key) && linesFirst(facts);
      if (first) {
        lined.add(key);
        log({ guard: "brief", sentBack: ["unadvised"], what: facts.unadvised });
        const instruction = `${CHECK} ${first}`;
        return { action: "revise", reason: instruction, retry: { instruction, idempotencyKey: "unburnt-lines", maxAttempts: 1 } };
      }
      const asked = askedIn(event.messages);
      const found = problems(event.lastAssistantMessage, facts, { owed, asked });
      if (!found.length) {
        if (owed) delivered(facts.mark, facts.files);
        open.delete(key);
        lined.delete(key);
        return;
      }
      const why = found.map((p) => p.say).join("; ");
      const digest = found.some((p) => p.kind !== "number" && p.kind !== "file") ? facts.digest : "";
      open.set(key, { why, digest, asked, mark: owed ? facts.mark : null, said: flat(event.lastAssistantMessage) });
      log({ guard: "brief", sentBack: found.map((p) => p.kind), what: found.flatMap((p) => p.what) });
      const instruction = [
        `${CHECK} your answer was not sent to the reporter, because ${why}.`,
        digest && `What the tools found:\n${digest}`,
        "Write the whole brief again as your answer, in the order step 5 of the skill gives, with the MEDIA lines last."
        + " Copy numbers and file names from the notes or leave them out. No announcement and no word about this check: the reporter reads only what you write next.",
      ].filter(Boolean).join("\n\n");
      return { action: "revise", reason: instruction, retry: { instruction: "Your next message is the brief.", idempotencyKey: "unburnt-brief", maxAttempts: 2 } };
    }, { priority: -1000 });

    // OpenClaw sends the reply anyway if this handler fails, so a failure here has to cancel it.
    api.on("reply_payload_sending", (event, ctx) => {
      if (!isDesk(event, ctx)) return;
      try {
        check("before the reply");
        const key = event.payload?.text ? failedBrief(keyOf(event, ctx) ?? "", event.payload.text) : undefined;
        if (key !== undefined) { // sent although it did not pass: say so, and give the facts
          const was = open.get(key), facts = factsOf(workspace);
          // OpenClaw stops asking after three revisions in a run, so an answer after the third was never read.
          const again = flat(event.payload.text) !== was.said && problems(event.payload.text, facts, { owed: Boolean(was.mark), asked: was.asked });
          if (again) was.why = again.map((p) => p.say).join("; ");
          if (was.why) notices.push(`I could not get this brief right: ${was.why}. Check it against the notes.${was.digest ? ` What the tools found:_\n\n${was.digest}\n\n_End of the tools' list.` : ""}`);
          if (was.mark) delivered(facts.mark ?? was.mark, facts.files);
          open.delete(key);
          lined.delete(key);
        }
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
