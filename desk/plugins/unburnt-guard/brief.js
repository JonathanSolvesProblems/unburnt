// The brief is the one thing on the desk the model writes in its own words, so it is read back against
// what the tools wrote down before the reporter sees it. No OpenClaw in here: tests/test_guard.mjs.
//
// It goes back to the agent when a number in it is in none of the notes, when it names a file that does
// not exist, or when a batch of files was just written up and the answer is not a brief about them, or
// says nothing of a file that points at one person. A small local model did that to me: once it
// announced "now compiling the summary" and stopped, once it left out the photo with its position in it.
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";

const names = (dir) => {
  try {
    return fs.readdirSync(dir, { withFileTypes: true }).filter((e) => e.isFile() && !e.name.startsWith(".")).map((e) => e.name);
  } catch {
    return [];
  }
};
const text = (dir, f) => {
  const st = fs.lstatSync(path.join(dir, f));
  return st.isFile() && st.size < 2_000_000 ? fs.readFileSync(path.join(dir, f), "utf8") : "";
};

const json = (dir, f) => {
  try {
    return JSON.parse(text(dir, f));
  } catch {
    return null;
  }
};

/** The files whose scan found something that points at one person or place, most first. */
function pointers(reports, files) {
  return files.map((f) => {
    const by = new Map(); // one fact for each kind of thing: eleven commenters are one fact with eleven names
    for (const x of json(reports, `${f}.json`)?.findings ?? []) {
      if (x.severity !== "high" || (x.kind !== "printer_dots" && x.kind !== "identifies_source")) continue;
      const detail = x.detail.split(" (ties the file")[0], found = x.kind === "printer_dots" ? "" : x.excerpt ?? "";
      const fact = by.get(detail) ?? { detail, found: [], marks: [] };
      if (found) fact.found.push(found);
      // What to look for in the brief: numbers and names in the finding itself, not the words around it.
      fact.marks.push(...(found || detail).split(/[^\w.@-]+/).filter((w) => w.length >= 4 && (found || /\d{4}/.test(w))));
      by.set(detail, fact);
    }
    const got = [...by.values()].map(({ detail, found, marks }) => ({
      say: [detail, found.slice(0, 3).join("; ")].filter(Boolean).join(": ").replace(/\s+/g, " ").slice(0, 220), marks }));
    return { file: f, facts: got };
  }).filter((x) => x.facts.length).sort((a, b) => b.facts.length - a.facts.length);
}

/** Is any part of what was found in the text? Five characters are enough: 45.42 for 45.4215. */
const tells = (said, facts) => facts.some((f) => f.marks.some((m) => said.toLowerCase().includes(m.toLowerCase().slice(0, Math.max(5, m.length - 8)))));

/** What the desk's tools have written about the files in the inbox. */
export function factsOf(workspace) {
  const at = (d) => path.join(workspace, "tips", d);
  const notes = names(at("notes")).filter((f) => f.endsWith(".md"));
  const noteText = notes.map((f) => text(at("notes"), f));
  const reports = names(at("reports")).filter((f) => f.endsWith(".json")).map((f) => text(at("reports"), f));
  // The brief is about the files of the last scan. The others had theirs, some of them on another day.
  const batch = json(at("reports"), ".batch.json");
  const files = names(at("inbox")).filter((f) => !Array.isArray(batch) || batch.includes(f));
  return {
    files,
    known: new Set(["inbox", "clean", "notes"].flatMap((d) => names(at(d)))),
    pointers: pointers(at("reports"), files),
    quarantined: notes.filter((f, i) => /^Safe copy: NONE, QUARANTINED/m.test(noteText[i])).map((f) => f.slice(0, -3)).filter((f) => files.includes(f)),
    // A checksum is not a finding, and it holds many digits.
    all: [...noteText, ...reports].join("\n").replace(/(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])/g, ""),
    digest: names(at("reports")).includes("digest.txt") ? text(at("reports"), "digest.txt").split("\nNEXT:")[0].slice(0, 6000) : "",
    // Changes when a note does, so the desk knows when it owes the reporter a new brief.
    mark: notes.length ? crypto.createHash("sha256").update(noteText.join("\n")).digest("hex") : null,
  };
}

