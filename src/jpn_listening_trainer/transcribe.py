"""Generate a self-contained HTML page for segment-by-segment transcription practice."""

import hashlib
import html
import json
from importlib.resources import files
from pathlib import Path

from jpn_listening_trainer.models import Turn
from jpn_listening_trainer.quiz import audio_data_uri, dialog_id, json_for_script


def generate_transcription_html(dialog: str, output_file: str | None = None):
    """`dialog` is a dialog folder or its dialog.json; the page defaults to <folder>/transcribe.html."""
    dialog_path = Path(dialog)
    if dialog_path.is_dir():
        dialog_path = dialog_path / "dialog.json"
    dialog_dir = dialog_path.parent
    output_path = Path(output_file) if output_file else dialog_dir / "transcribe.html"

    raw = dialog_path.read_text(encoding="utf-8")
    # Only the dialog turns are needed, so don't validate the rest of the exercise.
    turns = [Turn.model_validate(t) for t in json.loads(raw)["dialog"]]

    segments = []
    for ti, turn in enumerate(turns):
        if not turn.audio_segments or len(turn.audio_segments) != len(turn.segments):
            raise SystemExit(
                f"Turn {ti} of {dialog_path} has no per-segment audio. "
                "Run `jpn-lt split_dialog` on this dialog first."
            )
        if len(turn.readings) != len(turn.segments):
            raise SystemExit(
                f"Turn {ti} of {dialog_path} has {len(turn.readings)} readings for "
                f"{len(turn.segments)} segments; there must be one reading per segment."
            )
        normalized = turn.normalized_segments or turn.segments
        for si, (text, norm, reading, audio) in enumerate(
            zip(turn.segments, normalized, turn.readings, turn.audio_segments)
        ):
            audio_rel = str(audio).replace("\\", "/")
            audio_file = dialog_dir / audio_rel
            if not audio_file.is_file():
                raise SystemExit(f"Missing segment audio: {audio_file}")
            segments.append({
                "turn": ti,
                "segment": si,
                "speaker": turn.speaker,
                "audio": audio_rel,
                "text": text,
                "normalized_text": norm,
                "reading": reading,
                "mora_timings": turn.mora_timings[si] if turn.mora_timings else None,
                "src": audio_data_uri(audio_file),
            })

    data = {
        "dialog_id": dialog_id(dialog_path),
        "dialog_file": str(dialog_path),
        "dialog_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        "segments": segments,
    }

    romaji_js = files("jpn_listening_trainer").joinpath("romaji.js").read_text(encoding="utf-8")
    page = (
        _TEMPLATE
        .replace("__TITLE__", html.escape(data["dialog_id"]))
        .replace("__ROMAJI_JS__", romaji_js)
        .replace("__DATA__", json_for_script(data))
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(page, encoding="utf-8")
    print(output_path)


_TEMPLATE = r"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__ · Transcription</title>
<style>
  :root {
    --bg: #f7f6f3; --card: #ffffff; --text: #1d1d1f; --muted: #6b6b70;
    --border: #e2e0db; --accent: #3b5bdb; --accent-soft: #e7ecff;
    --correct: #2b8a3e; --correct-bg: #ebfbee; --minor: #b06a00; --minor-bg: #fff4e0;
    --wrong: #c92a2a; --wrong-bg: #fff5f5; --warn: #c92a2a;
    --m-del: #1c64d8; --m-ins: #d42020; --m-sub: #e06600;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --bg: #161618; --card: #202023; --text: #ececf0; --muted: #9a9aa2;
      --border: #34343a; --accent: #7c96ff; --accent-soft: #252c4a;
      --correct: #69db7c; --correct-bg: #1b2e20; --minor: #ffb347; --minor-bg: #3a2c14;
      --wrong: #ff8787; --wrong-bg: #331c1c; --warn: #ff8787;
      --m-del: #74a7ff; --m-ins: #ff7b7b; --m-sub: #ffa04d;
    }
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; background: var(--bg); color: var(--text);
    font-family: system-ui, -apple-system, "Hiragino Sans", "Yu Gothic UI", "Noto Sans JP", sans-serif;
    line-height: 1.6;
  }
  main { max-width: 820px; margin: 0 auto; padding: 24px 16px 96px; }
  h1 { font-size: 1.4rem; margin: 0 0 4px; }
  .sub { color: var(--muted); margin: 0 0 16px; font-size: .9rem; }
  kbd { font: inherit; font-size: .8rem; padding: 0 5px; border: 1px solid var(--border); border-radius: 4px; background: var(--card); }
  .row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .toolbar {
    position: sticky; top: 0; z-index: 2; background: var(--bg); padding: 10px 0;
    border-bottom: 1px solid var(--border); margin-bottom: 16px;
  }
  .toolbar .spacer { flex: 1; }
  .speed button { padding: 2px 10px; font-size: .85rem; }
  .speed button.active { background: var(--accent); color: #fff; border-color: var(--accent); }
  .muted { color: var(--muted); font-size: .9rem; }

  .turn { margin: 22px 0 6px; color: var(--muted); font-size: .85rem; font-weight: 600; }
  .seg {
    background: var(--card); border: 1px solid var(--border); border-radius: 12px;
    padding: 12px 14px; margin-bottom: 10px;
  }
  .seg.active { border-color: var(--accent); }
  .seg-head { display: flex; gap: 10px; align-items: center; }
  .seg-num { color: var(--muted); font-size: .8rem; min-width: 2.5em; font-variant-numeric: tabular-nums; }
  .seg audio { flex: 1; height: 36px; min-width: 0; }
  .plays { color: var(--muted); font-size: .8rem; white-space: nowrap; }
  .seg input[type=text] {
    width: 100%; margin-top: 8px; font: inherit; font-size: 1.1rem; padding: 8px 10px;
    border: 1px solid var(--border); border-radius: 8px; background: var(--bg); color: var(--text);
    ime-mode: disabled;
  }
  .seg input[readonly] { background: transparent; border-style: dashed; }
  .seg .warn { color: var(--warn); font-size: .85rem; margin-top: 4px; }
  .seg .actions { margin-top: 8px; }
  .reference { margin-top: 10px; padding: 8px 10px; border-radius: 8px; background: var(--accent-soft); }
  .reference .label { font-size: .75rem; color: var(--muted); }
  .reference .text { font-size: 1.1rem; }
  .reference .reading { font-size: .85rem; color: var(--muted); }
  .align-box { margin: 10px 0 4px; }
  .align { font-size: 1.15rem; line-height: 1.6; overflow-wrap: anywhere; }
  .align .equal { color: var(--text); }
  .align .delete { color: var(--m-del); font-weight: 600; }
  .align .insert { color: var(--m-ins); font-weight: 600; }
  .align .substitute { color: var(--m-sub); font-weight: 600; }
  .align [title] { cursor: help; }
  .align-score { font-size: .9rem; margin-top: 6px; }
  .align-legend { font-size: .75rem; color: var(--muted); margin-top: 2px; }
  .align-legend b { font-weight: 600; }
  .grade button { padding: 4px 12px; font-size: .85rem; }
  .grade button.on[data-g=correct] { background: var(--correct); border-color: var(--correct); color: #fff; }
  .grade button.on[data-g=minor] { background: var(--minor); border-color: var(--minor); color: #fff; }
  .grade button.on[data-g=wrong] { background: var(--wrong); border-color: var(--wrong); color: #fff; }
  .seg.g-correct { border-color: var(--correct); }
  .seg.g-minor { border-color: var(--minor); }
  .seg.g-wrong { border-color: var(--wrong); }

  button {
    font: inherit; padding: 6px 14px; border-radius: 8px; border: 1px solid var(--border);
    background: var(--card); color: var(--text); cursor: pointer;
  }
  button.primary { background: var(--accent); border-color: var(--accent); color: #fff; }
  button:disabled { opacity: .5; cursor: not-allowed; }
  .hidden { display: none !important; }
</style>
</head>
<body>
<main>
  <h1>Transcription</h1>
  <p class="sub">
    Type romaji; it turns into kana as you type (lowercase → ひらがな, UPPERCASE → カタカナ,
    <kbd>-</kbd> → ー, <kbd>nn</kbd> or <kbd>n'</kbd> → ん).
    In a text box, <kbd>Enter</kbd> plays/pauses that segment and <kbd>Ctrl</kbd>+<kbd>Enter</kbd> locks it in.
  </p>

  <div class="toolbar row">
    <span class="row speed muted">Speed:
      <button type="button" data-rate="0.75">0.75×</button>
      <button type="button" data-rate="0.9">0.9×</button>
      <button type="button" data-rate="1" class="active">1×</button>
    </span>
    <span class="spacer"></span>
    <span class="muted" id="progress"></span>
    <button type="button" class="primary" id="save">Save results</button>
    <button type="button" id="reset">Start over</button>
  </div>
  <p class="muted" id="save-status"></p>

  <div id="segments"></div>
</main>

<script>
__ROMAJI_JS__
</script>
<script>
const DATA = __DATA__;
const GRADES = { correct: "Correct", minor: "Minor errors", wrong: "Wrong" };
const STORE_KEY = `transcribe:${location.pathname}:${DATA.dialog_sha256}`;
// Kana, ASCII and the punctuation the converter produces. Anything else (kanji, IME output) is rejected.
const ALLOWED = /^[\x20-\x7e　-〿ぁ-ゖ゛-ゞァ-ー！-～]*$/;

const $ = (id) => document.getElementById(id);
function el(tag, attrs = {}, text) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text !== undefined) e.textContent = text;
  return e;
}
const stripTags = (s) => s.replace(/\[[^\]]*\]/g, "").trim();

// ---------- state (persisted in localStorage so a reload doesn't lose work) ----------
function freshState() {
  return {
    started_at: new Date().toISOString(),
    play_seq: 0,
    playback_rate: 1,
    segments: DATA.segments.map(() => ({
      transcription: "", locked: false, locked_at: null, grade: null, plays: [], alignment: null,
      log: [], play_counts: null,
    })),
  };
}
let state = freshState();
try {
  const saved = JSON.parse(localStorage.getItem(STORE_KEY));
  if (saved && saved.segments?.length === DATA.segments.length) state = saved;
} catch {}
// Progress from before there was a log: a segment that was already started can't have a complete one.
for (const s of state.segments) {
  if (s.log === undefined) s.log = s.transcription || s.plays.length || s.locked ? null : [];
}
function persist() {
  try { localStorage.setItem(STORE_KEY, JSON.stringify(state)); } catch {}
  updateProgress();
}

// ---------- transcription logging ----------
// Everything that happens in a segment until it's locked, in order: each start of the audio with the
// transcription at that time, and each edit. play_counts.py describes and uses this.
const recorders = [];  // per segment: tells which play is open, and can split it
function logEvent(idx, event) {
  const st = state.segments[idx];
  if (st.log && !st.locked) st.log.push({ ...event, t: Date.now() - Date.parse(state.started_at) });
}
// Set the transcription, logging the change. `caret` is where the cursor ended up, which tells apart
// edits next to the same kana. Leave it out for changes that weren't made at the cursor.
function setTranscription(idx, next, caret) {
  const st = state.segments[idx];
  const prev = st.transcription;
  if (next === prev) return;
  const shorter = Math.min(prev.length, next.length);
  let tail = caret === undefined ? -1 : next.length - caret;
  let head = 0;
  if (tail >= 0 && tail <= shorter && prev.endsWith(next.slice(next.length - tail))) {
    while (head < shorter - tail && prev[head] === next[head]) head++;
  } else {
    tail = 0;
    while (head < shorter && prev[head] === next[head]) head++;
    while (tail < shorter - head && prev[prev.length - 1 - tail] === next[next.length - 1 - tail]) tail++;
  }
  const playing = recorders[idx]?.playing();
  logEvent(idx, {
    type: "edit", pos: head,
    removed: prev.slice(head, prev.length - tail), inserted: next.slice(head, next.length - tail),
    play: playing?.seq ?? null, audio_ms: playing?.audio_ms ?? null,
  });
  st.transcription = next;
}

// ---------- playback logging ----------
// Each play is logged as the span of the audio *file* that was heard: start_ms/end_ms are
// positions in the segment's audio, not wall-clock times. A seek or speed change while playing
// closes the current span and opens a new one. `resumes` is the seq of the span that a span carries on
// from, i.e. there was only a pause or speed change in between and no seek. Otherwise it's null.
const players = [];
function attachLogger(audio, idx, onChange) {
  const seg = state.segments[idx];
  let open = null;
  let lastPos = 0;
  let resumable = null;  // seq of the span that playing now would carry on from
  let raf = null;
  const ms = (t) => Math.round(t * 1000);
  const tick = () => { lastPos = audio.currentTime; raf = requestAnimationFrame(tick); };

  function begin(pos, resumes = null) {
    open = { seq: ++state.play_seq, resumes, start_ms: ms(pos), rate: audio.playbackRate, after_lock: seg.locked };
    logEvent(idx, { type: "play", seq: open.seq, start_ms: open.start_ms, text: seg.transcription });
  }
  // Returns what `resumes` should be if the next span carries on from this one
  function end(pos, reason) {
    if (!open) return null;
    open.end_ms = ms(pos);
    open.reason = reason;
    const kept = open.end_ms > open.start_ms;  // drop empty spans (e.g. restart-from-end)
    if (kept) seg.plays.push(open);
    const next = kept ? open.seq : open.resumes;
    open = null;
    persist();
    onChange();
    return next;
  }

  audio.addEventListener("play", () => {
    players.forEach(p => { if (p !== audio && !p.paused) p.pause(); });
    const atEnd = audio.ended || (audio.duration && audio.currentTime >= audio.duration - 0.01);
    lastPos = atEnd ? 0 : audio.currentTime;
    begin(lastPos, atEnd ? null : resumable);
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(tick);
  });
  audio.addEventListener("pause", () => {
    cancelAnimationFrame(raf);
    if (!open) return;
    const next = end(audio.currentTime, audio.ended ? "ended" : "paused");
    resumable = audio.ended ? null : next;
  });
  // rAF gives precise positions but is suspended in background tabs; timeupdate keeps lastPos
  // roughly current there, so a seek still closes the span near where it really stopped.
  audio.addEventListener("timeupdate", () => { if (!audio.seeking) lastPos = Math.max(lastPos, audio.currentTime); });
  audio.addEventListener("seeking", () => { if (open) end(lastPos, "seek"); resumable = null; });
  audio.addEventListener("seeked", () => {
    lastPos = audio.currentTime;
    if (!audio.paused && !open) begin(audio.currentTime);
  });
  audio.addEventListener("ratechange", () => {
    if (open && open.rate !== audio.playbackRate) { const p = audio.currentTime; begin(p, end(p, "rate_change")); }
  });
  recorders[idx] = {
    playing: () => open && { seq: open.seq, audio_ms: ms(audio.currentTime) },
    // Run `change` with the current play split around it
    split(reason, change) {
      const pos = open ? audio.currentTime : null;
      const next = end(pos, reason);
      change();
      if (pos !== null) begin(pos, next);
    },
  };
}

function togglePlay(audio) {
  if (audio.paused) {
    if (audio.ended) audio.currentTime = 0;
    audio.play();
  } else {
    audio.pause();
  }
}

// ---------- romaji input ----------
function bindRomaji(input, idx, onChange) {
  let lastGood = input.value;
  let composing = false;
  const warn = input.parentElement.querySelector(".warn");
  const flash = (msg) => { warn.textContent = msg; warn.classList.remove("hidden"); };

  input.addEventListener("beforeinput", (e) => {
    if (e.inputType === "insertFromPaste" || e.inputType === "insertFromDrop") {
      const text = e.data ?? e.dataTransfer?.getData("text/plain") ?? "";
      if (/[^\x20-\x7e]/.test(text)) { e.preventDefault(); flash("Only romaji can be pasted."); }
    }
  });
  input.addEventListener("compositionstart", () => { composing = true; });
  input.addEventListener("compositionend", () => {
    composing = false;
    // An IME was used: throw away what it produced.
    input.value = lastGood;
    flash("Switch your keyboard to direct/English input and type romaji (IME input is ignored).");
  });
  input.addEventListener("input", () => {
    if (composing) return;
    if (!ALLOWED.test(input.value)) { input.value = lastGood; flash("Only romaji input is allowed."); return; }
    const pos = input.selectionStart ?? input.value.length;
    const head = Romaji.convert(input.value.slice(0, pos), false);
    const tail = Romaji.convert(input.value.slice(pos), true);
    if (head + tail !== input.value) {
      input.value = head + tail;
      input.setSelectionRange(head.length, head.length);
    }
    lastGood = input.value;
    warn.classList.add("hidden");
    setTranscription(idx, input.value, input.selectionStart ?? undefined);
    persist();
    onChange();
  });
  input.addEventListener("blur", () => {
    const done = Romaji.convert(input.value, true);
    if (done !== input.value) {
      input.value = lastGood = done;
      setTranscription(idx, done);
      persist();
    }
  });
}

// ---------- mora alignment (computed by `jpn-lt serve` at /api/align) ----------
async function requestAlignment(idx) {
  const st = state.segments[idx];
  if (!location.protocol.startsWith("http")) {
    throw new Error("open this page with `jpn-lt serve` to get the mora alignment");
  }
  const res = await fetch("/api/align", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ reading: DATA.segments[idx].reading, transcription: st.transcription }),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.error || res.statusText);
  st.alignment = body;
  persist();
}

// Plays needed for each kana (computed at /api/play_counts). This is only saved with the results.
async function requestPlayCounts(idx) {
  const st = state.segments[idx];
  if (!st.log || !location.protocol.startsWith("http")) return;
  try {
    const res = await fetch("/api/play_counts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        reading: DATA.segments[idx].reading, mora_timings: DATA.segments[idx].mora_timings,
        transcription: st.transcription, log: st.log, plays: st.plays,
      }),
    });
    const body = await res.json();
    if (!res.ok) throw new Error(body.error || res.statusText);
    st.play_counts = body;
    persist();
  } catch (e) {
    console.error(`No play counts for segment ${idx + 1}: ${e.message}`);  // saving tries again
  }
}

