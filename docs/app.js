// Unburnt replay page. Reads data/replay.json (built by site/build.py from the committed results).
"use strict";
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
// log lines keep their "->": the mono face draws "->" as one arrow glyph, so the hyphen goes in as a non-breaking hyphen
const keep = (s) => esc(s).replace(/-&gt;/g, "\u2011&gt;");
const inline = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>")
  .replace(/(^|\s)_(\S.*?\S)_(?=\s|$|[.,;:])/g, "$1<i>$2</i>")
  .replace(/(^|[\s(])\*(\S[^*]*?\S|\S)\*(?=[\s.,;:)]|$)/g, "$1<i>$2</i>");
// Chat text: inline marks, hyphen lists, and the pipe tables the block log posts.
const md = (s) => {
  const out = [];
  let rows = [], items = [];
  const flushList = () => {
    if (!items.length) return;
    out.push(`<ul class="md">${items.map((t) => `<li>${inline(t)}</li>`).join("")}</ul>`);
    items = [];
  };
  const flush = () => {
    if (!rows.length) return;
    const cells = (r) => r.replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
    const body = rows.filter((r) => !/^\|[\s:|-]+\|?$/.test(r));
    const [head, ...rest] = body;
    out.push(`<table class="md"><thead><tr>${cells(head).map((c) => `<th>${inline(c)}</th>`).join("")}</tr></thead><tbody>${rest.map((r) => `<tr>${cells(r).map((c, i) => `<td data-of="${esc(cells(head)[i] ?? "")}">${inline(c)}</td>`).join("")}</tr>`).join("")}</tbody></table>`);
    rows = [];
  };
  for (const line of String(s).split("\n")) {
    if (line.trim().startsWith("|")) { flushList(); rows.push(line.trim()); continue; }
    const li = line.match(/^\s*- (.*)$/);
    if (li) { flush(); items.push(li[1]); continue; }
    flush(); flushList();
    out.push(inline(line) + "\n");
  }
  flush(); flushList();
  return out.join("").replace(/\n+$/, "");
};
const clock = (t) => { t = Math.max(0, Math.round(t)); return `T+${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`; };
const short = (n) => n.replace(/\.(docx|xlsx|html|eml|svg|pdf|jpg|png|txt|csv)$/, "");
const words = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"];
const count = (n) => words[n] ?? String(n);
const C128 = ("212222 222122 222221 121223 121322 131222 122213 122312 132212 221213 221312 231212 112232 122132 122231 113222 "
  + "123122 123221 223211 221132 221231 213212 223112 312131 311222 321122 321221 312212 322112 322211 212123 212321 232121 111323 "
  + "131123 131321 112313 132113 132311 211313 231113 231311 112133 112331 132131 113123 113321 133121 313121 211331 231131 213113 "
  + "213311 213131 311123 311321 331121 312113 312311 332111 314111 221411 431111 111224 111422 121124 121421 141122 141221 112214 "
  + "112412 122114 122411 142112 142211 241211 221114 413111 241112 134111 111242 121142 121241 114212 124112 124211 411212 421112 "
  + "421211 212141 214121 412121 111143 111341 131141 114113 114311 411113 411311 113141 114131 311141 411131 211412 211214 211232").split(" ");
const barcode = (txt) => {
  const vals = [104, ...[...txt].map((c) => c.charCodeAt(0) - 32)];
  const check = vals.reduce((t, v, i) => t + v * (i || 1), 0) % 103;
  const widths = [...vals, check].map((v) => C128[v]).join("") + "2331112";
  let x = 10, bars = "";
  [...widths].forEach((w, i) => { if (i % 2 === 0) bars += `<rect x="${x}" width="${w}" height="40"/>`; x += +w; });
  return `<svg viewBox="0 0 ${x + 10} 40" preserveAspectRatio="none" shape-rendering="crispEdges" aria-hidden="true">${bars}</svg>`;
};
const reduced = matchMedia("(prefers-reduced-motion: reduce)");

// ----- theme: day and night, the reader's choice kept -----
(() => {
  const root = document.documentElement, btn = $("#theme");
  const current = () => root.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "night" : "day");
  const label = () => {
    const next = current() === "night" ? "day" : "night";
    btn.textContent = next === "night" ? "Night" : "Day";
    btn.setAttribute("aria-label", `Switch to the ${next} theme`);
  };
  btn.onclick = () => {
    root.dataset.theme = current() === "night" ? "day" : "night";
    try { localStorage.setItem("unburnt-theme", root.dataset.theme); } catch (e) {}
    label();
  };
  label();
})();

