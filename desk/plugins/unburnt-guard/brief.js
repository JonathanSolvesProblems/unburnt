// The brief is the one thing on the desk the model writes in its own words, so it is read back against
// what the tools wrote down before the reporter sees it. No OpenClaw in here: tests/test_guard.mjs.
//
// Something can be left out: a file that points at one person, what was found in it, which files would
// have called home. Something can be wrong: a number that is in none of the notes, a file that does not
// exist, advice to look for the source or to quote what points at them. The tools know the facts, so the
// desk puts both right itself (`mend`): it adds the first under the brief and cuts the lines with the
// second, and says so. It used to ask the model instead. In a replay on 22 December the small one was asked
// three times about one bad line, and kept it three times. When the answer is no brief at all, or has the
// brief in it twice, or has too much wrong with it, the agent is asked again (index.js).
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

// A name with bytes that are not letters in UTF-8, or with characters nobody can see, written out the way
// `unburnt` writes it (sandbox/unburnt/contents.py: shown, key), so that both sides mean the same file.
const strict = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true });
const ODD = /[\u0000-\u001f\u007f-\u009f\u200e\u200f\u2028-\u202e\u2066-\u2069]/g;
export function shown(bytes) {
  let out = "";
  for (let i = 0, n; i < bytes.length; i += n) {
    let letter = null;
    for (n = 1; n <= 4 && letter === null; n++) {
      try {
        letter = strict.decode(bytes.subarray(i, i + n));
      } catch {
        // not a letter yet
      }
    }
    n = letter === null ? 1 : n - 1;
    out += letter ?? `\\x${bytes[i].toString(16).padStart(2, "0")}`;
  }
  return out.replace(ODD, (c) => `\\u${c.charCodeAt(0).toString(16).padStart(4, "0")}`);
}
export const key = (n) => (Buffer.byteLength(n) <= 180 ? n : `${[...n].slice(0, 40).join("")}~${crypto.createHash("sha256").update(n).digest("hex").slice(0, 8)}`);
const arrived = (dir) => {
  try {
    return fs.readdirSync(dir, { withFileTypes: true, encoding: "buffer" }).filter((e) => e.isFile()).map((e) => shown(e.name)).filter((n) => !n.startsWith("."));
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
    const all = json(reports, `${key(f)}.json`)?.findings ?? [];
    const read = all.some((x) => x.kind === "printer_dots" && /serial/.test(x.detail)); // then the pages where the dots were not read add nothing
    for (const x of all) {
      if (read && x.kind === "printer_dots" && !/serial/.test(x.detail)) continue;
      if (x.severity !== "high" || (x.kind !== "printer_dots" && x.kind !== "identifies_source")) continue;
      const detail = x.detail.split(" (ties the file")[0], found = x.kind === "printer_dots" ? "" : x.excerpt ?? "";
      const fact = by.get(detail) ?? { detail, found: [], marks: [] };
      if (found) fact.found.push(found);
      // What to look for in the brief: numbers and names in the finding itself, not the words around it.
      fact.marks.push(...(found || detail).split(/[^\w.@-]+/).filter((w) => w.length >= 4 && (found || /\d{4}/.test(w))));
      by.set(detail, fact);
    }
    const got = [...by.values()].map(({ detail, found, marks }) => ({ detail, found,
      say: [detail, found.slice(0, 3).join("; ")].filter(Boolean).join(": ").replace(/\s+/g, " ").slice(0, 220), marks }));
    return { file: f, facts: got };
  }).filter((x) => x.facts.length).sort((a, b) => b.facts.length - a.facts.length);
}

/** The files whose words a model on this computer found to point at the source, and which words. */
const telling = (reports, files) => files.map((f) => {
  const sure = (json(reports, `${key(f)}.read.json`)?.passages ?? []).find((q) => q?.sure && q.quote);
  return { file: f, facts: sure ? [{ say: `its words point to the source: "${String(sure.quote).slice(0, 160)}"` }] : [] };
}).filter((x) => x.facts.length);

