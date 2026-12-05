// Hi3D Print Studio front end: live job state over Server-Sent Events, no framework.
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const state = { jobs: {}, sel: null, tab: "live", model: null, autoTab: true, files: [], mode: "picture", pick: {}, refs: [] };

const ACTIVE = new Set(["imagining", "waiting", "submitting", "queued", "running", "paused"]);
const NO_PICTURE = "data:image/svg+xml;utf8," + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" fill="#10131a"/><path d="M32 14 47 23v18L32 50 17 41V23Z" fill="none" stroke="#7c8cff" stroke-width="2" opacity=".7"/></svg>');
// The job's picture: the one it was given or chose, else its first candidate so far.
function thumbOf(job) {
  if (job.input) return fileUrl(job, job.input);
  const c = ((job.imagine || {}).candidates || [])[0];
  return c ? fileUrl(job, c.file) : NO_PICTURE;
}
const GATE_TEXT = {
  picture: ["Pick the picture",
    "Click the picture to build (the best-scoring one is selected), then continue. Or draw 4 more, or edit the prompt below and redraw.",
    null],
  shape: ["Check the shape",
    "Spin it in the 3D view. Wrong pose, an extra tail, a missing arm or a strange back? Try another shape (about 2 minutes) instead of waiting for the whole run.",
    "coarse"],
  detail: ["Check the detail",
    "Hi3D has added the fine detail. If the face or small parts look off, try another detail pass (about 3 minutes) before the long painting step.",
    "detail"],
};

function fmtDur(s) {
  if (s == null || !isFinite(s)) return "";
  s = Math.max(0, Math.round(s));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  if (h) return `${h} h ${m} min`;
  if (m) return `${m} min ${String(sec).padStart(2, "0")} s`;
  return `${sec} s`;
}
const fmtDate = (t) => new Date(t * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
const statusText = { imagining: "Making the picture", waiting: "Waiting for the GPU", submitting: "Starting", queued: "Queued", running: "Running", paused: "Waiting for you", done: "Done", failed: "Failed", cancelled: "Cancelled", interrupted: "Interrupted" };
const fileUrl = (job, rel) => `/files/${job.id}/${rel}`;

function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(t._h);
  t._h = setTimeout(() => (t.hidden = true), Math.max(3200, msg.length * 70));
}