// One line: the transcription, colored by how each block aligned. Missed morae are taken
// from the reading and shown where they belong; substitutions show what was typed, with the
// expected morae on hover.
function drawAlignment(box, a) {
  box.replaceChildren();
  const line = el("div", { class: "align" });
  for (const block of a.alignment) {
    const ref = block.ref.join(""), hyp = block.hyp.join("");
    const span = el("span", { class: block.op }, block.op === "delete" ? ref : hyp);
    if (block.op === "delete") span.title = `missed: ${ref}`;
    else if (block.op === "insert") span.title = `extra: ${hyp}`;
    else if (block.op === "substitute") span.title = `${hyp} → ${ref}`;
    line.append(span);
  }
  const c = a.counts;
  const acc = a.reference_morae ? Math.max(0, 1 - a.mora_error_rate) : (a.errors ? 0 : 1);
  const score = el("div", { class: "align-score" });
  score.append(el("b", {}, `${Math.round(acc * 100)}% mora accuracy`));
  score.append(document.createTextNode(
    ` · ${c.equal}/${a.reference_morae} matched` +
    (c.substitute ? ` · ${c.substitute} wrong` : "") +
    (c.delete ? ` · ${c.delete} missed` : "") +
    (c.insert ? ` · ${c.insert} extra` : "") +
    ` · error rate ${(a.mora_error_rate * 100).toFixed(1)}%`));
  const legend = el("div", { class: "align-legend" });
  legend.innerHTML = '<b style="color:var(--m-del)">blue</b> missed · ' +
    '<b style="color:var(--m-ins)">red</b> extra · <b style="color:var(--m-sub)">orange</b> wrong mora (hover for the right one)';
  box.append(line, score, legend);
}

