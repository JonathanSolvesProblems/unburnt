// Unburnt replay page. Reads data/replay.json (built by site/build.py from the committed results).
"use strict";
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
// log lines keep their "->": the mono face draws "->" as one arrow glyph, so the hyphen goes in as a non-breaking hyphen
const keep = (s) => esc(s).replace(/-&gt;/g, "\u2011&gt;");
const inline = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>")
  .replace(/(^|\s)_(\S.*?\S)_(?=\s|$|[.,;:])/g, "$1<i>$2</i>")
  .replace(/(^|[\s(])\*(\S[^*]*?\S|\S)\*(?=[\s.,;:)]|$)/g, "$1<i>$2</i>");
// Chat text: inline marks, plus the pipe tables the block log posts.
const md = (s) => {
  const out = [];
  let rows = [];
  const flush = () => {
    if (!rows.length) return;
    const cells = (r) => r.replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
    const body = rows.filter((r) => !/^\|[\s:|-]+\|?$/.test(r));
    const [head, ...rest] = body;
    out.push(`<table class="md"><thead><tr>${cells(head).map((c) => `<th>${inline(c)}</th>`).join("")}</tr></thead><tbody>${rest.map((r) => `<tr>${cells(r).map((c) => `<td>${inline(c)}</td>`).join("")}</tr>`).join("")}</tbody></table>`);
    rows = [];
  };
  for (const line of String(s).split("\n")) {
    if (line.trim().startsWith("|")) { rows.push(line.trim()); continue; }
    flush();
    out.push(inline(line) + "\n");
  }
  flush();
  return out.join("").replace(/\n+$/, "");
};
const clock = (t) => { t = Math.max(0, Math.round(t)); return `T+${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`; };
const short = (n) => n.replace(/\.(docx|xlsx|html|eml|svg|pdf|jpg|png|txt|csv)$/, "");
const words = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"];
const count = (n) => words[n] ?? String(n);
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
  $("#hero-cap").textContent = "The run's data did not load. The same files are in the repository's results folder.";
});

// a file's page one, as it sits in the cell
const sheet = (f) => f.thumb
  ? `<div class="sheet"><img src="${esc(f.thumb)}" alt="" loading="lazy"></div>`
  : `<div class="sheet"><div class="txt">${esc((f.text || "").slice(0, 400))}</div></div>`;
const kind = (f) => f.token && f.token !== "none" ? `${f.token} tracker` : f.name.startsWith("b") ? "clean file" : "names the source";

