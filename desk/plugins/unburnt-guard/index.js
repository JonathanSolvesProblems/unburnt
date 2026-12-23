// OpenClaw's side of the guard. See guard.js for what it closes and why.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { factsOf, linesFirst, mend, notesFirst, problems, reported, stillStarting } from "./brief.js";
import { allowedAttachment, guardReply, hasAddress, restorePristine } from "./guard.js";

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
// A turn OpenClaw broke off reaches the chat as an error, in words meant for somebody who can start another turn:
// "Repetitive output stopped. Shorten or rephrase your request before retrying." (L9). /stop is not an error.
const brokeOff = (payload, said) => Boolean(said) && (payload?.isError || /^\W*(?:Repetitive output stopped|OpenClaw stopped this turn)\b/.test(said))
  && !/\baborted\b(?! by compaction)|\bcancell?ed\b|_Desk guard: /i.test(said);
// And a turn that ended with nothing said, which OpenClaw reports as an ordinary message (L13, while the scan was still running).
const saidNothing = (said) => /^\W*(?:No answer was returned\. Ask again|The model reached its output token limit before generating an answer)\b/.test(said) && !/_Desk guard: /.test(said);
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

    // The last answer of a turn, before anyone sees it (needs hooks.allowConversationAccess).
    //
    // OpenClaw lets this hook ask for another pass, and I used that until 22 December. It does nothing
    // once a command has run in the turn ("requested revision after potential side effects; not
    // rewinding"), and on this desk one always has: the pass was granted in my drill, whose stand-in
    // model runs no commands, and in no real run. So the answer is held back instead, and the agent is
    // woken in the same conversation, the way a finished background command wakes it.
    const LIMIT = { starting: 3, notes: 3, lines: 1, brief: 2, broken: 2 }; // times it is woken for each, until a brief goes out
    // By conversation: a brief written for the night watch must not mark the reporter's own chat.
    const last = new Map(); // what was made of the latest answer
    const woken = new Map(); // how often, and for what
    const ended = new Map(); // the last turn that came to an answer: an error after that is about a tool, not the turn
    const flat = (s) => String(s ?? "").replace(/\s+/g, " ").trim();
    const delivered = (key, facts) => {
      woken.delete(key);
      last.delete(key);
      fs.writeFileSync(TOLD, facts.mark);
      try {
        reported(workspace, facts.files);
      } catch (e) {
        log({ guard: "brief", reported: String(e?.message ?? e) });
      }
    };
    /** Have the agent answer again. False when it has been asked often enough, or cannot be woken. */
    const wake = (key, kind, instruction) => {
      const n = woken.get(key) ?? {};
      // A night-watch run is over once it has answered, and OpenClaw wakes nothing in it.
      if (!key || (n[kind] ?? 0) >= LIMIT[kind] || /:cron:/.test(key)) return false;
      try {
        const turn = api.runtime.system.enqueueSessionEvent(`${CHECK} ${instruction}`, { agentId, sessionKey: key });
        turn.settled.then((r) => log({ guard: "brief", woken: kind, status: r.status, delivered: r.delivered, error: r.error }), () => {});
      } catch (e) {
        log({ guard: "brief", woken: kind, error: String(e?.message ?? e) });
        return false;
      }
      woken.set(key, { ...n, [kind]: (n[kind] ?? 0) + 1 });
      return true;
    };
    api.on("before_agent_finalize", (event, ctx) => {
      if (!isDesk(event, ctx)) return;
      const key = keyOf(event, ctx) ?? "";
      const answer = { said: flat(event.lastAssistantMessage), run: event.runId ?? ctx?.runId };
      ended.set(key, answer.run);
      const hold = (kind, what, instruction) => {
        const held = wake(key, kind, instruction);
        log({ guard: "brief", [held ? "sentBack" : "letGo"]: what });
        if (held) last.set(key, { ...answer, held });
        return held;
      };
      // The first sandbox after a change to its image takes minutes, and a small model gives up.
      if (stillStarting(event.messages) && hold("starting", ["starting"],
        "nothing has failed. The sandbox was still being made when your command ran. Run the same command again now, and carry on with the skill from there.")) return;
      const facts = factsOf(workspace);
      const early = notesFirst(facts);
      if (early) {
        if (!hold("notes", ["unwritten", ...facts.unwritten], early)) last.set(key, { ...answer, unwritten: facts.unwritten.length });
        return;
      }
      const owed = Boolean(facts.mark) && facts.mark !== told();
      const first = owed && linesFirst(facts);
      if (first && hold("lines", ["unadvised", ...facts.unadvised], first)) return;
      const asked = askedIn(event.messages);
      const found = problems(event.lastAssistantMessage, facts, { owed, asked });
      const fix = owed ? mend(event.lastAssistantMessage, facts, found) : null;
      const digest = found.some((p) => p.kind !== "number" && p.kind !== "file") ? facts.digest : "";
      const why = found.map((p) => p.say).join("; ");
      if (found.length && !fix && hold("brief", found.map((p) => p.kind), [
        `your answer was not sent to the reporter, because ${why}.`,
        digest && !(owed && facts.draft) && `What the tools found:\n${digest}`,
        (!owed ? "Answer the reporter again." : facts.draft ? "Your answer now is the brief below, as `unburnt notes` laid it out: send it as it stands, or say a thing better where you know better."
          : "Write the whole brief again as your answer, in the order step 5 of the skill gives, with the MEDIA lines last.")
        + " Copy numbers and file names from the notes or leave them out. No announcement and no word about this check: the reporter reads only what you write next.",
        owed && facts.draft,
      ].filter(Boolean).join("\n\n"))) return;
      if (!found.length) {
        if (owed) delivered(key, facts);
        last.delete(key);
        woken.delete(key);
        return;
      }
      if (fix) fix.why = found.filter((p) => p.cut).map((p) => p.say).join("; ");
      if (fix) log({ guard: "brief", mended: found.map((p) => p.kind), what: found.flatMap((p) => p.what), cut: fix.cut.length, added: fix.add.length });
      last.set(key, { ...answer, fix, why, digest, facts: owed ? facts : null });
    }, { priority: -1000 });

    /** One message on its way out: null when it is held back, else what may go. */
    const outgoing = (payload, { key: own = "", run, kind }) => {
      check("before the reply");
      const text = flat(payload?.text);
      const same = (was) => text && (was.said === text || (text.length > 40 && was.said.includes(text.slice(0, 200))));
      // A brief from its own session can be delivered under the channel's name: then its words say whose it is.
      const key = last.has(own) ? own : [...last.keys()].find((k) => same(last.get(k)));
      const was = last.get(key);
      const under = (said, list) => { payload = { ...payload, text: [payload.text, `_Desk guard: ${said}_${list ? `\n${list}` : ""}`].filter(Boolean).join("\n\n") }; };
      // An automation's messages come through the second hook only, where the mark of an error is lost: then the words tell.
      const broke = saidNothing(text) ? !(was?.held && run && run === was.run)
        : kind === "message" ? brokeOff({}, text) : kind === "final" && run && run !== was?.run && run !== ended.get(own) && brokeOff(payload, text);
      if (broke) {
        const facts = factsOf(workspace), digest = facts.mark && facts.mark !== told() ? facts.digest : "";
        const held = wake(own, "broken", [
          `your last turn broke off before you had answered ("${text.slice(0, 120)}"). The reporter has not seen that, and nothing is lost: the files, the reports and the notes are as you left them.`,
          "If a command of yours is still running, answer NO_REPLY and wait for it. Otherwise carry on with the skill from the step you were at, and keep every message short.",
        ].join(" "));
        log({ guard: "brief", [held ? "sentBack" : "letGo"]: ["broken"], said: text.slice(0, 200) });
        if (held) {
          last.set(own, { said: text, run, held });
          return null;
        }
        under(`the agent broke off before it had finished.${digest ? " Its notes and safe copies are in tips/notes and tips/clean. What the tools found:" : ""}`, digest);
        last.delete(key);
      } else if (was?.held && (same(was) || (run && run === was.run))) {
        return null;
      } else if (was && !was.held && text && !payload?.isError) {
        if (was.unwritten) under(`the agent never wrote the notes for ${was.unwritten} of the files, so nothing has checked this answer. What the tools found is in tips/reports.`);
        const rows = was.fix?.add.map((l) => `- ${l}`).join("\n");
        if (was.fix?.cut.length) {
          const gone = new Set(was.fix.cut.map(flat));
          payload = { ...payload, text: payload.text.split("\n").filter((l) => !gone.has(flat(l))).join("\n") };
          under(`I took ${gone.size} line${gone.size > 1 ? "s" : ""} out of this brief, because ${was.fix.why}.${rows ? " From the tools' notes instead:" : ""}`, rows);
        } else if (was.fix) under("the agent left this out, so I add it from the tools' notes.", rows);
        else if (was.why && was.facts?.draft) { // a brief that is right, instead of a wrong one with a warning under it
          payload = { ...payload, text: `${was.digest || was.facts.digest}\n\n_Desk guard: this is the brief as the tools laid it out. The agent's own had something in it that I could not mend: ${was.why}._` };
        } else if (was.why) under(`I could not get this brief right: ${was.why}. Check it against the notes.${was.digest ? " What the tools found:" : ""}`, was.digest);
        if (was.facts) delivered(key, was.facts);
        else last.delete(key);
      }
      const out = guardReply(payload, { workspace, staged, notices });
      notices = [];
      if (out.removed.length) log({ guard: "reply", removed: out.removed, kind });
      return out.payload;
    };
    // OpenClaw sends the message anyway if one of these two fails, so a failure here has to cancel it.
    const failed = (e) => {
      log({ guard: "reply", cancelled: String(e?.message ?? e) });
      return "unburnt-guard could not check this reply";
    };
    // Last (-1000), so no later plugin can put an address back.
    api.on("reply_payload_sending", (event, ctx) => {
      if (!isDesk(event, ctx)) return;
      try {
        const payload = outgoing(event.payload, { key: keyOf(event, ctx), run: event.runId, kind: event.kind });
        return payload ? { payload } : { cancel: true, reason: "unburnt-guard asked the agent for this answer again" };
      } catch (e) {
        return { cancel: true, reason: failed(e) };
      }
    }, { priority: -1000 });
    // An answer to a message in the chat goes through the hook above. What an automation posts does not, and the
    // night watch is one: until 22 December its briefs went out unread, pictures and all. Everything goes
    // through this hook, a second time for an answer in the chat, but it can change the words only.
    api.on("message_sending", async (event, ctx) => {
      if (!isDesk(event, ctx)) return;
      try {
        const files = event.metadata?.mediaUrls ?? [];
        const stray = files.filter((m) => !allowedAttachment(m, workspace, undefined, staged));
        const payload = outgoing({ text: event.content, ...(stray.length ? { mediaUrls: files } : {}) }, { key: keyOf(event, ctx), run: ctx?.runId, kind: "message" });
        if (!payload) return { cancel: true, cancelReason: "unburnt-guard asked the agent for this answer again" };
        if (!stray.length) return payload.text === event.content ? undefined : { content: payload.text };
        // A file that may not go stops the message, so the words go by themselves.
        const { sendText } = await api.runtime.channel.outbound.loadAdapter(ctx.channelId);
        await sendText({ cfg: api.runtime.config.current(), to: event.to, text: payload.text, accountId: ctx.accountId, threadId: event.threadId, replyToId: event.replyToId });
        return { cancel: true, cancelReason: "unburnt-guard sent the words without the files" };
      } catch (e) {
        return { cancel: true, cancelReason: failed(e) };
      }
    }, { priority: -1000 });
  },
};