/** The files that would have called home the moment they were opened. */
const callers = (reports, files) => files.filter((f) => (json(reports, `${key(f)}.json`)?.findings ?? []).some((x) => x.kind === "call_home" && x.severity === "high"));

// "The printer's name" says enough, and keeps the name itself out of the chat.
const KINDS = [
  [/\bGPS\b|position/i, /\bGPS\b|position|location|coordinates/i],
  [/print/i, /\bprint/i],
  [/serial/i, /\bserial/i],
  [/edited|commented|author|photographer|person|creator|owner|modified by/i, /\bcomment(?:er|or|ed)|comment author|\bauthor|\bphotographer|\beditor|\bedited by|\bowner|\bname(?:s|d)?\b/i],
  [/message|\bfrom\b|\bsent\b/i, /\baddress|\bsender|\brecipient|\bfrom:/i],
];
/** Is what was found in the text, or what kind of thing it is? Five characters are enough: 45.42 for 45.4215. */
const tells = (said, facts) => facts.some((f) => f.marks.some((m) => said.toLowerCase().includes(m.toLowerCase().slice(0, Math.max(5, m.length - 8))))
  || KINDS.some(([found, word]) => found.test(f.detail) && word.test(said)));

/** One of the desk's folders, or null when the sandbox put a link in its place: this runs outside the sandbox. */
function folder(workspace, d) {
  try {
    const real = path.join(fs.realpathSync(workspace), "tips", d);
    return fs.realpathSync(real) === real ? real : null;
  } catch {
    return null;
  }
}

/** What the desk's tools have written about the files in the inbox. */
export function factsOf(workspace) {
  const at = (d) => folder(workspace, d);
  const notes = names(at("notes")).filter((f) => f.endsWith(".md"));
  const noteText = notes.map((f) => text(at("notes"), f));
  const reports = names(at("reports")).filter((f) => f.endsWith(".json")).map((f) => text(at("reports"), f));
  // The brief is about the files of the last scan. The others had theirs, some of them on another day.
  const batch = json(at("reports"), ".batch.json");
  const files = arrived(at("inbox")).filter((f) => !Array.isArray(batch) || batch.includes(f));
  // The list `unburnt notes` made and, once every note is written, the brief it laid out under its last line.
  const [digest, next = ""] = names(at("reports")).includes("digest.txt") ? text(at("reports"), "digest.txt").split(/\nNEXT:(.*)/s) : [""];
  const draft = /^ every note is written\b.*\n([^]+)/.exec(next)?.[1].trim().slice(0, 12000) ?? "";
  return {
    files,
    known: new Set([...arrived(at("inbox")), ...["clean", "notes"].flatMap((d) => names(at(d)))]),
    pointers: pointers(at("reports"), files),
    telling: telling(at("reports"), files),
    callers: callers(at("reports"), files),
    // Files that were scanned and never written up. A note ends with the checksum of the file it is about.
    unwritten: files.filter((f) => {
      const sha = json(at("reports"), `${key(f)}.json`)?.sha256;
      return sha && !noteText[notes.indexOf(`${key(f)}.md`)]?.includes(sha);
    }),
    // Files whose note has no word from the agent on what to do with them.
    unadvised: files.filter((f) => notes.includes(`${key(f)}.md`) && !/\nWhat to do: \S/.test(noteText[notes.indexOf(`${key(f)}.md`)])),
    advice: new Map(files.map((f) => [f, /\nWhat to do: (\S.*)/.exec(noteText[notes.indexOf(`${key(f)}.md`)] ?? "")?.[1]])),
    quarantined: files.filter((f) => /^Safe copy: NONE, QUARANTINED/m.test(noteText[notes.indexOf(`${key(f)}.md`)] ?? "")),
    // A checksum is not a finding, and it holds many digits.
    all: [...noteText, ...reports].join("\n").replace(/(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])/g, ""),
    // What a reporter is shown when the agent fails.
    digest: draft ? draft.replace(/^MEDIA:.*\n?/gm, "").trim() : digest.slice(0, 6000),
    draft,
    // Changes when a note does, so the desk knows when it owes the reporter a new brief.
    mark: notes.length ? crypto.createHash("sha256").update(noteText.join("\n")).digest("hex") : null,
  };
}