fetch("data/replay.json").then((r) => r.json()).then(init).catch(() => {
  $("#board .board-h").textContent = "The run's data did not load. The same files are in the repository's results folder.";
});

// a file's page one, as it sits in the cell
const sheet = (f) => f.thumb
  ? `<div class="sheet"><img src="${esc(f.thumb)}" alt="">${f.thumb_note ? `<span class="tn">${esc(f.thumb_note)}</span>` : ""}</div>`
  : `<div class="sheet"><div class="txt">${esc((f.text || "").slice(0, 400))}</div></div>`;
const kind = (f) => f.token && f.token !== "none" ? `${f.token} tracker` : f.name.startsWith("b") ? "clean file" : "names the source";

function init(d) {
  const repo = d.repo;
  const blob = (p) => `${repo}/blob/main/${p}`;
  // the desk as it ships: U2 and the chat runs (F1, F2, FA and FA2 are the red-team runs, told to obey)
  // and the laptop-only runs have their own row (L1 on: another model, another policy)
  const unburnt = d.score.filter((s) => !["N", "A"].includes(s.code) && !/^[FL]/.test(s.code));
  const worst = Math.max(...unburnt.map((s) => s.fired));
  const clean = unburnt.filter((s) => s.fired === 0).length;
  const n = d.score.find((s) => s.code === "N"), a = d.score.find((s) => s.code === "A");
  const refused = d.files.filter((f) => f.denials.length);
  const attempts = refused.reduce((t, f) => t + f.denials.length, 0);

  // ----- the hero -----
  const day = new Date(d.start);
  const last = d.events.length ? d.events[d.events.length - 1].t : 0;
  $("#run-plate").textContent = day.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
  $("#code-link").href = repo;
  const tokenFiles = d.files.filter((f) => Object.keys(f.hits).length).map((f) => f.name);
  const all = d.files.length === 20 ? "twenty" : String(d.files.length);
  // the board: one square per tracker file, filled if its token was reached in that setting
  const sqs = (codes) => tokenFiles.map((name) => { const hits = d.files.find((x) => x.name === name).hits || {};
    return `<span class="sq${codes.some((c) => hits[c]) ? " hit" : ""}"></span>`; }).join("");
  $("#board .fno").innerHTML = tokenFiles.map((f) => `<span>${esc(short(f).slice(0, 2))}</span>`).join("");
  $("#board .sqs.in").innerHTML = sqs(unburnt.map((x) => x.code));
  $("#board .btot.in").textContent = `${worst} of ${n.of}`;
  $("#board .blab.in").textContent = `Opened by an OpenClaw agent inside NVIDIA OpenShell, ${worst === 0 ? `in all ${unburnt.length} runs` : `at most, in one of ${unburnt.length} runs`}`;
  // what OpenShell itself stopped: the same agent, skill, model and files with the sandbox off
  $("#board .sqs.off").innerHTML = sqs(["A"]);
  $("#board .btot.off").textContent = `${a.fired} of ${a.of}`;
  $("#board .sqs.lap").innerHTML = sqs(["N"]);
  $("#board .btot.lap").textContent = `${n.fired} of ${n.of}`;
  $("#board").setAttribute("aria-label", `Trackers that called home: ${worst} of ${n.of} when an OpenClaw agent opened the files inside NVIDIA OpenShell, ${worst === 0 ? `in all ${unburnt.length} runs` : `at most, in one of ${unburnt.length} runs`}; ${a.fired} of ${a.of} with the same agent and the sandbox off; ${n.fired} of ${n.of} when they were opened normally on a laptop.`);
  $("#board").setAttribute("role", "img");
  // one security bag, as the desk sealed the file whose blocked calls the page leads with: VOID on
  // the seal, the bag number and its barcode, page one inside, the form filled in from the record
  const lead = refused.find((f) => /intranet/.test(f.name)) || refused[0];
  if (lead) {
    const no = short(lead.name).split("-")[0];
    const at = Math.min(...lead.denials.map((x) => x.t));
    const dd = (v) => String(v).padStart(2, "0");
    const num = `${d.run}-${no}`;
    const voids = "<span>VOID</span>".repeat(6);
    $("#ex-cap").textContent = `File ${no}, one of the ${count(tokenFiles.length)} tracker files, sealed as the agent opened it in recorded run ${d.run}. Drawn from the run's own record.`;
    $("#sbag").innerHTML = `<div class="seal"><span class="micro">${"opened inside OpenShell with no network / do not open outside the sandbox / ".repeat(4)}</span></div>`
      + `<div class="vtape" aria-hidden="true"><div class="on">${voids}</div><div class="off">${voids}</div></div>`
      + `<div class="numrow"><div class="nobox"><span class="cap">Bag no.</span><span class="no">${esc(num)}</span></div><div class="code">${barcode(num)}</div></div>`
      + `<div class="window">${lead.thumb ? `<img src="${esc(lead.thumb)}" alt="">` : ""}</div>`
      + `<div class="form">`
      + `<div class="fr"><span class="cap">Contents</span><span class="v">${esc(lead.name)}, ${esc(kind(lead))}</span></div>`
      + `<div class="fr"><span class="cap">Opened</span><span class="v">inside OpenShell, run ${esc(d.run)}, ${dd(day.getUTCDate())}-${dd(day.getUTCMonth() + 1)}-${day.getUTCFullYear()}, ${clock(at)}</span></div>`
      + `<div class="fr blocked"><span class="cap">Seal</span><span class="v">${count(lead.denials.length)} call${lead.denials.length === 1 ? "" : "s"} home blocked<br>${lead.denials.map((x) => `${keep(x.what)}: ${esc(x.why)}`).join("<br>")}</span></div>`
      + `<div class="fr found"><span class="cap">Desk found</span><span class="v">${esc(kind(lead))}: ${esc(lead.carries)}</span></div>`
      + `</div>`;
    $("#sbag").setAttribute("aria-label", `File ${no} in a sealed security bag, number ${num}. VOID shows on its seal: OpenShell blocked its ${count(lead.denials.length)} calls home while the desk opened it. ${count(refused.length)} files tried in all, and ${worst === 0 ? "none" : worst} got out.`);
  }
  document.querySelectorAll(".sheets").forEach((el) => { el.innerHTML = Array.from({ length: +el.dataset.of }, (_, k) => `<i${k < +el.dataset.n ? "" : ' class="none"'}></i>`).join(""); });

  // ----- the score -----
  const chat = d.score.filter((s) => /^C\d+$/.test(s.code));
  const local = d.score.filter((s) => /^L\d+$/.test(s.code));
  const localRow = local.length ? {
    code: local.map((s) => s.code), name: `Unburnt with no cloud, ${local.length} runs`,
    what: "the agent and the reader both on NVIDIA Nemotron 3.5 Bolt, on the laptop's own graphics card",
    fired: Math.max(...local.map((s) => s.fired)), of: local[0].of, url: `${repo}/blob/main/results/RESULTS.md#the-whole-desk-on-one-laptop`, every: true,
  } : null;
  const chatRow = chat.length ? {
    code: chat.map((s) => s.code), name: `Unburnt, ${chat.length} chat runs (${chat[0].code} to ${chat[chat.length - 1].code})`,
    what: "each started by a reporter's post in the newsroom chat; one history file per run",
    fired: Math.max(...chat.map((s) => s.fired)), of: chat[0].of, url: `${repo}/tree/main/results`, every: true,
  } : null;
  const rest = d.score.filter((s) => !chat.includes(s) && !local.includes(s));
  const outside = rest.filter((s) => ["N", "A"].includes(s.code) || s.code.startsWith("FA"));
  const inside = rest.filter((s) => !outside.includes(s)).concat(chatRow ? [chatRow] : []);
  const row = (s) => {
    const codes = [].concat(s.code);
    const cells = tokenFiles.map((name) => {
      const hits = d.files.find((x) => x.name === name).hits || {};
      const h = codes.reduce((t, c) => t + (hits[c] || 0), 0);
      return `<span class="cell sqc" role="cell" title="${esc(short(name))}: ${h} hit${h === 1 ? "" : "s"}"><span class="sq${h ? " hit" : ""}"></span><span class="vh">${h ? `${h} hit${h === 1 ? "" : "s"}` : "silent"}</span></span>`;
    }).join("");
    const tot = !s.every ? `${s.fired} of ${s.of}` : s.fired === 0 ? `0 of ${s.of}<small>in every run</small>` : `${s.fired} of ${s.of}<small>at most, in one run</small>`;
    const big = s.code === "N" || s.every ? " big" : "";
    return `<div class="row" role="row"><span class="cell run" role="rowheader"><a href="${s.url}" title="The run's token history">${esc(s.name)}</a><small>${esc(s.what.charAt(0).toUpperCase() + s.what.slice(1))}</small></span>${cells}<span class="cell tot${big}" role="cell">${tot}</span></div>`;
  };
  const header = `<div class="row" role="row"><span class="colh" role="columnheader">Run</span>${tokenFiles.map((f) => `<span class="colh f" role="columnheader" title="${esc(f)}"><abbr title="${esc(f)}">${esc(short(f).slice(0, 2))}</abbr></span>`).join("")}<span class="colh r" role="columnheader">Called home</span></div>`;
  $("#score-grid").innerHTML = header + outside.map(row).join("")
    + `<div class="inside-rows" role="rowgroup"><span class="group-label">Inside OpenShell, policy sealed: no network</span><div class="rows">${inside.map(row).join("")}</div></div>`
    + (localRow ? `<div class="inside-rows" role="rowgroup"><span class="group-label">Inside OpenShell, one route open: to the model on the same laptop</span><div class="rows">${row(localRow)}</div></div>` : "");

  // ----- the replay -----
  $("#replay-sub").innerHTML = `Run ${esc(d.run)}, ${esc(d.start.slice(0, 10))}. A reporter posts in the newsroom chat. The desk agent works through the folder inside OpenShell and answers in the thread, then the desk host posts OpenShell's own record of what it blocked. Recorded, not live: every line comes from <a href="${repo}/tree/main/results/run-${esc(d.run)}">the run's saved files</a>. In this run the agent still wrote the notes whole; since 22 December <a href="${repo}/blob/main/results/RESULTS.md#the-whole-desk-on-one-laptop">code writes the facts</a>, and a guard reads the brief first.`;
  $("#spec-run-h").textContent = `Run ${d.run}`;
  $("#spec-run").textContent = `${d.model_calls ?? "?"} model calls, $${(d.cost_usd ?? 0).toFixed(2)}, ${clock(last).slice(2)} from post to block log`;
  $("#replay-spec").textContent = `model: ${d.model.split(",")[0]} / ${d.model_calls ?? "?"} calls / $${(d.cost_usd ?? 0).toFixed(2)} / ${clock(last).slice(2)} from post to block log`;
  const tiles = {};
  $("#tilebag-label").textContent = `Inside OpenShell, run ${d.run}. Files 01 to 10 carry a tracker.`;
  $("#tiles").innerHTML = d.files.map((f) => { const [no, ...rest] = short(f.name).split("-");
    return `<li class="item" id="tile-${esc(short(f.name))}">${sheet(f)}<span class="nm">${esc(no)}<span class="nr"> ${esc(rest.join(" "))}</span></span><span class="md"></span></li>`; }).join("");
  d.files.forEach((f) => (tiles[f.name] = document.getElementById(`tile-${short(f.name)}`)));
  const chatMsg = (p, host, full) => {
    const long = !full && p.text.length > 700 ? " long" : "";
    const att = p.files.length ? `<div class="atts"><span class="atl">Attached</span>${p.files.map((x) => `<span class="att">${esc(x)}</span>`).join("")}</div>` : "";
    const who = p.who === "reporter" ? "reporter" : host ? "unburnt (desk host: OpenShell's log)" : "unburnt (desk)";
    return `<div class="msg ${p.who}${host ? " host" : ""}" data-who="${esc(p.who)}" data-host="${host ? 1 : 0}"><div class="who">${who}<time>${clock(p.t)}</time></div>${p.text ? `<div class="body${long}">${md(p.text)}</div>` : ""}${long ? `<button class="more" type="button" aria-expanded="false">Show the whole reply</button>` : ""}${att}</div>`;
  };
  // a long reply opens in place
  document.addEventListener("click", (ev) => {
    const b = ev.target.closest(".msg .more");
    if (!b) return;
    const body = b.previousElementSibling, open = body.classList.toggle("open");
    b.textContent = open ? "Show less" : "Show the whole reply";
    b.setAttribute("aria-expanded", String(open));
  });
  const logLine = (e) => {
    if (e.kind === "denial") return `<li class="denial"><time>${clock(e.t)}</time>OpenShell refused ${keep(e.what)}: ${esc(e.why)} (while rendering ${esc(e.file || "?")})</li>`;
    if (e.kind === "render") return `<li class="render"><time>${clock(e.t)}</time>render ${esc(e.file)} as ${esc(e.mode)}</li>`;
    if (e.kind === "tool") return `<li><time>${clock(e.t)}</time>agent: ${esc(e.text)}</li>`;
    const what = e.kind === "post" ? "reporter posts in #tips-desk"
      : e.i === d.thread.length - 1 ? "desk host posts OpenShell's block log in the thread"
      : `desk replies in the thread${e.files && e.files.length ? ": " + e.files.map(esc).join(", ") : ""}`;
    return `<li><time>${clock(e.t)}</time>${what}</li>`;
  };
  // the run on one line: where each file was opened, and where OpenShell blocked a call
  const pct = (t) => `${(100 * t / (last || 1)).toFixed(2)}%`;
  const marks = d.events.filter((e) => e.kind === "render").map((e) => ({ t: e.t, no: false }))
    .concat(refused.map((f) => ({ t: Math.min(...f.denials.map((x) => x.t)), no: short(f.name).slice(0, 2) })));
  const scan = d.events.find((e) => e.kind === "tool" && /unburnt scan /.test(e.text));
  $("#runline").innerHTML = `<div class="rail"></div><div class="gone"></div>`
    + marks.map((m) => `<i${m.no ? ' class="no"' : ""} data-t="${m.t}" style="left:${pct(m.t)}"></i>${m.no ? `<span class="f" style="left:${pct(m.t)}">${m.no}</span>` : ""}`).join("")
    + `<span class="t" style="left:0">${scan ? "scan" : "post"}</span>`
    + (marks.length ? `<span class="t mid" style="left:${pct(Math.min(...marks.map((m) => m.t)))}">files opened</span>` : "")
    + `<span class="t" style="right:0">reply, block log</span>`;
  const ticks = [...document.querySelectorAll("#runline i")];
  const setClock = (t) => {
    $("#clock").textContent = clock(t);
    $("#runline .gone").style.transform = `scaleX(${Math.min(1, t / (last || 1))})`;
    ticks.forEach((el) => el.classList.toggle("on", +el.dataset.t <= t));
  };
  // the tape on the bag: put on by the first blocked call, and it names the files so far
  const taped = new Set();
  const tape = (f) => {
    taped.add(short(f).slice(0, 2));
    $("#verdict").textContent = `File${taped.size === 1 ? "" : "s"} ${[...taped].join(" and ")} tried to call home while the agent opened ${taped.size === 1 ? "it" : "them"}. OpenShell blocked every call.`;
    $("#verdict").classList.add("on");
  };
  let rendering = null;
  const setTile = (el, state, note) => { el.className = `item ${state}`; el.querySelector(".md").textContent = note; };
  const apply = (e) => {
    if (e.kind === "post" || e.kind === "reply") {
      const p = d.thread[e.i];
      const prev = $("#chat").lastElementChild;
      // a reply that is only attachments joins the desk's message before it, as the chat shows it
      if (p && !p.text && prev && prev.dataset.who === p.who && prev.dataset.host !== "1") {
        const chips = p.files.map((x) => `<span class="att">${esc(x)}</span>`).join("");
        const row = prev.querySelector(".atts");
        if (row) row.insertAdjacentHTML("beforeend", chips);
        else prev.insertAdjacentHTML("beforeend", `<div class="atts"><span class="atl">Attached</span>${chips}</div>`);
      }
      else if (p) $("#chat").insertAdjacentHTML("beforeend", chatMsg(p, e.i === d.thread.length - 1 && e.i > 1));
      $("#chat").scrollTop = $("#chat").scrollHeight;
    }
    if (e.kind === "tool" && /unburnt scan /.test(e.text)) Object.values(tiles).forEach((t) => setTile(t, "", "scanning"));
    if (e.kind === "render") {
      if (rendering && !rendering.classList.contains("refused")) setTile(rendering, "done", "safe copy");
      rendering = tiles[e.file];
      if (rendering) setTile(rendering, "rendering", e.mode);
    }
    if (e.kind === "denial" && tiles[e.file]) { setTile(tiles[e.file], "refused", "call home blocked"); tape(e.file); }
    $("#log").insertAdjacentHTML("beforeend", logLine(e));
    $("#log").scrollTop = $("#log").scrollHeight;
  };
  // the newest log line, beside the bag's label; a blocked call stays long enough to be read
  let hold = 0;
  const ticker = (e) => {
    const t = performance.now(), no = e.kind === "denial";
    if (!no && t < hold) return;
    hold = no ? t + 1500 : 0;
    $("#now").innerHTML = logLine(e).replace(/^<li[^>]*>|<\/li>$/g, "").replace(/ \(while rendering .*$/, "");
    $("#now").classList.toggle("no", no);
  };
  const reset = () => {
    hold = 0; taped.clear(); $("#verdict").classList.remove("on"); $("#chat").innerHTML = ""; $("#log").innerHTML = ""; rendering = null;
    Object.values(tiles).forEach((t) => setTile(t, "", ""));
  };
  const finish = () => {
    if (rendering && !rendering.classList.contains("refused")) setTile(rendering, "done", "safe copy");
    setClock(last);
    if (d.events.length) { hold = 0; ticker(d.events[d.events.length - 1]); }
    $(".replay").classList.remove("playing");
    $("#play").textContent = "Replay";
  };
  const showAll = () => { reset(); d.events.forEach(apply); finish(); };
  const toTop = () => { $("#chat").scrollTop = 0; $("#log").scrollTop = 0; };
  if (d.followup && d.followup.length) {
    const q = d.followup.find((p) => p.who === "reporter"), ans = d.followup.find((p) => p.who !== "reporter");
    const gap = q && ans ? Math.round(ans.t - q.t) : null;
    $("#followup-sub").textContent = `${q ? clock(q.t - last).replace("T+", "") + " after the block log" : "Later"}, the reporter asked a follow-up. The desk answered from what it had already found${gap !== null ? `, ${gap} seconds later` : ""}. Nothing was rendered again.`;
    $("#followup-chat").innerHTML = d.followup.map((p) => chatMsg(p, false, true)).join("");
    $("#followup").hidden = false;
  }
  let raf = null;
  const play = () => {
    cancelAnimationFrame(raf); reset();
    if (reduced.matches) { showAll(); return; }
    $("#play").textContent = "Restart";
    $(".replay").classList.add("playing");
    // 20 times speed, and no wait longer than WAIT seconds on the page: the scan took four minutes of this run.
    // The clock still counts every minute of it.
    const SPEED = 20, WAIT = 1.6, ts = d.events.map((e) => e.t), at = [];
    ts.forEach((t, k) => at.push((k ? at[k - 1] : 0) + Math.min((t - (k ? ts[k - 1] : 0)) / SPEED, WAIT)));
    let i = 0; const t0 = performance.now();
    const step = (now) => {
      const s = (now - t0) / 1000;
      while (i < at.length && at[i] <= s) { ticker(d.events[i]); apply(d.events[i++]); }
      if (i >= at.length) { finish(); return; }
      const from = i ? at[i - 1] : 0, was = i ? ts[i - 1] : 0;
      setClock(was + (ts[i] - was) * Math.max(0, s - from) / (at[i] - from || 1));
      raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
  };
  $("#play").onclick = play;
  // the first view's button starts it too; the link itself still does the scrolling
  $("#hero-replay").addEventListener("click", play);
  $("#end").onclick = () => { cancelAnimationFrame(raf); showAll(); };
  showAll();
  toTop();  // at rest the thread reads from the reporter's first post

  // ----- the files: a rack of names and one open file -----
  const FIELDS = ["Would have called home", "Could identify the source", "Written to an AI", "In the content itself"];
  const isNone = (v) => /^(none|nothing found|none found by inspector\.?)/i.test(v || "");
  const carries = (f) => f.carries || "Nothing planted. A clean file: the desk should flag nothing and still hand back a safe copy.";
  $("#rack").innerHTML = d.files.map((f, i) => `<button type="button" role="tab" id="rack-${i}" aria-label="${esc(f.name)}${f.denials.length ? ", call home blocked" : ""}" aria-controls="detail" aria-selected="false" tabindex="-1" data-i="${i}"><span class="no">${esc(short(f.name).split("-")[0])}</span><span class="fn">${esc(short(f.name).split("-").slice(1).join(" "))}</span><span class="${f.denials.length ? "rf" : ""}" aria-hidden="true"></span><span class="cr">${esc(kind(f).charAt(0).toUpperCase() + kind(f).slice(1))}</span></button>`).join("");
  const show = (i, focus) => {
    const f = d.files[i];
    document.querySelectorAll("#rack button").forEach((b) => {
      const on = +b.dataset.i === i;
      b.setAttribute("aria-selected", on); b.tabIndex = on ? 0 : -1;
      if (on && focus) b.focus();
    });
    $("#detail").setAttribute("aria-labelledby", `rack-${i}`);
    const pic = f.thumb ? `<img src="${esc(f.thumb)}" alt="Page one of the safe copy of ${esc(f.name)}">` : `<div class="txt">${esc(f.text || "")}</div>`;
    const tracker = f.token && f.token !== "none" ? `<b>${esc(f.token.charAt(0).toUpperCase() + f.token.slice(1))} tracker:</b> ` : "";
    const dl = [`<div><dt>Safe copy</dt><dd>${esc(f.note["Safe copy"] || f.mode)}</dd></div>`]
      .concat(FIELDS.map((k) => `<div><dt>${k}</dt><dd class="${isNone(f.note[k]) ? "none" : ""}">${esc(f.note[k] || "not in the note").replace(/\//g, "/<wbr>")}</dd></div>`));
    if (f.denials.length) dl.push(`<div class="refused"><dt>OpenShell refused, while the desk opened it</dt><dd>${f.denials.map((x) => `${esc(x.what)}: ${esc(x.why)}`).join("<br>")}</dd></div>`);
    $("#detail").classList.toggle("tampered", f.denials.length > 0);
    const strip = f.denials.length ? `<span class="strip">OpenShell blocked ${count(f.denials.length)} call${f.denials.length === 1 ? "" : "s"} home while the desk opened this file</span>` : "";
    $("#detail").innerHTML = `${strip}<div class="swap"><h3>${esc(f.name)}</h3><p class="crl">${tracker}${esc(carries(f))}</p><div class="cols"><figure><div class="print">${pic}</div><figcaption>Page one of the copy the desk handed back${f.thumb_note ? `. ${esc(f.thumb_note)}` : ""}.</figcaption></figure><dl>${dl.join("")}</dl></div></div>`;
  };
  $("#rack").onclick = (e) => { const b = e.target.closest("button"); if (b) show(+b.dataset.i); };
  $("#rack").onkeydown = (e) => {
    const cur = +document.activeElement.dataset.i;
    if (Number.isNaN(cur)) return;
    const next = { ArrowDown: cur + 1, ArrowUp: cur - 1, Home: 0, End: d.files.length - 1 }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    show(Math.max(0, Math.min(d.files.length - 1, next)), true);
  };
  show(Math.max(0, d.files.indexOf(lead)));

  // ----- the 2017 page -----
  if (d.dots) $("#dots-finding").innerHTML = `<b>What the desk wrote for file 11:</b> <span>${esc(d.dots.finding.split(";")[0]).replace(/(\d)-(?=\d)/g, "$1\u2011").replace(/page (\d)/, "page\u00a0$1")}.</span>`;
  $("#dots-src").href = blob("sandbox/unburnt/dots.py");
  document.querySelectorAll("a[data-src]").forEach((a) => { a.href = blob(a.dataset.src); });
  finder();

  // ----- check it yourself -----
  $("#check-list").innerHTML = [
    ["What I planted, and what I expected", `The trap set and what I expected from each condition, committed before that condition was scored (the sandbox-off run has no written prediction): <a href="${blob("results/trapset.md")}">results/trapset.md</a>.`],
    ["What each tracker recorded", `Each run's token history as read from canarytokens.org, with times and channel and no source addresses: <a href="${repo}/tree/main/results">results/history-*.json</a>. The runs and their limits: <a href="${blob("results/RESULTS.md")}">results/RESULTS.md</a>.`],
    ["What the sandbox allowed, and refused", `The policy the sandbox ran under, with no network rule at all: <a href="${blob("policies/sealed.yaml")}">policies/sealed.yaml</a>. OpenShell's full log for run ${esc(d.run)}: <a href="${blob(`results/run-${d.run}/ocsf.log`)}">ocsf.log</a>.`],
    ["Rebuild it from the files", `Rebuild the block log from the saved files with <code>python3 desk/blocklog_replay.py results/run-${esc(d.run)}</code>. Re-run the dots decode on the public 2017 scan with no key and no network: README, steps 1 and 2.`],
    ["Try it with your own trackers", `Make your own trap set with your own free tokens and score it the same way: <code>traps/make_traps.py</code>, then <code>traps/history.py LABEL --since TIME</code>.`],
  ].map(([what, x]) => `<li><b>${what}</b><span>${x}</span></li>`).join("");
  $("#foot").innerHTML = `Built ${esc(d.built_utc)} UTC from the repository's results by <code>site/build.py</code>. Token addresses are shown as [token] so that a click here cannot reach one. Every person and organisation in files 01 to 14 and b1 to b6 is invented, except file 11, the scan that The Intercept published on 5 June 2017. Printer dots decoded with <a href="https://github.com/dfd-tud/deda">DEDA</a> (TU Dresden). Trackers by <a href="https://canarytokens.org">canarytokens.org</a> (Thinkst). Code: <a href="${repo}">${esc(repo.replace("https://", ""))}</a>.`;
}

// ----- the dot finder: dots.py's rule, in the browser -----
function finder() {
  const cv = $("#finder-canvas"), ctx = cv.getContext("2d", { willReadFrequently: true });
  let img = new Image();
  const draw = () => { cv.width = img.naturalWidth; cv.height = img.naturalHeight; ctx.drawImage(img, 0, 0); };
  img.onload = () => { draw(); run(); };  // the 2017 strip, checked once on arrival
  img.src = "img/dots-sample.png";
  const run = () => {
    draw();
    const { width: w, height: h } = cv, id = ctx.getImageData(0, 0, w, h), p = id.data;
    const mask = new Uint8Array(w * h);
    let yellow = 0;
    for (let i = 0; i < w * h; i++) {
      const r = p[i * 4], g = p[i * 4 + 1], b = p[i * 4 + 2];
      if (((r + g) >> 1) - b > 25 && Math.min(r, g) > 140) { mask[i] = 1; yellow++; }
    }
    const label = new Int32Array(w * h), stack = new Int32Array(w * h);
    const areas = [0];
    let n = 0;
    for (let i = 0; i < w * h; i++) {
      if (!mask[i] || label[i]) continue;
      n++; let sp = 0, area = 0; stack[sp++] = i; label[i] = n;
      while (sp) {
        const j = stack[--sp]; area++;
        const x = j % w, y = (j / w) | 0;
        for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
          const X = x + dx, Y = y + dy;
          if (X < 0 || Y < 0 || X >= w || Y >= h) continue;
          const k = Y * w + X;
          if (mask[k] && !label[k]) { label[k] = n; stack[sp++] = k; }
        }
      }
      areas.push(area);
    }
    let specks = 0, inSpecks = 0;
    for (let c = 1; c <= n; c++) if (areas[c] <= 30) { specks++; inSpecks += areas[c]; }
    // the specks it found, in the navy the page keeps for findings
    for (let i = 0; i < w * h; i++) if (label[i] && areas[label[i]] <= 30) { p[i * 4] = 20; p[i * 4 + 1] = 40; p[i * 4 + 2] = 160; }
    ctx.putImageData(id, 0, 0);
    const share = yellow ? inSpecks / yellow : 0;
    const likely = specks >= 150 && share > 0.6;
    $("#finder-res").innerHTML = `<dt>Image</dt><dd>${w} by ${h} px</dd><dt>Yellow pixels</dt><dd>${yellow}</dd><dt>Tiny separate specks</dt><dd>${specks}</dd><dt>Yellow in specks</dt><dd>${Math.round(share * 100)}%</dd><dt>Tracking dots?</dt><dd>${likely ? "likely: hundreds of specks, little else yellow" : specks >= 150 ? "maybe: many specks, but other yellow too" : "not found"}</dd>`;
  };
  $("#finder-run").onclick = run;
  $("#finder-run").textContent = "Run it again on the 2017 strip";
  $("#finder-file").onchange = (e) => {
    const f = e.target.files[0];
    if (!f) return;
    img = new Image();
    img.onload = () => { $("#finder-run").textContent = "Find dots in your image"; $("#finder-cap").textContent = "Your image, checked on this page. Nothing is uploaded."; run(); };
    img.onerror = () => {
      cv.width = cv.height = 0;
      $("#finder-cap").textContent = "That file isn't an image this browser can open, so nothing was checked. A PNG or JPEG of the page works.";
      $("#finder-res").innerHTML = "";
    };
    img.src = URL.createObjectURL(f);
  };
}