// ---------------------------------------------------------------- new print form
function initForm() {
  const drop = $("#drop"), file = $("#file");
  // One picture, or several for a batch (one print each, same settings, queued back to back).
  const setFiles = (list) => {
    const files = [...(list || [])].filter((f) => f.type.startsWith("image/"));
    if (!files.length) return;
    state.files = files;
    $("#dropImg").src = URL.createObjectURL(files[0]);
    drop.classList.add("has");
    const batch = files.length > 1;
    $("#dropCount").hidden = !batch;
    $("#dropCount").textContent = `${files.length} pictures`;
    $("#name").disabled = batch;
    $("#name").placeholder = batch ? "From each file name" : files[0].name.replace(/\.[^.]+$/, "");
    if (batch) $("#name").value = "";
    $("#go").disabled = false;
    $("#go").textContent = batch ? `Make ${files.length} prints` : "Make it";
    updateBatchNote();
  };
  const ideas = () => $("#idea").value.split("\n").map((l) => l.trim()).filter(Boolean);
  const updateBatchNote = () => {
    const many = state.mode === "idea" ? ideas().length > 1 : state.files.length > 1;
    const gates = ["#gateShape", "#gateDetail", ...(state.mode === "idea" ? ["#gatePicture"] : [])];
    $("#batchNote").hidden = !(many && gates.some((s) => $(s).checked));
  };
  const updateGo = () => {
    if (state.mode === "idea") {
      const n = ideas().length;
      $("#go").disabled = !n;
      $("#go").textContent = n > 1 ? `Make ${n} prints` : "Make it";
      $("#name").disabled = n > 1;
      $("#name").placeholder = n > 1 ? "From each idea" : "Named by the AI";
    } else {
      const n = state.files.length;
      $("#go").disabled = !n;
      $("#go").textContent = n > 1 ? `Make ${n} prints` : "Make it";
      $("#name").disabled = n > 1;
      $("#name").placeholder = n > 1 ? "From each file name" : n ? state.files[0].name.replace(/\.[^.]+$/, "") : "From the file name";
    }
    updateBatchNote();
  };
  $("#source").addEventListener("click", (e) => {
    if (e.target.tagName !== "BUTTON") return;
    state.mode = e.target.dataset.v;
    $("#ideaBox").hidden = state.mode !== "idea";
    $("#drop").hidden = state.mode === "idea";
    $("#gatePictureWrap").hidden = state.mode !== "idea";
    updateGo();
  });
  $("#idea").addEventListener("input", updateGo);
  // Each drop or pick adds photos (up to 3; a 4th replaces the oldest); x removes one.
  const showRefs = () => {
    $("#refThumbs").innerHTML = state.refs.map((f, i) =>
      `<span class="refThumb"><img src="${URL.createObjectURL(f)}" alt=""><button type="button" data-i="${i}" title="Remove this photo">×</button></span>`).join("");
    $$("#refThumbs img").forEach((el) => el.addEventListener("click", () => openLightbox(el.src, "Reference photo")));
    $$("#refThumbs button").forEach((b) => b.addEventListener("click", (ev) => {
      ev.preventDefault(); ev.stopPropagation();          // (inside the label: don't open the file picker)
      state.refs.splice(+b.dataset.i, 1);
      showRefs();
    }));
    $("#refCutWrap").hidden = !state.refs.length;
  };
  const setRefs = (list) => {
    const added = [...(list || [])].filter((f) => f.type.startsWith("image/"));
    state.refs = [...state.refs, ...added].slice(-3);
    showRefs();
  };
  $("#refFiles").addEventListener("change", () => { setRefs($("#refFiles").files); $("#refFiles").value = ""; });
  ["dragenter", "dragover"].forEach((e) => $("#refDrop").addEventListener(e, (ev) => { ev.preventDefault(); $("#refDrop").classList.add("over"); }));
  ["dragleave", "drop"].forEach((e) => $("#refDrop").addEventListener(e, (ev) => { ev.preventDefault(); $("#refDrop").classList.remove("over"); }));
  $("#refDrop").addEventListener("drop", (ev) => setRefs(ev.dataTransfer.files));
  ["#gateShape", "#gateDetail", "#gatePicture"].forEach((s) => $(s).addEventListener("change", updateBatchNote));
  file.addEventListener("change", () => setFiles(file.files));
  ["dragenter", "dragover"].forEach((e) => drop.addEventListener(e, (ev) => { ev.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((e) => drop.addEventListener(e, (ev) => { ev.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", (ev) => setFiles(ev.dataTransfer.files));
  // Ctrl+V with an image on the clipboard: the picture (Picture mode) or a reference photo (Describe it).
  document.addEventListener("paste", (ev) => {
    const images = [...(ev.clipboardData?.items || [])].filter((it) => it.kind === "file" && it.type.startsWith("image/"))
      .map((it, i) => { const f = it.getAsFile(); return new File([f], f.name && f.name !== "image.png" ? f.name : `pasted-${Date.now()}-${i}.png`, { type: f.type }); });
    if (!images.length) return;                     // plain text: let it paste normally
    ev.preventDefault();
    if (state.mode === "idea") { setRefs(images); toast("Added the pasted picture as a reference photo."); }
    else { setFiles(images); toast("Using the pasted picture."); }
  });
  $("#height").addEventListener("input", (e) => ($("#heightVal").textContent = `${e.target.value} mm`));
  $$(".seg").forEach((seg) => seg.addEventListener("click", (e) => {
    if (e.target.tagName !== "BUTTON") return;
    $$("button", seg).forEach((b) => b.classList.toggle("on", b === e.target));
  }));
  $("#printerSeg").addEventListener("click", (e) => { if (e.target.tagName === "BUTTON") applyPrinter(e.target.dataset.v, true); });
  applyPrinter(localStorage.getItem("printer") || "A1 mini 0.4");
  $("#newForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const byIdea = state.mode === "idea";
    const files = byIdea ? ideas() : state.files;
    if (!files.length) return;
    const batch = files.length > 1 ? `batch-${Date.now().toString(36)}` : "";
    $("#go").disabled = true;
    let made = 0, first = null;
    try {
      for (const f of files) {
        $("#go").textContent = files.length > 1 ? `Sending ${made + 1} of ${files.length}…` : "Sending…";
        const fd = new FormData();
        if (byIdea) {
          fd.append("idea", f);
          fd.append("name", files.length > 1 ? "" : $("#name").value.trim());
          fd.append("gate_picture", $("#gatePicture").checked ? "1" : "0");
          state.refs.forEach((r) => fd.append("ref", r, r.name));
          fd.append("ref_cutout", $("#refCut").checked ? "1" : "0");
          fd.append("style", $("#ideaStyle .on").dataset.v);
          fd.append("base", $("#ideaBase").checked ? "1" : "0");
        } else {
          fd.append("image", f, f.name);
          fd.append("name", files.length > 1 ? f.name.replace(/\.[^.]+$/, "") : ($("#name").value || $("#name").placeholder));
        }
        fd.append("height_mm", $("#height").value);
        fd.append("colours", $("#colours .on").textContent);
        fd.append("printer", $("#printerSeg .on").dataset.v);
        fd.append("palette", $("#paletteSeg .on").dataset.v);
        fd.append("colour_quality", $("#quality .on").dataset.v);
        fd.append("shape_model", $("#shape .on").dataset.v);
        fd.append("seed", $("#seed").value.trim());
        fd.append("gate_shape", $("#gateShape").checked ? "1" : "0");
        fd.append("gate_detail", $("#gateDetail").checked ? "1" : "0");
        fd.append("ink_cleanup", $("#inkClean").checked ? "1" : "0");
        fd.append("batch", batch);
        const r = await fetch("/api/jobs", { method: "POST", body: fd });
        if (!r.ok) throw new Error(`${byIdea ? f.slice(0, 40) : f.name}: ${await r.text()}`);
        const job = await r.json();
        state.jobs[job.id] = job;
        first = first || job.id;
        made++;
      }
      select(first);
      toast(made > 1 ? `Queued ${made} prints. They run one after another; leave the studio running.`
                     : "Started. You can leave this page open or come back later.");
    } catch (err) {
      toast((made ? `Queued ${made}, then stopped. ` : "Could not start: ") + err.message);
      if (first) select(first);
    } finally {
      updateGo();
    }
  });
}

// ---------------------------------------------------------------- history list
function renderList() {
  const jobs = Object.values(state.jobs).sort((a, b) => b.created - a.created);
  $("#count").textContent = jobs.length ? `· ${jobs.length}` : "";
  const list = $("#list");
  if (!jobs.length) {
    list.innerHTML = `<div class="muted" style="padding:8px 4px">Your prints will appear here.</div>`;
    return;
  }
  list.innerHTML = jobs.map((j) => `
    <div class="item ${j.id === state.sel ? "sel" : ""}" data-id="${j.id}">
      <img src="${thumbOf(j)}" alt="" loading="lazy">
      <div style="min-width:0">
        <div class="t">${escapeHtml(j.name)}</div>
        <div class="s"><span class="dot ${j.status}"></span>${statusText[j.status] || j.status} · ${fmtDate(j.created)}</div>
        ${ACTIVE.has(j.status) ? `<div class="mini"><div style="width:${(j.progress * 100).toFixed(1)}%"></div></div>` : ""}
      </div>
    </div>`).join("");
  $$(".item", list).forEach((el) => el.addEventListener("click", () => select(el.dataset.id)));
}

function escapeHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// ---------------------------------------------------------------- job view
function select(id) {
  state.sel = id;
  state.model = null;
  state.autoTab = true;
  state.lastShot = null;
  state._modelCount = undefined;          // the first render of a job sets the baseline
  setTab("live");
  render();
}

function setTab(tab) {
  state.tab = tab;
  $$("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === tab));
  $$(".tabBody").forEach((b) => (b.hidden = b.dataset.body !== tab));
}

function render() {
  renderList();
  const job = state.jobs[state.sel];
  $("#empty").hidden = !!job;
  $("#job").hidden = !job;
  if (!job) return;

  $("#jobThumb").src = thumbOf(job);
  $("#jobName").textContent = job.name;
  const chip = $("#jobStatus");
  chip.className = `chip ${job.status}`;
  chip.textContent = statusText[job.status] || job.status;
  const p = job.params || {};
  $("#jobMeta").textContent = [PRINTER_NAMES[p.printer] || p.printer, `${p.height_mm} mm`,
    `${p.colours} colours${p.palette === "distinct" ? " (real Bambu)" : ""}`, p.colour_quality === "best" ? "best colour" : "fast colour",
    shapeModelName(p.shape_model), `seed ${p.seed}`, fmtDate(job.created),
    ...(p.ink_cleanup ? ["outlines cleaned"] : []), ...(p.idea ? ["from a description"] : []), ...(job.side_view ? ["shape rescued with a side view"] : []), ...(p.batch ? ["batch"] : [])].join(" · ");
  const pct = Math.round((job.progress || 0) * 100);
  const bar = $("#jobBar");
  bar.style.width = `${pct}%`;
  bar.classList.toggle("live", job.status === "running" || job.status === "queued");
  $("#jobPct").textContent = `${pct}%`;
  const elapsed = job.started ? ((job.finished || Date.now() / 1000) - job.started) : null;
  $("#jobEta").textContent = job.status === "running"
    ? `${fmtDur(elapsed)} elapsed${job.eta_seconds != null ? ` · about ${fmtDur(job.eta_seconds)} left` : ""}`
    : job.status === "paused" ? "paused at a checkpoint"
    : job.status === "imagining" ? ((job.stages.picture || {}).step || "making the picture")
    : job.finished && job.started ? `took ${fmtDur(elapsed)}` : job.status === "queued" ? "waiting for the GPU" : "";
  $("#cancelBtn").hidden = !ACTIVE.has(job.status) || job.status === "paused";
  renderIdea(job);
  $("#removeBtn").hidden = ACTIVE.has(job.status);

  renderGate(job);
  renderStages(job);
  renderLive(job);
  renderModels(job);
  renderShots(job);
  renderResult(job);
  const err = $("#errorBox");
  err.hidden = !job.error || job.status === "done";
  const why = job.summary && job.summary.message ? ` Bambu Studio said: ${job.summary.message.trim()}` : "";
  err.innerHTML = !job.error ? "" : job.can_retry_print
    ? `<div>The model and its colours are made, but the print file failed Bambu's slice check.${escapeHtml(why)}</div>
       <button id="retryPrint" class="primary" ${job.recolouring ? "disabled" : ""}>${job.recolouring ? "Making the print file…" : "Retry the print file"}</button>`
    : job.can_rerun_print
    ? `<div>${escapeHtml(`Stopped in the last step: ${job.error}`)}</div>
       <div>Everything before it is made; running just the print step again takes about 3 minutes.</div>
       <button id="rerunPrint" class="primary">Run the print step again</button>`
    : escapeHtml(`Stopped: ${job.error}`);
  const rr = $("#rerunPrint");
  if (rr) rr.addEventListener("click", async () => {
    rr.disabled = true; rr.textContent = "Starting…";
    try { await post(`/api/jobs/${job.id}/rerun-print`); } catch (e) { toast(e.message); rr.disabled = false; rr.textContent = "Run the print step again"; }
  });
  const rp = $("#retryPrint");
  if (rp) rp.addEventListener("click", async () => {
    rp.disabled = true; rp.textContent = "Making the print file…";
    try {
      const r = await fetch(`/api/jobs/${job.id}/recolour`, { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ palette: job.summary.palette }) });
      if (!r.ok) throw new Error(await r.text());
    } catch (e) { toast(e.message); rp.disabled = false; rp.textContent = "Retry the print file"; }
  });
}

// The printer: how many filament colours it takes at once and how tall a print can be.
const PRINTER_NAMES = { "A1 mini 0.4": "A1 mini", "A1 0.4": "A1", "P1S 0.4": "P1S", "X1C 0.4": "X1 Carbon", "H3C 0.4": "H3C" };
function printerInfo(id) {
  return (state.printers || []).find((p) => p.id === id)
    || { id, colours: id === "H3C 0.4" ? 9 : 4, height_mm: id === "H3C 0.4" ? 325 : 180, installed: true };
}

function applyPrinter(id, chosen) {
  if (!$(`#printerSeg [data-v="${id}"]`)) id = "A1 mini 0.4";
  $$("#printerSeg button").forEach((b) => b.classList.toggle("on", b.dataset.v === id));
  const p = printerInfo(id);
  const cols = $$("#colours button");
  cols.forEach((b, i) => { b.hidden = i >= p.colours; });
  const on = $("#colours .on");
  if (!on || on.hidden) {
    cols.forEach((b) => b.classList.remove("on"));
    cols[Math.min(p.colours, 4) - 1].classList.add("on");
  }
  const h = $("#height");
  h.max = Math.min(p.height_mm, 320);
  if (+h.value > +h.max) { h.value = h.max; $("#heightVal").textContent = `${h.value} mm`; }
  $("#printerNote").textContent = `Bambu Lab ${PRINTER_NAMES[id] || id} · 0.4 mm · PLA Basic`
    + (p.installed ? "" : " · update Bambu Studio to 2.9.1 or later for this printer");
  $("#printerNote").classList.toggle("warn", !p.installed);
  if (chosen) localStorage.setItem("printer", id);
}

function shapeModelName(m) {
  return { pixal3d: "Pixal3D", vecshape: "VecShape + Direct3D-V3" }[m] || "TRELLIS.2";
}

// The shape model's name, for jobs made before the studio labelled Pixal3D runs correctly.
function shapeName(job, text) {
  return (job.params || {}).shape_model === "pixal3d" ? String(text).replace("TRELLIS.2", "Pixal3D") : text;
}

// How deep the shape came out (measured by the studio when the shape model is ready).
function slabText(job) {
  const c = job.shape_check;
  if (!c || c.level === "ok") return null;
  const pct = Math.round(c.depth * 100);
  const pixal = ["pixal3d", "vecshape"].includes((job.params || {}).shape_model);
  const fix = pixal ? "Try another for a new seed."
    : job.side_view ? "This already used a side view; try another for a new seed, or start again with Pixal3D."
    : state.sideView ? "Try with a side view: FLUX draws the figure from the side and the shape is built from both (best fix for flat cartoons)."
    : "Try another for a new seed, or start again with Pixal3D, which handles flat cartoons better.";
  return c.level === "flat"
    ? { cls: "flat", text: `This shape looks like a flat slab: it is only ${pct}% as deep as it is wide, so it would print like a cardboard cut-out. ${fix}` }
    : { cls: "", text: `This shape is shallow: ${pct}% as deep as it is wide. Turn it sideways to check. ${fix}` };
}

function renderGate(job) {
  const box = $("#gate");
  const g = job.status === "paused" && GATE_TEXT[job.gate];
  box.hidden = !g;
  if (!g) { state.gateShown = null; return; }
  const [title, body, model] = g;
  $("#gateTitle").textContent = title + (job.tries > 1 ? ` · try ${job.tries}` : "");
  $("#gateBody").textContent = body;
  const slab = job.gate === "shape" ? slabText(job) : null;
  $("#gateWarn").hidden = !slab;
  if (slab) { $("#gateWarn").className = `gateWarn ${slab.cls}`; $("#gateWarn").textContent = slab.text; }
  $("#gateSide").hidden = !(job.gate === "shape" && slab && state.sideView && (job.params || {}).shape_model === "trellis2");
  $("#gateGo").textContent = job.gate === "picture" ? "Use this picture" : "Looks good, continue";
  $("#gateRetry").textContent = job.gate === "picture" ? "Draw 4 more" : "Try another";
  if (!model) { ["#gateGo", "#gateRetry", "#gateStop"].forEach((s) => ($(s).disabled = false)); return; }
  const key = `${job.id}:${job.gate}:${job.tries || 1}`;
  if (state.gateShown !== key) {            // first time at this checkpoint: show its model
    state.gateShown = key;
    state.model = model;
    state.wantModel = model;                 // switch to it as soon as its preview is ready
    state._userPicked = true;
    state.autoTab = false;
    setTab("model");
  }
  if (!(job.models || {})[model]) $("#modelEmpty").textContent = "Preparing the 3D preview…";
  ["#gateGo", "#gateRetry", "#gateStop", "#gateSide"].forEach((s) => ($(s).disabled = false));
}

// At a checkpoint the next stage says it is waiting for you (the buttons are at the top of the job,
// often scrolled out of sight); clicking it scrolls back to them.
const GATE_WORDS = { picture: "pick a picture", shape: "check the shape", detail: "check the detail" };
function waitingStage(job) {
  if (job.status !== "paused" || !job.gate) return null;
  return Object.keys(job.stages).find((k) => !["done", "cached"].includes(job.stages[k].state)) || null;
}

// The picture a stage made (its latest progress shot; the chosen picture for "Picture"), so a
// stage in the Progress list can be clicked to see it full size.
function stageShot(job, key) {
  const im = job.imagine;
  if (key === "picture" && im && im.chosen != null && im.candidates[im.chosen]) {
    return { file: im.candidates[im.chosen].file, label: `The picture used (picture ${im.chosen + 1})` };
  }
  // What the stage made, not its working images: Painting's colour views, not its setup mask or normals
  const shots = (job.shots || []).filter((s) => s.stage === key && !/mask|setup/i.test(s.label));
  const views = shots.filter((s) => /colour views/i.test(s.label));
  const pick = views.length ? views : shots;
  return pick.length ? pick[pick.length - 1] : null;
}

function renderStages(job) {
  const order = Object.keys(job.stages);
  const waiting = waitingStage(job);
  $("#stages").innerHTML = order.map((k, i) => {
    const s = job.stages[k];
    if (k === waiting) {
      return `<li class="stage waiting" title="Go to the checkpoint buttons">
      <span class="ico">⏸</span>
      <div><div class="nm">${s.title}</div><div class="ds">Waiting for you: ${GATE_WORDS[job.gate] || "check the result"}, then continue ↑</div></div>
      <span class="tm">your turn</span>
    </li>`;
    }
    const icon = s.state === "done" || s.state === "cached" ? "✓" : s.state === "failed" ? "!" : String(i + 1);
    const time = s.state === "running" && s.started ? fmtDur(Date.now() / 1000 - s.started)
      : s.seconds ? fmtDur(s.seconds) : s.state === "cached" ? "reused" : "";
    const step = s.state === "running" && s.step ? ` · ${String(s.step).match(/^\d+(\/\d+)?$/) ? `step ${s.step}` : s.step}` : "";
    const shot = stageShot(job, k);
    return `<li class="stage ${s.state}${shot ? " hasShot" : ""}" data-stage="${k}"${shot ? ` title="Show what this step made"` : ""}>
      <span class="ico">${icon}</span>
      <div><div class="nm">${s.title}${shot ? ` <span class="shotLink">⤢</span>` : ""}</div><div class="ds">${shapeName(job, s.description)}${step}</div></div>
      <span class="tm">${time}</span>
      <div class="sb"><div style="width:${Math.round((s.fraction || 0) * 100)}%"></div></div>
    </li>`;
  }).join("");
}

function latestVisual(job) {
  const shots = job.shots || [];
  return shots.length ? shots[shots.length - 1] : null;
}

function renderLive(job) {
  const live = $("#live");
  const shot = latestVisual(job);
  const key = shot ? shot.file : `wait-${job.status}-${job.current_stage}`;
  if (state.lastShot === key) return;
  state.lastShot = key;
  if (shot) {
    live.innerHTML = `<img src="${fileUrl(job, shot.file)}" alt=""><span class="cap">${escapeHtml(shot.label)}</span>`;
  } else if (ACTIVE.has(job.status)) {
    const st = job.current_stage ? job.stages[job.current_stage] : null;
    live.innerHTML = `<div class="wait"><div class="spinner"></div><div>${st ? escapeHtml(st.description) : "Getting ready"}…</div></div>`;
  } else {
    live.innerHTML = `<img src="${thumbOf(job)}" alt=""><span class="cap">${job.imagine ? "The picture" : "Your picture"}</span>`;
  }
}

const MODEL_ORDER = ["coarse", "detail", "painted", "print"];
function renderModels(job) {
  const models = job.models || {};
  const keys = MODEL_ORDER.filter((k) => models[k]);
  $('#tabs [data-tab="model"]').textContent = keys.length ? `3D (${keys.length})` : "3D";
  // A new model arrived: show it, unless the person chose a tab themselves.
  if (state.autoTab && keys.length > (state._modelCount ?? 0) && state._modelCount !== undefined) setTab("model");
  state._modelCount = keys.length;
  $("#modelEmpty").hidden = keys.length > 0;
  // warn under the 3D view while the shape is shown (the checkpoint card says it too)
  const slab = slabText(job);
  const showSlab = !!slab && keys.length > 0 && state.model === "coarse" && !(job.status === "paused" && job.gate === "shape");
  $("#modelWarn").hidden = !showSlab;
  if (showSlab) { $("#modelWarn").className = `modelWarn ${slab.cls}`; $("#modelWarn").textContent = slab.text; }
  $("#mv").style.display = keys.length ? "" : "none";
  if (!keys.length) { $("#modelBar").innerHTML = ""; return; }
  const newest = keys[keys.length - 1];
  if (state.wantModel && models[state.wantModel]) { state.model = state.wantModel; state.wantModel = null; }
  else if (!state.model || !models[state.model] || state._userPicked !== true) state.model = newest;
  $("#modelBar").innerHTML = keys.map((k) => `<button data-k="${k}" class="${k === state.model ? "on" : ""}">${shapeName(job, models[k].label)}</button>`).join("");
  $$("#modelBar button").forEach((b) => b.addEventListener("click", () => { state.model = b.dataset.k; state._userPicked = true; renderModels(job); }));
  const src = fileUrl(job, models[state.model].file);
  const mv = $("#mv");
  if (mv.getAttribute("src") !== src) mv.setAttribute("src", src);
  if (state.autoTab && state._seenModels !== keys.length) {
    state._seenModels = keys.length;
    if (keys.includes("print") && job.status === "done") setTab("model");
  }
}

function renderShots(job) {
  const shots = job.shots || [];
  $("#shotCount").textContent = shots.length ? `(${shots.length})` : "";
  const el = $("#shots");
  if (el.dataset.n === String(shots.length) && el.dataset.id === job.id) return;
  el.dataset.n = shots.length;
  el.dataset.id = job.id;
  el.innerHTML = shots.length ? shots.slice().reverse().map((s) => `
    <div class="shot" data-src="${fileUrl(job, s.file)}" data-cap="${escapeHtml(s.label)}">
      <img src="${fileUrl(job, s.file)}" alt="" loading="lazy"><span>${escapeHtml(s.label)}</span></div>`).join("")
    : `<div class="muted">Progress shots appear here while the job runs.</div>`;
  $$(".shot", el).forEach((s) => s.addEventListener("click", () => {
    const lb = $("#lightbox");
    $("img", lb).src = s.dataset.src;
    $(".lbCap", lb).textContent = s.dataset.cap;
    lb.hidden = false;
  }));
}

function renderResult(job) {
  const box = $("#result");
  const sm = job.summary;
  box.hidden = !(job.status === "done" && job.project);
  if (box.hidden) return;
  $("#dlBtn").href = fileUrl(job, "project.3mf");
  const stats = [];
  if (sm && sm.sliced) {
    const printer = (job.params || {}).printer || "A1 mini 0.4";
    stats.push([`${sm.print_hours} h`, `Print time (${PRINTER_NAMES[printer] || printer})`]);
    // The H3C's tools each hold a filament: colour changes are tool swaps, not filament swaps with purging
    stats.push(printer === "H3C 0.4" ? [sm.colour_changes || "none", "Filament swaps · its 9 tools swap colours without purging"]
      : [sm.colour_changes, "Colour changes"]);
    stats.push([`${Math.round(sm.filament_g)} g`, `Filament · ${Math.round(sm.model_g)} g in the model`]);
  } else {
    stats.push(["—", sm && sm.slice_failed ? "Not sliced yet: check it in Bambu Studio" : "Slice check did not run"]);
  }
  if (sm && sm.size_mm) stats.push([`${sm.size_mm.map((x) => Math.round(x)).join(" × ")}`, "Size in mm"]);
  $("#stats").innerHTML = stats.map(([b, s]) => `<div class="stat"><b>${b}</b><span>${s}</span></div>`).join("");
  const pal = (sm && sm.palette) || [];
  const names = (sm && sm.names) || [];
  $("#palette").innerHTML = pal.map((hex, i) => `
    <div class="sw"><i style="background:${hex}"></i><div>${names[i] ? escapeHtml(names[i].replace(/^PLA /, "")) : `Filament ${i + 1}`}<br><b>${hex}</b>${sm.per_filament_g ? ` · ${Math.round(sm.per_filament_g[i] || 0)} g` : ""}</div></div>`).join("");
  renderRecolour(job);
  renderSplit(job);
  const w = sm && sm.warning;
  $("#warn").hidden = !w;
  $("#warn").textContent = !w ? "" : sm.slice_failed ? w
    : `Bambu Studio says: ${w}` + (/floating|support/i.test(w) ? " Turn on supports (tree supports suit figures) before printing." : "");
}

// ---------------------------------------------------------------- split into pieces (experimental)
function renderSplit(job) {
  const busy = !!job.splitting, sp = job.split;
  $("#splitGo").disabled = busy;
  $("#splitGo").textContent = busy ? "Splitting…" : sp ? "Split again" : "Split";
  $("#splitState").textContent = busy ? "Finding the parts and cutting (2–3 minutes)…" : job.split_error || "";
  $("#splitResult").hidden = !sp || busy;
  if (!sp || busy) return;
  const bits = [`${sp.pieces} pieces`, `${sp.pegs} of ${sp.joints} joints pegged`];
  if (sp.sliced) bits.push(`${sp.print_hours} h print`, `${sp.colour_changes} colour changes`);
  else bits.push("not sliced yet: arrange it in Bambu Studio");
  $("#splitStats").textContent = bits.join(" · ");
  $("#splitDl").href = fileUrl(job, "split.3mf");
}

// ---------------------------------------------------------------- choose filament colours
function renderRecolour(job) {
  const busy = !!job.recolouring;
  $("#recolourBtn").hidden = busy || (state.recolour && state.recolour.id === job.id);
  $("#recolourState").textContent = busy ? "Remaking the print file with your colours…"
    : job.recolour_error ? job.recolour_error
    : job.recolours ? `Colours chosen by you (remake ${job.recolours}).` : "";
  const editing = state.recolour && state.recolour.id === job.id && !busy;
  $("#recolourEdit").hidden = !editing;
  if (!editing) return;
  const cols = state.recolour.colours;
  $("#recolourSwatches").innerHTML = cols.map((hex, i) => `
    <div class="rcs"><input type="color" value="${hex}" data-i="${i}"><code>${hex.toUpperCase()}</code>
    ${cols.length > 1 ? `<button data-drop="${i}" title="Drop this colour">✕</button>` : ""}</div>`).join("")
    + (cols.length < printerInfo((job.params || {}).printer || "A1 mini 0.4").colours ? `<button class="rcsAdd" id="rcsAdd">+ Add colour</button>` : "");
  $$('#recolourSwatches input[type=color]').forEach((el) => el.addEventListener("input", () => {
    cols[+el.dataset.i] = el.value;
    el.nextElementSibling.textContent = el.value.toUpperCase();
  }));
  $$("#recolourSwatches [data-drop]").forEach((b) => b.addEventListener("click", () => {
    cols.splice(+b.dataset.drop, 1); renderRecolour(job);
  }));
  const add = $("#rcsAdd");
  if (add) add.addEventListener("click", () => { cols.push("#808080"); renderRecolour(job); });
}

// ---------------------------------------------------------------- actions
async function postJson(url, body) {
  const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

// ---------------------------------------------------------------- made from a description
function openLightbox(src, caption) {
  $("#lightbox img").src = src;
  $("#lightbox .lbCap").textContent = caption || "";
  $("#lightbox").hidden = false;
}
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("#lightbox").hidden) $("#lightbox").hidden = true; });

function bestOf(job) {
  const c = job.imagine.candidates;
  return c.length ? c.reduce((b, x, i) => ((x.score ?? -99) > (c[b].score ?? -99) ? i : b), 0) : 0;
}
function pickOf(job) {
  const p = state.pick[job.id];
  return p != null && p < job.imagine.candidates.length ? p : bestOf(job);
}
function renderIdea(job) {
  const card = $("#ideaCard");
  const im = job.imagine;
  card.hidden = !im;
  if (!im) return;
  const choosing = job.status === "paused" && job.gate === "picture";
  const p = job.params || {};
  $("#ideaMeta").textContent = [`“${p.idea}”`, p.picture_model === "flux3" ? "FLUX 3 Image Klein" : "FLUX.2 Klein 9B",
    p.style === "realistic" ? "realistic" : "figurine", p.base === false ? "no base" : "",
    (p.refs || []).length ? `${p.refs.length} reference photo${p.refs.length > 1 ? "s" : ""}${p.ref_cutout === false ? "" : " (cut out)"}` : "",
    im.candidates.length ? `${im.candidates.length} pictures` : ""].filter(Boolean).join(" · ");
  $("#ideaRefs").innerHTML = (p.refs || []).map((r) => `<img src="${fileUrl(job, r)}" alt="" title="Reference photo (click to enlarge)">`).join("");
  $$("#ideaRefs img").forEach((el) => el.addEventListener("click", () => openLightbox(el.src, "Reference photo")));
  $("#ideaRefs").hidden = !(p.refs || []).length;
  const sel = choosing ? pickOf(job) : im.chosen;
  const key = JSON.stringify([job.id, im.candidates.map((c) => c.score), sel, im.chosen, choosing]);
  if (state._ideaKey !== key) {
    state._ideaKey = key;
    $("#pickGrid").innerHTML = im.candidates.map((c, i) => {
      const ch = c.check || {};
      const scored = c.score != null;
      const why = !scored ? "" : c.pixels && c.pixels.cropped ? "cut off at the edge" : ch.problem || "";
      return `<button type="button" class="pick ${i === sel ? (choosing ? "sel" : "chosen") : ""}" data-i="${i}" title="${escapeHtml(why)}">
        <img src="${fileUrl(job, c.file)}" alt="" loading="lazy">
        ${why && c.score < 20 ? `<span class="why">${escapeHtml(why)}</span>` : ""}
        <span class="sc ${scored && c.score < 12 ? "bad" : ""}">${i === im.chosen ? "used · " : ""}${scored ? `score ${Math.round(c.score)}` : "checking…"}</span>
        <span class="zoom" data-zoom="${i}" title="Show this picture full size">⤢</span></button>`;
    }).join("") || `<div class="muted">${escapeHtml((job.stages.picture || {}).step || "Waiting for the GPU")}…</div>`;
    const big = (i) => openLightbox(fileUrl(job, im.candidates[i].file), `Picture ${i + 1}`
      + (im.candidates[i].score != null ? ` · score ${Math.round(im.candidates[i].score)}` : ""));
    $$("#pickGrid .pick").forEach((b) => {
      b.addEventListener("click", (ev) => {
        const i = +b.dataset.i;
        if (ev.target.closest(".zoom")) { big(i); return; }          // the corner button: full size, keep the choice
        if (job.status === "paused" && job.gate === "picture") { state.pick[job.id] = i; renderIdea(job); }
        else big(i);
      });
      b.addEventListener("dblclick", () => big(+b.dataset.i));       // double-click: full size as well
    });
  }
  const ta = $("#promptText");
  if (document.activeElement !== ta && ta.dataset.job !== `${job.id}:${im.prompt}`) {
    ta.value = im.prompt || "";
    ta.dataset.job = `${job.id}:${im.prompt}`;
  }
  ta.readOnly = !choosing;
  $(".promptActions").hidden = !choosing;
}

async function post(url, method = "POST") {
  const r = await fetch(url, { method });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}
function initActions() {
  $$("#tabs button").forEach((b) => b.addEventListener("click", () => { state.autoTab = false; setTab(b.dataset.tab); }));
  $("#lightbox").addEventListener("click", () => ($("#lightbox").hidden = true));
  $("#stages").addEventListener("click", (e) => {
    if (e.target.closest(".stage.waiting")) { $("#gate").scrollIntoView({ behavior: "smooth", block: "center" }); return; }
    const row = e.target.closest(".stage.hasShot");
    const job = state.jobs[state.sel];
    const shot = row && job && stageShot(job, row.dataset.stage);
    if (shot) openLightbox(fileUrl(job, shot.file), shot.label);
  });
  $("#cancelBtn").addEventListener("click", async () => {
    if (!confirm("Cancel this job?")) return;
    try { await post(`/api/jobs/${state.sel}/cancel`); toast("Cancelling…"); } catch (e) { toast(e.message); }
  });
  $("#removeBtn").addEventListener("click", async () => {
    if (!confirm("Remove this job and its files?")) return;
    try { await post(`/api/jobs/${state.sel}`, "DELETE"); delete state.jobs[state.sel]; state.sel = null; render(); } catch (e) { toast(e.message); }
  });
  const gateAction = (sel, path, msg) => $(sel).addEventListener("click", async () => {
    ["#gateGo", "#gateRetry", "#gateStop", "#gateSide"].forEach((s) => ($(s).disabled = true));
    const job = state.jobs[state.sel];
    const picking = job && job.gate === "picture" && path === "continue";
    try {
      await postJson(`/api/jobs/${state.sel}/${path}`, picking ? { pick: pickOf(job) } : {});
      toast(job && job.gate === "picture" ? (path === "continue" ? "Building the 3D model from this picture…"
        : path === "retry" ? "Drawing 4 more pictures…" : msg) : msg);
      state.autoTab = true; state._userPicked = false;
    }
    catch (e) { toast(e.message); ["#gateGo", "#gateRetry", "#gateStop", "#gateSide"].forEach((s) => ($(s).disabled = false)); }
  });
  gateAction("#gateGo", "continue", "Continuing…");
  gateAction("#gateRetry", "retry", "Trying again with a new seed…");
  gateAction("#gateStop", "cancel", "Stopped.");
  gateAction("#gateSide", "side-view", "Drawing a side view, then building the shape from both views…");
  $("#promptRedraw").addEventListener("click", async () => {
    try { await postJson(`/api/jobs/${state.sel}/retry`, { prompt: $("#promptText").value }); toast("Drawing 4 pictures with your prompt…"); }
    catch (e) { toast(e.message); }
  });
  $("#promptRewrite").addEventListener("click", async () => {
    try { await postJson(`/api/jobs/${state.sel}/retry`, { rewrite: true }); toast("Writing a new prompt and drawing 4 pictures…"); }
    catch (e) { toast(e.message); }
  });
  $("#bambuBtn").addEventListener("click", async () => {
    try { await post(`/api/jobs/${state.sel}/open-bambu`); toast("Opening Bambu Studio…"); } catch (e) { toast(e.message); }
  });
  $("#stopAll").addEventListener("click", async () => {
    const live = Object.values(state.jobs).filter((j) => ACTIVE.has(j.status)).length;
    const what = live ? `This cancels ${live} job${live > 1 ? "s" : ""}, stops the engine and frees the graphics memory.`
                      : "Nothing is running. This frees the graphics memory the engine is holding.";
    if (!confirm(`Stop everything?

${what}`)) return;
    const btn = $("#stopAll");
    btn.disabled = true; btn.classList.add("busy"); $("span", btn).textContent = "Stopping…";
    try {
      const r = await post("/api/stop-all");
      const gb = (m) => (m / 1024).toFixed(1);
      const parts = [r.stopped.length ? `Stopped ${r.stopped.length} job${r.stopped.length > 1 ? "s" : ""}` : "Nothing was running"];
      if (r.gpu_before != null && r.gpu_after != null) parts.push(`GPU memory ${gb(r.gpu_before)} → ${gb(r.gpu_after)} GB`);
      if (r.engine_restarted) parts.push("engine restarting (about 20 s)");
      const busy = (r.others || []).filter((o) => !o.freed);
      if (busy.length) parts.push("your other ComfyUI is busy, so it was left alone");
      toast(parts.join(" · "));
      pollStatus();
    } catch (e) { toast(e.message); }
    finally { btn.disabled = false; btn.classList.remove("busy"); $("span", btn).textContent = "Stop everything"; }
  });
  $("#recolourBtn").addEventListener("click", () => {
    const job = state.jobs[state.sel];
    state.recolour = { id: job.id, colours: [...((job.summary && job.summary.palette) || [])] };
    renderRecolour(job);
  });
  $("#recolourCancel").addEventListener("click", () => { state.recolour = null; renderRecolour(state.jobs[state.sel]); });
  $("#recolourGo").addEventListener("click", async () => {
    const job = state.jobs[state.sel];
    try {
      await fetch(`/api/jobs/${job.id}/recolour`, { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ palette: state.recolour.colours }) }).then(async (r) => { if (!r.ok) throw new Error(await r.text()); });
      state.recolour = null;
      job.recolouring = true;
      renderRecolour(job);
      toast("Remaking the print file with your colours (about a minute)…");
    } catch (e) { toast(e.message); }
  });
  $("#splitGo").addEventListener("click", async () => {
    const job = state.jobs[state.sel];
    try {
      const r = await fetch(`/api/jobs/${job.id}/split`, { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pieces: +$("#splitN").value }) });
      if (!r.ok) throw new Error(await r.text());
      job.splitting = true; renderSplit(job);
    } catch (e) { toast(e.message); }
  });
  $("#splitBambu").addEventListener("click", async () => {
    try { await post(`/api/jobs/${state.sel}/open-bambu?what=split`); toast("Opening the pieces in Bambu Studio…"); }
    catch (e) { toast(e.message); }
  });
  $("#folderBtn").addEventListener("click", async () => {
    try { await post(`/api/jobs/${state.sel}/open-folder`); } catch (e) { toast(e.message); }
  });
}