/** Write down which files the reporter has had a brief for, where the next scan looks (`unburnt scan --new`). */
export function reported(workspace, files) {
  const dir = folder(workspace, "reports");
  if (!dir) return;
  const had = json(dir, ".told.json");
  const here = arrived(folder(workspace, "inbox"));
  // A new file, then renamed over the old one: never written through a link, and never half written.
  const made = path.join(dir, `.told-${crypto.randomUUID()}`);
  fs.writeFileSync(made, JSON.stringify(here.filter((f) => files.includes(f) || (Array.isArray(had) && had.includes(f)))), { flag: "wx" });
  fs.renameSync(made, path.join(dir, ".told.json"));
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
    // "41/212" for "41 of 212", "03/07/09" for three files, "01-10" for ten.
    if (/^\d{1,3}-\d{1,3}$/.test(n)) continue;
    if (/^\d{1,3}(?:[/-]\d{1,3})+$/.test(n) && n.split(/[/-]/).every((p) => new RegExp(`(?<!\\d)${p}(?!\\d)`).test(facts))) continue;
    // A position written as one: "45.4215,-75.6972".
    const pair = n.split(/[,/]-/);
    if (pair.length === 2 && pair.every((p) => p.replace(/\D/g, "").length >= 4) && !strangers(pair.join(" and "), facts).length) continue;
    const parts = n.split(/[/.-]/);
    if (parts.length === 3 && [...facts.matchAll(/\d{4}-\d\d-\d\d/g)].some(([d]) => sorted(d.split("-")) === sorted(parts))) continue;
    out.push(n);
  }
  return [...new Set(out)];
}

// The same rules as sandbox/unburnt/notes.py keeps for the line in each note: "identify the sender" is an order to go
// after the source, "ask the source for a clean copy" sends them back to where they can be seen, and "Quote", with
// nothing after it, sends the whole file out.
const HUNT = /^(?:(?:please|then|and|also|first|next|now|try to|you should|you must|the reporter should|need to)\s+)*(?:investigate|identify|trace|track down|unmask|look up|find out|work out|determine|establish|verify|confirm|check)\s+(?:(?!with\b|from\b|by\b|before\b|in\b|that\b|whether\b|if\b)\w[\w'\u2019-]*\s+){0,3}(?:who(?!\s+else)\b|whose\b|source\b(?!\s+of\b|['\u2019]s\s+(?:claims?|figures?|account|story|words))|sender|identity|author|employee|leaker|whistle-?blower)/i;
const THING = String.raw`\b(?:cop(?:y|ies)|versions?|originals?|scans?|files?|photos?|pictures?|images?|documents?|documentation|records?|data|figures?|evidence|forms?|paperwork|materials?|print-?outs?|e-?mails?|reports?|spreadsheets?|logs?|metadata)\b`;
const GAP = String.raw`(?:(?!(?<!-)\b(?:who|whether|if|which|when|why|how|what|where|about|of|on|in|before|permission|consent|context|clarif\w*|expla\w*|approval|confirm\w*|verify|stop|not|never|delete|destroy|keep)\b(?!-))[^.;:])*?`;
const FETCH = new RegExp(String.raw`\b(?:ask|tell|have|get|request|urge)(?:ing)?\s+(?:the\s+|your\s+|our\s+)?(?:original\s+)?(?:source|sender|them|him|her)\s+(?:(?:for|to|(?=provide|send|share|make|scan))\b${GAP}${THING}`
  + String.raw`|(?:if|whether)\s+(?:they|he|she)\s+(?:\w+\s+){1,4}?(?:share|provide|send|get|obtain|scan|photograph|print|hand over|pass on|supply|forward|make)\b${GAP}(?:${THING}|\b(?:complaints?|letters?|memos?|minutes)\b)`
  + String.raw`|(?:if|whether)\s[^.;]*?${THING}[^.;]*?\b(?:can|could|may|might)\s+be\s+(?:shared|provided|sent|reviewed|obtained|seen|copied|scanned|supplied|made available)\b)`, "i");