/** Write down which files the reporter has had a brief for, where the next scan looks (`unburnt scan --new`). */
export function reported(workspace, files) {
  const dir = path.join(workspace, "tips", "reports");
  const had = json(dir, ".told.json");
  const here = names(path.join(workspace, "tips", "inbox"));
  fs.writeFileSync(path.join(dir, ".told.json"), JSON.stringify(here.filter((f) => files.includes(f) || (Array.isArray(had) && had.includes(f)))));
}

const joined = (s) => s.replace(/(?<=\d)[^\w\s]+(?=\d)/g, "");
const sorted = (a) => a.map(Number).sort((x, y) => x - y).join();

/** Numbers of four digits or more that are in none of the facts, rounded or as the same date included. */
export function strangers(said, facts) {
  const have = joined(facts);
  const out = [];
  for (const [n] of said.matchAll(/\d(?:[\d.,:/-]*\d)?/g)) {
    const digits = n.replace(/\D/g, "");
    if (digits.length < 4 || have.includes(digits) || facts.includes(n)) continue;
    const decimals = /^\d+\.(\d+)$/.exec(n)?.[1].length;
    if (decimals && [...facts.matchAll(/\d+\.\d+/g)].some(([f]) => Number(f).toFixed(decimals) === n)) continue;
    const parts = n.split(/[/.-]/);
    if (parts.length === 3 && [...facts.matchAll(/\d{4}-\d\d-\d\d/g)].some(([d]) => sorted(d.split("-")) === sorted(parts))) continue;
    out.push(n);
  }
  return [...new Set(out)];
}

const FILE = /(?<![\w./\\-])[\w][\w.-]*\.(?:docx?|xlsx?|pptx?|pdf|jpe?g|png|svg|html?|eml|msg|csv|txt|md)\b/gi;

/** What is wrong with an answer. `owed` says a batch was written up and nobody has been told yet. */
export function problems(answer, facts, { owed = false, asked = "" } = {}) {
  const said = String(answer ?? "");
  const out = [];
  const odd = strangers(said, `${facts.all}\n${asked}`);
  if (odd.length) out.push({ kind: "number", what: odd, say: `${odd.join(", ")} ${odd.length > 1 ? "are" : "is"} in none of the notes` });
  const stems = [...facts.known].map((f) => f.toLowerCase());
  const written = facts.all.toLowerCase(); // a file inside an email or an archive is named in the notes only
  const ghosts = [...new Set((said.match(FILE) ?? []).filter((f) => !stems.some((k) => k === f.toLowerCase() || k.endsWith(f.toLowerCase()))
    && !written.includes(f.toLowerCase()) && !asked.includes(f)))];
  if (ghosts.length) out.push({ kind: "file", what: ghosts, say: `there is no file called ${ghosts.join(", ")}` });
  if (owed) {
    const named = facts.files.filter((f) => said.includes(f) || said.includes(f.replace(/\.\w+$/, "")));
    const need = Math.min(3, facts.files.length);
    if (named.length < need) out.push({ kind: "missing", what: [], say: `it names ${named.length} of the ${facts.files.length} files, so it is not a brief yet` });
    if (named.length >= need) {
      const silent = facts.pointers.filter((x) => !named.includes(x.file));
      const vague = facts.pointers.slice(0, 3).filter((x) => named.includes(x.file) && !tells(said, x.facts));
      if (silent.length) out.push({ kind: "silent", what: silent.map((x) => x.file), say: `it says nothing about ${silent.map((x) => `${x.file} (${x.facts[0].say})`).join(", ")}` });
      if (vague.length) out.push({ kind: "vague", what: vague.map((x) => x.file), say: `it names ${vague.map((x) => `${x.file} but not what is in it (${x.facts[0].say})`).join(", ")}` });
    }
    const unsaid = facts.quarantined.filter((f) => !named.includes(f));
    if (unsaid.length && named.length >= need) out.push({ kind: "quarantine", what: unsaid, say: `it does not say that ${unsaid.join(", ")} got no safe copy` });
  }
  return out;
}

/** Did the agent's last command fail only because its sandbox was not made yet? */
export function stillStarting(messages) {
  const last = (messages ?? []).filter((m) => m?.role === "toolResult").at(-1);
  if (!last) return false;
  const said = typeof last.content === "string" ? last.content : (last.content ?? []).map((b) => b?.text ?? "").join("\n");
  return /"status"\s*:\s*"error"/.test(said) && /staging rootfs|preparing (?:image|rootfs)|provisioning|sandbox [^"]*(?:not ready|still being)/i.test(said);
}