// ---------------------------------------------------------------- live updates
function setEngine(e) {
  const pill = $("#enginePill");
  pill.className = "pill " + (e.state === "ready" ? "ok" : e.state === "error" ? "err" : "busy");
  $("span", pill).textContent = e.state === "ready" ? "Engine ready" : e.state === "error" ? "Engine error" : "Engine starting";
  pill.title = e.detail || "";
}

function connect() {
  const es = new EventSource("/api/events");
  es.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.type === "job") {
      state.jobs[msg.job.id] = msg.job;
      if (!state.sel) state.sel = msg.job.id;
      if (msg.job.id === state.sel) render(); else renderList();
    } else if (msg.type === "engine") {
      setEngine(msg.engine);
    } else if (msg.type === "removed") {
      delete state.jobs[msg.id];
      if (state.sel === msg.id) state.sel = null;
      render();
    }
  };
  es.onerror = () => { setEngine({ state: "starting", detail: "Reconnecting to the studio" }); };
}

async function pollStatus() {
  try {
    const s = await (await fetch("/api/status")).json();
    setEngine(s.engine);
    $(".splitBox").hidden = !s.split_installed;     // optional feature: only once installed
    state.sideView = !!s.side_view;
    if (s.printers && !state.printers) {
      state.printers = s.printers;
      applyPrinter($("#printerSeg .on").dataset.v);     // the real limits, now that the studio has sent them
    }
    $("#shapeVec").hidden = !s.vecshape;            // optional: VecShape + Direct3D-V3 once installed
    if (!s.vecshape && $("#shapeVec").classList.contains("on")) {
      $("#shapeVec").classList.remove("on");
      $('#shape [data-v="trellis2"]').classList.add("on");
    }
    const im = s.imagine || {};
    $("#source").hidden = !im.available;             // describe-it needs the LLM and a picture model
    if (im.model) $("#ideaModel").textContent = im.model;
    if (s.gpu) $("#gpuPill span").textContent = `GPU ${s.gpu.util}% · ${(s.gpu.mem_used / 1024).toFixed(1)}/${(s.gpu.mem_total / 1024).toFixed(0)} GB`;
  } catch { /* studio restarting */ }
}

async function init() {
  initForm();
  initActions();
  const jobs = await (await fetch("/api/jobs")).json();
  jobs.forEach((j) => (state.jobs[j.id] = j));
  const running = jobs.find((j) => ACTIVE.has(j.status));
  state.sel = running ? running.id : null;
  // Deep links: ?job=<id>&tab=model|shots|live&model=coarse|detail|painted|print
  const q = new URLSearchParams(location.search);
  if (q.get("job") && state.jobs[q.get("job")]) {
    select(q.get("job"));
    if (q.get("model")) { state.wantModel = q.get("model"); state._userPicked = true; }
    if (q.get("tab")) { state.autoTab = false; setTab(q.get("tab")); }
    if (q.get("still")) { $("#mv").removeAttribute("auto-rotate"); $("#mv").cameraOrbit = `${q.get("still")}deg 80deg auto`; }
  }
  render();
  connect();
  pollStatus();
  setInterval(pollStatus, 4000);
  setInterval(() => { const j = state.jobs[state.sel]; if (j && ACTIVE.has(j.status)) { renderStages(j); render(); } }, 1000);
}
init();