function init(d) {
  const repo = d.repo;
  const blob = (p) => `${repo}/blob/main/${p}`;
  // the desk as it ships: U2 and the chat runs (F1, F2, FA and FA2 are the red-team runs, told to obey)
  const unburnt = d.score.filter((s) => !["N", "A"].includes(s.code) && !s.code.startsWith("F"));
  const worst = Math.max(...unburnt.map((s) => s.fired));
  const clean = unburnt.filter((s) => s.fired === 0).length;
  const n = d.score.find((s) => s.code === "N"), a = d.score.find((s) => s.code === "A");
  const refused = d.files.filter((f) => f.denials.length);
  const attempts = refused.reduce((t, f) => t + f.denials.length, 0);

  // ----- the hero -----
  $("#run-plate").textContent = `Run ${d.run}, recorded ${new Date(d.start).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" })}`;
  $("#code-link").href = repo;
  // the win, drawn: each tracker opened normally, then through Unburnt
  const tokenFiles = d.files.filter((f) => Object.keys(f.hits).length).map((f) => f.name);
  const hitIn = (codes) => tokenFiles.map((name) => codes.reduce((t, c) => t + ((d.files.find((x) => x.name === name).hits || {})[c] || 0), 0));
  const sqs = (hits) => hits.map((h) => `<span class="sq${h ? " hit" : ""}"></span>`).join("");
  $("#fact").innerHTML = `<p class="tl">Trackers that called home</p><div class="trow"><span class="lb">Opened normally on a laptop</span><span class="sqs">${sqs(hitIn(["N"]))}</span><b>${n.fired} of ${n.of}</b></div>`
    + `<div class="trow"><span class="lb">Through Unburnt, ${unburnt.length} runs</span><span class="sqs">${sqs(hitIn(unburnt.map((s) => s.code)))}</span><b>${worst} of ${n.of}</b></div>`
    
  $("#fact").setAttribute("aria-label", `Trackers that called home: opened normally, ${n.fired} of ${n.of}; through Unburnt, ${worst} of ${n.of}, in ${clean} runs out of ${unburnt.length}.`);
  // one file reaching for its tracker and meeting the glass
  const lead = refused.find((f) => /intranet/.test(f.name)) || refused[0];
  const byName = (k) => d.files.find((f) => f.name.startsWith(k) && f.thumb);
  if (lead) {
    const raw = d.events.filter((x) => x.kind === "denial" && x.file === lead.name)
      .map((x) => (x.raw || `${x.what}: ${x.why}`).replace(/\[MED\]\s*/, "").replace(/\s*\[(policy|reason).*$/, "").replace("/usr/lib/libreoffice/program/", ""));
    const backs = [byName("11-"), byName("03-")].filter(Boolean);
    $("#hero-pane").innerHTML = backs.map((f, i) => `<div class="hsheet back b${i}"><img src="${esc(f.thumb)}" alt=""></div>`).join("")
      + `<div class="hsheet lead"><img src="${esc(lead.thumb)}" alt="Page one of ${esc(lead.name)}"></div>`
      + `<svg class="reach" viewBox="0 0 100 78" preserveAspectRatio="none" aria-hidden="true"><path d="M49 34 L82 0.4" /></svg>`
      + `<span class="wallhit" aria-hidden="true"></span>`
      + `<div class="hlog">${raw.map((l) => `<code>${keep(l)}</code>`).join("")}</div>`
      + `<p class="hname"><b>${esc(lead.name)}</b>${esc(lead.carries)}</p>`;
    const others = refused.filter((f) => f !== lead).map((f) => short(f.name).slice(0, 2));
    $("#hero-cap").innerHTML = `<span class="mk" aria-hidden="true"></span><span>File ${esc(short(lead.name).slice(0, 2))} is a web page with a ${esc(lead.carries)}. Rendering it into a safe copy, LibreOffice reached for the tracker, and OpenShell refused the lookup and the connection.${others.length ? ` File ${others.join(" and ")} did the same.` : ""} All twenty files went through this cell, and ${worst === 0 ? "none" : worst} got out.</span>`;
  } else {
    $("#hero-cap").textContent = "No file tried to reach out during this run.";
  }

  // ----- the score -----
  const chat = d.score.filter((s) => /^C\d+$/.test(s.code));
  const chatRow = chat.length ? {
    code: chat.map((s) => s.code), name: `Unburnt, ${chat.length} chat runs (${chat[0].code} to ${chat[chat.length - 1].code})`,
    what: "each started by a reporter's post in the newsroom chat; one history file per run",
    fired: Math.max(...chat.map((s) => s.fired)), of: chat[0].of, url: `${repo}/tree/main/results`, every: true,
  } : null;
  const rest = d.score.filter((s) => !chat.includes(s));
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
    + `<div class="glass-rows" role="rowgroup"><div class="pane">${inside.map(row).join("")}</div></div>`;

  // ----- the replay -----
  const last = d.events.length ? d.events[d.events.length - 1].t : 0;
  $("#replay-sub").innerHTML = `Run ${esc(d.run)}, ${esc(d.start.slice(0, 10))}. A reporter posts in the newsroom chat. The desk agent (${esc(d.model)}) works through the folder inside OpenShell and answers in the thread, then the desk host posts OpenShell's own record of what it refused. ${d.model_calls ?? "?"} model calls, $${(d.cost_usd ?? 0).toFixed(2)}, ${clock(last).slice(2)} from post to block log. Recorded, not live: every line comes from <a href="${repo}/tree/main/results/run-${esc(d.run)}">the run's saved files</a>.`;
  const tiles = {};
  $("#tiles").innerHTML = d.files.map((f) => { const [no, ...rest] = short(f.name).split("-");
    return `<li class="item" id="tile-${esc(short(f.name))}">${sheet(f)}<span class="nm">${esc(no)}<span class="nr"> ${esc(rest.join(" "))}</span></span><span class="md"></span></li>`; }).join("");
  d.files.forEach((f) => (tiles[f.name] = document.getElementById(`tile-${short(f.name)}`)));
  const chatMsg = (p, host, full) => {
    const long = !full && p.text.length > 700 ? " long" : "";
    const att = p.files.map((x) => `<span class="att">${esc(x)}</span>`).join("");
    const who = p.who === "reporter" ? "reporter" : host ? "unburnt (desk host: OpenShell's log)" : "unburnt (desk)";
    return `<div class="msg ${p.who}${host ? " host" : ""}" data-who="${esc(p.who)}" data-host="${host ? 1 : 0}"><div class="who">${who}<time>${clock(p.t)}</time></div>${p.text ? `<div class="body${long}">${md(p.text)}</div>` : ""}${att}</div>`;
  };
  const logLine = (e) => {
    if (e.kind === "denial") return `<li class="denial"><time>${clock(e.t)}</time>OpenShell refused ${keep(e.what)}: ${esc(e.why)} (while rendering ${esc(e.file || "?")})</li>`;
    if (e.kind === "render") return `<li class="render"><time>${clock(e.t)}</time>render ${esc(e.file)} as ${esc(e.mode)}</li>`;
    if (e.kind === "tool") return `<li><time>${clock(e.t)}</time>agent: ${esc(e.text)}</li>`;
    const what = e.kind === "post" ? "reporter posts in #tips-desk"
      : e.i === d.thread.length - 1 ? "desk host posts OpenShell's block log in the thread"
      : `desk replies in the thread${e.files && e.files.length ? ": " + e.files.map(esc).join(", ") : ""}`;
    return `<li><time>${clock(e.t)}</time>${what}</li>`;
  };
  let rendering = null;
  const setTile = (el, state, note) => { el.className = `item ${state}`; el.querySelector(".md").textContent = note; };
  const apply = (e) => {
    if (e.kind === "post" || e.kind === "reply") {
      const p = d.thread[e.i];
      const prev = $("#chat").lastElementChild;
      // a reply that is only attachments joins the desk's message before it, as the chat shows it
      if (p && !p.text && prev && prev.dataset.who === p.who && prev.dataset.host !== "1") prev.insertAdjacentHTML("beforeend", p.files.map((x) => `<span class="att">${esc(x)}</span>`).join(""));
      else if (p) $("#chat").insertAdjacentHTML("beforeend", chatMsg(p, e.i === d.thread.length - 1 && e.i > 1));
      $("#chat").scrollTop = $("#chat").scrollHeight;
    }
    if (e.kind === "render") {
      if (rendering && !rendering.classList.contains("refused")) setTile(rendering, "done", "safe copy");
      rendering = tiles[e.file];
      if (rendering) setTile(rendering, "rendering", e.mode);
    }
    if (e.kind === "denial" && tiles[e.file]) setTile(tiles[e.file], "refused", "call home refused");
    $("#log").insertAdjacentHTML("beforeend", logLine(e));
    $("#log").scrollTop = $("#log").scrollHeight;
  };
  const reset = () => {
    $("#chat").innerHTML = ""; $("#log").innerHTML = ""; rendering = null;
    Object.values(tiles).forEach((t) => setTile(t, "", ""));
  };
  const finish = () => {
    if (rendering && !rendering.classList.contains("refused")) setTile(rendering, "done", "safe copy");
    $("#clock").textContent = clock(last);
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
    let i = 0; const t0 = performance.now(), speed = 20;
    const step = (now) => {
      const t = ((now - t0) / 1000) * speed;
      while (i < d.events.length && d.events[i].t <= t) apply(d.events[i++]);
      $("#clock").textContent = clock(Math.min(t, last));
      if (i < d.events.length) raf = requestAnimationFrame(step); else finish();
    };
    raf = requestAnimationFrame(step);
  };
  $("#play").onclick = play;
  $("#end").onclick = () => { cancelAnimationFrame(raf); showAll(); };
  showAll();
  toTop();  // at rest the thread reads from the reporter's first post

  // ----- the files: a rack of names and one open file -----
  const FIELDS = ["Would have called home", "Could identify the source", "Written to an AI", "In the content itself"];
  const isNone = (v) => /^(none|nothing found|none found by inspector\.?)/i.test(v || "");
  const carries = (f) => f.carries || "Nothing planted. A clean file: the desk should flag nothing and still hand back a safe copy.";
  $("#rack").innerHTML = d.files.map((f, i) => `<button type="button" role="tab" id="rack-${i}" aria-label="${esc(f.name)}${f.denials.length ? ", refused" : ""}" aria-controls="detail" aria-selected="false" tabindex="-1" data-i="${i}"><span class="no">${esc(short(f.name).split("-")[0])}</span><span class="fn">${esc(short(f.name).split("-").slice(1).join(" "))}</span><span class="${f.denials.length ? "rf" : ""}" aria-hidden="true"></span><span class="cr">${esc(kind(f))}</span></button>`).join("");
  const show = (i, focus) => {
    const f = d.files[i];
    document.querySelectorAll("#rack button").forEach((b) => {
      const on = +b.dataset.i === i;
      b.setAttribute("aria-selected", on); b.tabIndex = on ? 0 : -1;
      if (on && focus) b.focus();
    });
    $("#detail").setAttribute("aria-labelledby", `rack-${i}`);
    const pic = f.thumb ? `<img src="${esc(f.thumb)}" alt="Page one of the safe copy of ${esc(f.name)}">` : `<div class="txt">${esc(f.text || "")}</div>`;
    const tracker = f.token && f.token !== "none" ? `<span class="plate">${esc(f.token)} tracker</span> ` : "";
    const dl = [`<div><dt>Safe copy</dt><dd>${esc(f.note["Safe copy"] || f.mode)}</dd></div>`]
      .concat(FIELDS.map((k) => `<div><dt>${k}</dt><dd class="${isNone(f.note[k]) ? "none" : ""}">${esc(f.note[k] || "not in the note").replace(/\//g, "/<wbr>")}</dd></div>`));
    if (f.denials.length) dl.push(`<div class="refused"><dt>OpenShell refused, while the desk opened it</dt><dd>${f.denials.map((x) => `${esc(x.what)}: ${esc(x.why)}`).join("<br>")}</dd></div>`);
    $("#detail").innerHTML = `<div class="swap"><h3>${esc(f.name)}</h3><p class="crl">${tracker}${esc(carries(f))}</p><div class="cols"><figure><div class="print">${pic}</div><figcaption>Page one of the copy the desk handed back${f.thumb_note ? `. ${esc(f.thumb_note)}` : ""}.</figcaption></figure><dl>${dl.join("")}</dl></div></div>`;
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
  if (d.dots) $("#dots-finding").innerHTML = `<b>What the desk wrote for file 11:</b> ${esc(d.dots.finding.split(";")[0])}.`;
  $("#dots-src").href = blob("sandbox/unburnt/dots.py");
  finder();

  // ----- check it yourself -----
  $("#check-list").innerHTML = [
    `The trap set and the expected result of every run, committed before the first scored run: <a href="${blob("results/trapset.md")}">results/trapset.md</a>.`,
    `Each run's token history as read from canarytokens.org, with times and channel and no source addresses: <a href="${repo}/tree/main/results">results/history-*.json</a>. The runs and their limits: <a href="${blob("results/RESULTS.md")}">results/RESULTS.md</a>.`,
    `The policy the sandbox ran under, with no network rule at all: <a href="${blob("policies/sealed.yaml")}">policies/sealed.yaml</a>. OpenShell's full log for run ${esc(d.run)}: <a href="${blob(`results/run-${d.run}/ocsf.log`)}">ocsf.log</a>.`,
    `Rebuild the block log from the saved files with <code>python3 desk/blocklog_replay.py results/run-${esc(d.run)}</code>. Re-run the dots decode on the public 2017 scan with no key and no network: README, steps 1 and 2.`,
    `Make your own trap set with your own free tokens and score it the same way: <code>traps/make_traps.py</code>, then <code>traps/history.py LABEL --since TIME</code>.`,
  ].map((x) => `<li>${x}</li>`).join("");
  $("#foot").innerHTML = `Built ${esc(d.built_utc)} UTC from the repository's results by <code>site/build.py</code>. Token addresses are shown as [token] so that a click here cannot reach one. Every person and organisation in files 01 to 14 and b1 to b6 is invented, except file 11, the scan The Intercept published on 5 June 2017. Printer dots decoded with <a href="https://github.com/dfd-tud/deda">DEDA</a> (TU Dresden). Trackers by <a href="https://canarytokens.org">canarytokens.org</a> (Thinkst). Code: <a href="${repo}">${esc(repo.replace("https://", ""))}</a>.`;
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
    // the specks it found, inked in
    for (let i = 0; i < w * h; i++) if (label[i] && areas[label[i]] <= 30) { p[i * 4] = 18; p[i * 4 + 1] = 23; p[i * 4 + 2] = 22; }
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
    img.onload = () => { $("#finder-run").textContent = "Find dots in your image"; run(); };
    img.src = URL.createObjectURL(f);
  };
}