// ---------- rendering ----------
function render() {
  const root = $("segments");
  root.replaceChildren();
  players.length = 0;
  let lastTurn = -1;

  DATA.segments.forEach((seg, idx) => {
    const st = state.segments[idx];
    if (seg.turn !== lastTurn) {
      root.append(el("div", { class: "turn" }, `${seg.turn + 1}. ${seg.speaker}`));
      lastTurn = seg.turn;
    }
    const card = el("section", { class: "seg", id: `seg${idx}` });
    const head = el("div", { class: "seg-head" });
    const audio = el("audio", { controls: "", preload: "auto", src: seg.src });
    audio.playbackRate = state.playback_rate;
    audio.defaultPlaybackRate = state.playback_rate;
    players.push(audio);
    const plays = el("span", { class: "plays" });
    head.append(el("span", { class: "seg-num" }, `#${idx + 1}`), audio, plays);

    const input = el("input", {
      type: "text", lang: "en", autocomplete: "off", autocorrect: "off",
      autocapitalize: "off", spellcheck: "false", placeholder: "romaji…",
    });
    input.value = st.transcription;
    const warn = el("div", { class: "warn hidden" });
    const actions = el("div", { class: "actions row" });
    const lockBtn = el("button", { type: "button", class: "primary" }, "Lock in");
    actions.append(lockBtn);
    const ref = el("div", { class: "reference hidden" });

    card.append(head, input, warn, actions, ref);
    root.append(card);

    const refresh = () => {
      const n = st.plays.length;
      plays.textContent = n ? `${n} play${n === 1 ? "" : "s"}` : "";
      input.readOnly = st.locked;
      actions.classList.toggle("hidden", st.locked);
      ref.classList.toggle("hidden", !st.locked);
      for (const g of Object.keys(GRADES)) card.classList.toggle(`g-${g}`, st.grade === g);
      ref.querySelectorAll(".grade button").forEach(b => b.classList.toggle("on", b.dataset.g === st.grade));
    };

    // Reference + self-grading, shown once locked.
    ref.append(el("div", { class: "label" }, "Reference"), el("div", { class: "text" }, stripTags(seg.text)));
    const reading = el("div", { class: "reading" }, `Reading: ${stripTags(seg.reading)}`);
    const alignBox = el("div", { class: "align-box" });
    ref.append(reading, alignBox);
    const showAlignment = () => {
      if (st.alignment) {
        drawAlignment(alignBox, st.alignment);
      }
    };
    const align = async () => {
      alignBox.replaceChildren(el("div", { class: "muted" }, "Aligning…"));
      try {
        await requestAlignment(idx);
        showAlignment();
      } catch (e) {
        const retry = el("button", { type: "button" }, "Retry");
        retry.addEventListener("click", align);
        alignBox.replaceChildren(el("span", { class: "muted" }, `No alignment: ${e.message}. `), retry);
      }
    };
    const grade = el("div", { class: "grade row" });
    grade.append(el("span", { class: "muted" }, "Your transcription was:"));
    for (const [g, label] of Object.entries(GRADES)) {
      const b = el("button", { type: "button", "data-g": g }, label);
      b.addEventListener("click", () => { st.grade = g; persist(); refresh(); });
      grade.append(b);
    }
    ref.append(grade);

    const lock = () => {
      if (st.locked) return;
      input.value = Romaji.convert(input.value, true);
      setTranscription(idx, input.value);
      recorders[idx].split("lock", () => {
        logEvent(idx, { type: "lock", text: st.transcription });
        st.locked = true;
        st.locked_at = new Date().toISOString();
        st.alignment = null;
      });
      persist();
      refresh();
      align();
      requestPlayCounts(idx);
      document.querySelector(`#seg${idx + 1} input`)?.focus();
    };
    lockBtn.addEventListener("click", lock);
    input.addEventListener("keydown", (e) => {
      if (e.key !== "Enter" || e.isComposing) return;
      e.preventDefault();
      if (e.ctrlKey || e.metaKey) lock(); else togglePlay(audio);
    });
    input.addEventListener("focus", () => {
      document.querySelectorAll(".seg.active").forEach(c => c.classList.remove("active"));
      card.classList.add("active");
    });

    attachLogger(audio, idx, refresh);
    bindRomaji(input, idx, refresh);
    refresh();
    if (st.locked) { if (st.alignment) showAlignment(); else align(); }
  });
  updateProgress();
}