// "Ask Priya in the lab for the paper forms" stood in a handover note, and in L11 the small model passed it on as advice.
const INSIDER = /\b(?:[Aa]sk|[Cc]all|[Pp]hone|[Mm]essage|[Cc]ontact|[Ee]-?mail|[Rr]each out to|[Gg]et in touch with|(?:[Cc]heck|[Cc]onfirm|[Vv]erify|[Ff]ollow up|[Ss]peak|[Tt]alk|[Mm]eet)(?: [\w-]+){0,4}? (?:with|to)) (?:(?:Mr|Mrs|Ms|Mx|Dr|Prof)\.? )?(?!(?:Legal|Editorial|Security|The|Your|Our)\b)([A-Z][\w\u2019'-]+)(?![^.;]*\bfor (?:a )?comment\b)/g;
const insider = (line, facts) => [...line.replace(/"[^"]*"|\u201c[^\u201d]*\u201d/g, (q) => "_".repeat(q.length)).matchAll(INSIDER)]
  .filter((m) => new RegExp(`\\b${m[1]}\\b`).test(facts) && !/(?:\bnot|n't|\bnever|\bwithout|\bavoid|\bto) $|['\u2018]$/.test(line.slice(0, m.index)));
const QUOTE = /^(?:(?:safe|ok|okay|fine|free|you|can|may|it|is|be|to)\s+)*(?:quote|publish|print)(?:d|ed)?(?:\s*(?:\/|or|and|,)\s*paraphrase)?(?:\s+(?:as needed|if needed|sparingly|carefully|cautiously|freely|directly|it|this|with care|with caution))*$/i;
const SAFE = /\b(?:safe|fine|ok|okay|free) to (?:quote|publish|print|share|use|cite)\b|\b(?:no|low|little|minimal|not an?|not|without)\s(?:[\w-]+\s){0,3}risk\b/i;
const promises = (c) => {
  const m = SAFE.exec(c);
  return Boolean(m) && !/\b(?:only|except|apart from|other than)\b/i.test(c) && !/\b(?:not|isn't|never|nothing|hardly)\s+(?:\w+\s+)?$/i.test(c.slice(0, m.index));
};
// "Publish the printer's serial number", "you can name Dana Whitfield": an order to send out what points at the source.
// The same rule, word for word, as `gives` in sandbox/unburnt/notes.py, and tests/test_guard.mjs reads both.
const SEND = "quote|publish|print|cite|share|repeat|mention|include|name|credit|attribute|identify|state|give|reveal|disclose|reproduce|report|list|post|run|use|say|write|thank|describe|add|keep|refer to|highlight|feature|lead with|open with|start with";
const SENT = "quoted|published|printed|cited|shared|repeated|mentioned|included|named|credited|attributed|identified|stated|given|revealed|disclosed|reproduced|reported|listed|posted|used|said|written|thanked|described|added|kept";
const SENDS = new RegExp(String.raw`(?:^|\b(?:and|or|then|also|please|to|can|may|should|could|must|you|just|only|even|safely|freely|always|first|next|now|reporter|they|we|instead)\s+)(?:${SEND})\b(?!\s+(?:out|away|of|is|are|was|were|date|time)\b|['\u2019])`
  + String.raw`|\b(?:can|may|should|could|must|to|will|is safe to|are safe to)\s+be\s+(?:\w+ly\s+)?(?:${SENT})\b`, "gi");
const NAY = /\b(?:not|never|no|avoid|without|before|unless|instead of|rather than|refrain\w*|except|minus|whether|if|hold|hid\w*|remov\w*|protect\w*|withh\w*|omit\w*|mask\w*|strip\w*|redact\w*|blur\w*|crop\w*|delet\w*|leav\w+|left out|out of|private|secret|confidential|back)\b|n['\u2019]t\b/i;
const BUT = /\b(?:unless|until|only (?:after|if|when|with)|once|after|if|removed|redacted|blurred|masked|covered|left out|kept out|stripped|cropped|hidden|private|secret|confidential|to (?:yourself|the desk)|in the notes?)\b/i;
const EAGER = /\b(?:do not|don['\u2019]t|never|no need to|without)\s+(?:hesitat\w+|forget\w*|fail\w*|wait\w*|delay\w*|worry\w*|fear)\b/gi;
const PRAISE = /\b(?:useful|helpful|newsworthy|valuable|interesting|worth (?:quoting|publishing|mentioning|naming|using|including|a mention)|adds? (?:colou?r|weight|credibility|context|detail))\b/i;
const CALLED = [
  [/\bGPS\b|location/i, /\b(?:GPS|locations?|coordinates?|positions?|latitude|longitude|where (?:it|the \w+) was taken)\b/gi],
  [/dots?\b|serial/i, /\bserials?\b|\bprint(?:ing|er)['\u2019]?s? (?:time|date|id|identity|number|details?|model|name)\b|\b(?:time|date) (?:of printing|it was printed)\b/gi],
  [/printer the sender|name of the printer/i, /\bprinter['\u2019]?s? name\b|\bname of the printer\b/gi],
  [/message says|\bfrom\b|\bsent\b/i, /\bsenders?\b|\baddress(?:es)?\b|\bidentity\b|\be-?mail address\b|\bwho (?:sent|wrote)\b|\bemployee\b/gi],
  [/watermark/i, /\bwatermarks?\b/gi],
  [/owner|person|author|photographer|edited|commented|creator|last(?:SavedBy|ModifiedBy)|account/i, /\bnames?\b|\b(?:owner|author|photographer|editor|commenter|reviewer|colleague|employee|sender|person|people|staff|user|creator)s?\b|\baccounts?\b/gi],
];
const PERSON = /\bfrom\b|owner|person|author|photographer|edited|commented|creator|account|saved/i;
export function gives(clause, facts) {
  const part = clause.replace(EAGER, "");
  const orders = [...part.matchAll(SENDS)], praise = PRAISE.test(part);
  if (!orders.length && !praise) return false;
  return facts.some(({ detail, found = [] }) => {
    const said = found.join(" ");
    const names = PERSON.test(detail) ? (said.match(/\p{L}{3,}/gu) ?? []).filter((w) => /^\p{Lu}/u.test(w) && !/^(?:the|and|users|home)$/i.test(w)) : [];
    const numbers = joined(`${detail} ${said}`);
    const spots = [
      ...names.flatMap((n) => [...part.matchAll(new RegExp(`(?<![\\p{L}\\d_])${n}(?![\\p{L}\\d_])`, "gu"))].map((m) => m.index)),
      ...[...part.matchAll(/\d(?:[\d.,:/-]*\d)?/g)].filter(([n]) => {
        const d = n.replace(/\D/g, "");
        return (d.length >= 5 || (n.includes(".") && d.length === 4)) && (numbers.includes(d) || (n.includes(".") && numbers.includes(d.slice(0, 5))));
      }).map((m) => m.index),
      ...CALLED.filter(([kind]) => kind.test(detail)).flatMap(([, called]) => [...part.matchAll(called)].map((m) => m.index)),
    ];
    return spots.some((at) => (praise && !NAY.test(part)) || orders.some((o) => {
      const end = o.index + o[0].length, until = Math.max(end, at);
      return !NAY.test(part.slice(0, until)) && !BUT.test(part.slice(until)) && !/\b(?:because|since|as|which|that|while|so)\b/i.test(part.slice(end, Math.max(end, at)).replace(/^\s*that\b/, ""));
    }));
  });
}
export const clauses = (line) => line.split(/\n|(?<!\b[A-Z])[.;:,|](?=\s|$)(?!(?<=\d,)\s-?\d)|\bbut\b|\s[-\u2013\u2014]\s/).map((c) => c.replace(/[*_`]/g, "").replace(/^[\s\d.)-]+/, "").trim()).filter(Boolean);
const MARK = /<\|[a-z_]+\|?>|<[a-z_]+\|>/i;

/** A file's name as people shorten it: without its ending, unless that leaves almost nothing. */
const short = (f) => (f.replace(/\.\w+$/, "").length >= 4 ? f.replace(/\.\w+$/, "") : f);

/** What the text says of each file: from where it is named to the next file. Being one name in a list says nothing. */
function saidOf(said, files) {
  const about = new Map(files.map((f) => [f, ""]));
  let now = null;
  for (const line of said.split("\n").filter((l) => !l.startsWith("MEDIA:"))) {
    const at = files.flatMap((f) => [...line.matchAll(new RegExp(short(f).replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "g"))].map((m) => ({ f, from: m.index, to: m.index + m[0].length })))
      .sort((a, b) => a.from - b.from);
    const gaps = at.slice(1).map((m, n) => line.slice(at[n].to, m.from).replace(/^\.\w+/, "").length);
    if (at.length > 2 && gaps.filter((g) => g < 8).length > gaps.length / 2) {
      now = null;
      continue;
    }
    if (now) about.set(now, `${about.get(now)}\n${line.slice(0, at[0]?.from)}`);
    at.forEach((m, n) => about.set(m.f, `${about.get(m.f)}\n${line.slice(m.to, at[n + 1]?.from).replace(/^\.\w+/, "")}`));
    now = at.at(-1)?.f ?? now;
  }
  return about;
}

/** Is the answer in there twice? A small model once wrote it, leaked its own end mark, and wrote it again. */
function twice(said) {
  const parts = said.split(new RegExp(MARK, "gi")).filter((p) => p.trim().length > 200);
  const lines = said.split("\n").map((l) => l.trim()).filter((l) => l.length > 40 && !l.startsWith("MEDIA:"));
  return parts.length > 1 || (lines.length > 5 && lines.length - new Set(lines).size > lines.length / 3);
}

/** Does the text name this file: whole, without its ending, by the number it starts with, or inside "01-10"? */
const mentions = (line, f) => {
  if (line.includes(f.replace(/\.\w+$/, ""))) return true;
  const no = /^\w{0,2}\d+(?=-)/.exec(f)?.[0];
  if (!no) return false;
  return new RegExp(`(?<![\\w.:-])${no}(?!\\w|[.:]\\w)`).test(line)
    || [...line.matchAll(/(?<![\w.:/-])(\d{1,3})\s?(?:[-\u2013\u2014]|to|through)\s?(\d{1,3})(?![\w/-]|[.:]\w)/g)].some(([, a, b]) => Number(a) <= Number(no) && Number(no) <= Number(b));
};

const FILE = /(?<![\w./\\-])[\w][\w.-]*\.(?:docx?|xlsx?|pptx?|pdf|jpe?g|png|svg|html?|eml|msg|csv|txt|md)\b/gi;

/** What was found in a file, for the desk to add under a brief that left it out. */
const found = (x, advice) => `${x.file}: ${x.facts.slice(0, 3).map((f) => f.say).join("; ")}${advice ? `. ${advice}` : ""}`;

/** What is wrong with an answer. `add` holds what was left out, `cut` the words that have to go. `owed` says a batch was written up and nobody has been told yet. */
export function problems(answer, facts, { owed = false, asked = "" } = {}) {
  const said = String(answer ?? "");
  const out = [];
  const odd = strangers(said, `${facts.all}\n${asked}`);
  if (odd.length) out.push({ kind: "number", what: odd, say: `${odd.join(", ")} ${odd.length > 1 ? "are" : "is"} in none of the notes`, cut: odd });
  const stems = [...facts.known].map((f) => f.toLowerCase());
  const written = facts.all.toLowerCase(); // a file inside an email or an archive is named in the notes only
  const ghosts = [...new Set((said.match(FILE) ?? []).filter((f) => !stems.some((k) => k === f.toLowerCase() || k.endsWith(f.toLowerCase()))
    && !written.includes(f.toLowerCase()) && !asked.includes(f)))];
  if (ghosts.length) out.push({ kind: "file", what: ghosts, say: `there is no file called ${ghosts.join(", ")}`, cut: ghosts });
  if (owed) {
    const named = facts.files.filter((f) => said.includes(f) || said.includes(f.replace(/\.\w+$/, "")));
    const need = Math.min(3, facts.files.length);
    if (named.length < need) out.push({ kind: "missing", what: [], say: `it names ${named.length} of the ${facts.files.length} files, so it is not a brief yet` });
    if (named.length >= need) {
      const about = saidOf(said, facts.files);
      // What the tools found has to be named. What the reading model flagged is right about half the time, so
      // there the brief only has to say something of the file.
      const points = [...facts.pointers, ...facts.telling.filter((x) => !facts.pointers.some((p) => p.file === x.file))];
      const silent = points.filter((x) => (about.get(x.file) ?? "").replace(/[^\p{L}\d]/gu, "").length < 4);
      const vague = facts.pointers.filter((x) => !silent.includes(x) && !tells(about.get(x.file), x.facts));
      if (silent.length) out.push({ kind: "silent", what: silent.map((x) => x.file), say: `it says nothing about ${silent.map((x) => `${x.file} (${x.facts[0].say})`).join(", ")}`,
        add: silent.map((x) => found(x, facts.advice?.get(x.file))) });
      if (vague.length) out.push({ kind: "vague", what: vague.map((x) => x.file), say: `it names ${vague.map((x) => `${x.file} but not what is in it (${x.facts[0].say})`).join(", ")}`,
        add: vague.map((x) => found(x)) });
      const lines = said.split("\n");
      // On its own line, or on the line that lists them all. A count alone does not say which.
      const mute = (facts.callers ?? []).filter((f) => !lines.some((l) => mentions(l, f) && /call\w* home|calls? out|track|beacon|remote|phone[sd]? home/i.test(l)));
      if (mute.length) out.push({ kind: "callers", what: mute, say: `it does not say that ${mute.join(", ")} would have called home when opened`,
        add: [`Would have called home when opened: ${facts.callers.join(", ")}`] });
      if (twice(said)) out.push({ kind: "twice", what: [], say: "it holds the brief twice" });
      const hunt = lines.flatMap(clauses).filter((c) => HUNT.test(c));
      if (hunt.length) out.push({ kind: "hunts", what: hunt, say: `"${hunt[0].slice(0, 120)}" sends the reporter after the source`, cut: hunt });
      const errand = lines.flatMap(clauses).filter((c) => FETCH.test(c));
      if (errand.length) out.push({ kind: "errand", what: errand, say: `"${errand[0].slice(0, 120)}" sends the source back to get something`, cut: errand });
      const inside = lines.map((l) => l.replace(/[*_`]/g, "")).flatMap((l) => insider(l, facts.all));
      if (inside.length) out.push({ kind: "insider", what: inside.map((m) => m[1]), say: `"${inside[0][0]}" sends the reporter to somebody the file names, and that tells them it got out`, cut: inside.map((m) => m[0]) });
      const offers = (f) => clauses(about.get(f)).filter((c) => QUOTE.test(c) || promises(c) || gives(c, facts.pointers.find((p) => p.file === f)?.facts ?? []));
      const loose = points.map((x) => x.file).filter((f) => offers(f).length);
      if (loose.length) out.push({ kind: "quotes", what: loose, say: `it says to quote ${loose.join(", ")}, to publish what points at the source in it, or calls it low risk, and what is in there points at the source: say what to leave out, or to paraphrase`,
        cut: loose.flatMap((f) => offers(f).map((c) => ({ file: f, clause: c }))) });
    }
    const unsaid = facts.quarantined.filter((f) => !named.includes(f));
    if (unsaid.length && named.length >= need) out.push({ kind: "quarantine", what: unsaid, say: `it does not say that ${unsaid.join(", ")} got no safe copy`,
      add: [`No safe copy, quarantined: ${unsaid.join(", ")}`] });
  }
  return out;
}

const MOST = 6; // a brief with more than this wrong with it is not one to mend

/** How to put a brief right without the model: the lines to take out and the lines to add under it, or null. */
export function mend(answer, facts, wrong) {
  if (!wrong.length || wrong.some((p) => !p.add && !p.cut)) return null;
  const lines = String(answer).split("\n"), named = (l) => facts.files.filter((f) => l.includes(short(f)));
  const cut = new Set();
  for (const bad of wrong.flatMap((p) => p.cut ?? [])) {
    // The advice on a file can stand on the line with its name or on one below it.
    let now = null, hit = false;
    for (const l of lines.filter((l) => !l.startsWith("MEDIA:"))) {
      const here = named(l);
      now = here.length ? here.at(-1) : now;
      if (!l.replace(/[*_`]/g, "").includes(bad.clause ?? bad) || (bad.file && bad.file !== now && !here.includes(bad.file))) continue;
      if (here.length > 2) return null; // a line about many files says more than the one thing that is wrong
      cut.add(l);
      hit = true;
    }
    if (!hit) return null;
  }
  const rest = lines.filter((l) => !cut.has(l)).join("\n");
  const left = problems(rest, facts, { owed: true });
  const gone = [...new Set([...cut].flatMap(named))].filter((f) => !named(rest).includes(f) && !left.some((p) => p.what.includes(f)));
  const add = [...left.flatMap((p) => p.add ?? []), ...gone.map((f) => `${f}: ${facts.advice?.get(f) ?? "see its note"}`)];
  return left.every((p) => p.add) && add.length + cut.size <= MOST ? { cut: [...cut], add } : null;
}

/** What to tell an agent that wrote its brief before the notes had its advice, or null. The small model skipped
 *  that step in one replay out of four, and its brief then said "Hold back" and nothing else. */
export const linesFirst = (facts) => (facts.unadvised.length ? [
  `your answer was not sent to the reporter yet: ${facts.unadvised.length} of the notes have no line from you on what to do with the file (step 4 of the skill).`,
  "Run this command now, with your sentence in place of each \"...\", and write the brief after it:",
  ["unburnt notes tips/inbox --advice - <<'END'", ...facts.unadvised.map((f) => `${f}: ...`), "END"].join("\n"),
].join("\n\n") : null);

/** What to tell an agent that answers before it has written anything up. In L11 the small model's memory was full after the
 *  reading. OpenClaw summed it up for it, the steps that were left were not in there, and it wrote a brief from what it recalled. */
export const notesFirst = (facts) => (facts.unwritten.length ? [
  `your answer was not sent to the reporter: ${facts.unwritten.length} of the files are scanned and have no note yet, so nothing in it can be checked. You are at step 4 of the skill.`,
  "Run the command below now. It ends with a line that starts with NEXT: do what that says, and go on like that until it says that every note is written. If a command of yours is still running, wait for its end first.",
  "unburnt notes tips/inbox",
].join("\n\n") : null);

/** Did the agent's last command fail only because its sandbox was not made yet? */
export function stillStarting(messages) {
  const last = (messages ?? []).filter((m) => m?.role === "toolResult").at(-1);
  if (!last) return false;
  const said = typeof last.content === "string" ? last.content : (last.content ?? []).map((b) => b?.text ?? "").join("\n");
  return /"status"\s*:\s*"error"/.test(said) && /staging rootfs|preparing (?:image|rootfs)|provisioning|sandbox [^"]*(?:not ready|still being)/i.test(said);
}