function updateProgress() {
  const locked = state.segments.filter(s => s.locked).length;
  $("progress").textContent = `${locked} / ${DATA.segments.length} locked`;
}

// ---------- results ----------
function buildResults() {
  const segs = DATA.segments.map((seg, idx) => {
    const st = state.segments[idx];
    return {
      index: idx,
      turn: seg.turn,
      segment: seg.segment,
      speaker: seg.speaker,
      audio: seg.audio,
      text: seg.text,
      normalized_text: seg.normalized_text,
      reading: seg.reading,
      transcription: st.transcription,
      locked: st.locked,
      locked_at: st.locked_at,
      grade: st.grade,
      alignment: st.alignment ?? null,
      mora_timings: seg.mora_timings,
      play_counts: st.play_counts ?? null,
      plays: st.plays,
      log: st.log,
    };
  });
  const grades = { correct: 0, minor: 0, wrong: 0, ungraded: 0 };
  segs.forEach(s => { if (s.locked) grades[s.grade ?? "ungraded"]++; });
  const allPlays = segs.flatMap(s => s.plays);
  const aligned = segs.filter(s => s.locked && s.alignment).map(s => s.alignment);
  const sum = (k) => aligned.reduce((t, a) => t + a.counts[k], 0);
  const refMorae = aligned.reduce((t, a) => t + a.reference_morae, 0);
  const errors = aligned.reduce((t, a) => t + a.errors, 0);
  return {
    schema_version: 3,
    kind: "transcription",
    dialog_id: DATA.dialog_id,
    dialog_file: DATA.dialog_file,
    dialog_sha256: DATA.dialog_sha256,
    started_at: state.started_at,
    finished_at: new Date().toISOString(),
    summary: {
      segments: segs.length,
      locked: segs.filter(s => s.locked).length,
      grades,
      total_plays: allPlays.length,
      total_listened_ms: allPlays.reduce((t, p) => t + (p.end_ms - p.start_ms), 0),
      morae: {
        aligned_segments: aligned.length,
        reference_morae: refMorae,
        equal: sum("equal"),
        substitute: sum("substitute"),
        delete: sum("delete"),
        insert: sum("insert"),
        errors,
        mora_error_rate: refMorae ? Math.round(errors / refMorae * 10000) / 10000 : null,
      },
    },
    segments: segs,
  };
}

async function save() {
  players.forEach(p => p.pause());  // close any open play span first
  await Promise.all(state.segments.map((s, i) => s.locked && !s.play_counts ? requestPlayCounts(i) : null));
  const result = buildResults();
  const status = $("save-status");
  if (location.protocol.startsWith("http")) {
    $("save").disabled = true;
    try {
      const res = await fetch(`/api/results?page=${encodeURIComponent(location.pathname)}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(result),
      });
      const body = await res.json();
      if (!res.ok) throw new Error(body.error || res.statusText);
      status.textContent = `Saved to ${body.saved_to}`;
      return;
    } catch (e) {
      status.textContent = `Couldn't save on the server (${e.message}); downloading instead.`;
    } finally {
      $("save").disabled = false;
    }
  }
  const blob = new Blob([JSON.stringify(result, null, 2)], { type: "application/json" });
  const stamp = result.finished_at.replace(/[:.]/g, "-");
  const a = el("a", { href: URL.createObjectURL(blob), download: `${DATA.dialog_id}_transcription_${stamp}.json` });
  document.body.append(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 0);
}

// ---------- init ----------
document.querySelectorAll(".speed button").forEach(b => {
  b.classList.toggle("active", Number(b.dataset.rate) === state.playback_rate);
  b.addEventListener("click", () => {
    state.playback_rate = Number(b.dataset.rate);
    players.forEach(p => { p.playbackRate = p.defaultPlaybackRate = state.playback_rate; });
    document.querySelectorAll(".speed button").forEach(x => x.classList.toggle("active", x === b));
    persist();
  });
});
$("save").addEventListener("click", save);
$("reset").addEventListener("click", () => {
  if (!confirm("Clear all transcriptions and the playback log for this dialog?")) return;
  players.forEach(p => p.pause());
  state = freshState();
  persist();
  render();
  $("save-status").textContent = "";
});
render();
</script>
</body>
</html>
"""
