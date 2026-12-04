"""Generate a self-contained HTML quiz page for a listening exercise."""

import base64
import hashlib
import html
import json
import mimetypes
import os
from pathlib import Path

from jpn_listening_trainer.models import Exercise


def dialog_id(dialog_path: Path) -> str:
    """Identifier for a dialog, used in result files."""
    # Library layout is <library>/<date>/<index>/dialog.json, so a bare "dialog"
    # stem isn't a useful identifier; use "<date>_<index>" instead.
    if dialog_path.stem == "dialog":
        return "_".join(dialog_path.resolve().parts[-3:-1])
    return dialog_path.stem


def audio_data_uri(audio_path: Path) -> str:
    mime, _ = mimetypes.guess_type(audio_path.name)
    if mime is None:
        mime = "audio/mpeg"
    encoded = base64.b64encode(audio_path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def json_for_script(data) -> str:
    # Prevent "</script>" (or "<!--") inside data from terminating the script block.
    return (
        json.dumps(data, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )


def generate_quiz_html(
    dialog_file: str,
    audio_file: str,
    output_file: str,
    embed_audio: bool = True,
    single_play: bool = True,
):
    dialog_path = Path(dialog_file)
    audio_path = Path(audio_file)
    output_path = Path(output_file)

    raw = dialog_path.read_text(encoding="utf-8")
    exercise = Exercise.model_validate_json(raw)

    if embed_audio:
        audio_src = audio_data_uri(audio_path)
    else:
        # Reference the audio relative to the HTML file's location.
        try:
            audio_src = Path(
                os.path.relpath(audio_path.resolve(), output_path.resolve().parent)
            ).as_posix()
        except ValueError:  # e.g. different drives on Windows
            audio_src = audio_path.resolve().as_uri()

    quiz_id = dialog_id(dialog_path)

    quiz_data = {
        "quiz_id": quiz_id,
        "dialog_file": str(dialog_path),
        "dialog_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        "single_play": single_play,
        "context": exercise.narration.context,
        "questions": [
            {
                # "type" is only written to the results file, never shown in the page.
                "question": q.question,
                "type": q.type,
                "answer": q.answer,
                "incorrect_answers": q.incorrect_answers,
            }
            for q in exercise.qna
        ],
        "transcript": [
            {"speaker": turn.speaker, "text": "".join(turn.segments or [])}
            for turn in exercise.dialog
        ],
    }

    page = (
        _TEMPLATE
        .replace("__TITLE__", html.escape(quiz_id))
        .replace("__AUDIO_SRC__", html.escape(audio_src, quote=True))
        .replace("__QUIZ_DATA__", json_for_script(quiz_data))
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(page, encoding="utf-8")
    print(output_path)


_TEMPLATE = r"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__ · Listening Quiz</title>
<style>
  :root {
    --bg: #f7f6f3; --card: #ffffff; --text: #1d1d1f; --muted: #6b6b70;
    --border: #e2e0db; --accent: #3b5bdb; --accent-soft: #e7ecff;
    --low: #b06a00; --low-soft: #fff4e0;
    --correct: #2b8a3e; --correct-bg: #ebfbee; --wrong: #c92a2a; --wrong-bg: #fff5f5;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --bg: #161618; --card: #202023; --text: #ececf0; --muted: #9a9aa2;
      --border: #34343a; --accent: #7c96ff; --accent-soft: #252c4a;
      --low: #ffb347; --low-soft: #3a2c14;
      --correct: #69db7c; --correct-bg: #1b2e20; --wrong: #ff8787; --wrong-bg: #331c1c;
    }
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; background: var(--bg); color: var(--text);
    font-family: system-ui, -apple-system, "Hiragino Sans", "Yu Gothic UI", "Noto Sans JP", sans-serif;
    line-height: 1.6;
  }
  main { max-width: 720px; margin: 0 auto; padding: 24px 16px 64px; }
  h1 { font-size: 1.4rem; margin: 0 0 4px; }
  h2 { font-size: 1.1rem; margin: 0 0 8px; }
  .sub { color: var(--muted); margin: 0 0 20px; }
  .card {
    background: var(--card); border: 1px solid var(--border); border-radius: 12px;
    padding: 16px 18px; margin-bottom: 16px;
  }
  .player { position: sticky; top: 0; z-index: 2; }
  audio { width: 100%; }
  .row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .speed { margin-top: 8px; color: var(--muted); font-size: .9rem; }
  .speed button { padding: 2px 10px; font-size: .85rem; }
  .speed button.active { background: var(--accent); color: #fff; border-color: var(--accent); }
  .once-bar { flex: 1; min-width: 120px; height: 6px; background: var(--border); border-radius: 3px; overflow: hidden; }
  .once-bar > div { height: 100%; width: 0; background: var(--accent); }
  .time { font-variant-numeric: tabular-nums; color: var(--muted); font-size: .9rem; }
  .note { color: var(--muted); font-size: .85rem; margin: 6px 0 0; }

  .progress { color: var(--muted); font-size: .9rem; margin-bottom: 4px; }
  .qtext { font-size: 1.15rem; margin: 0 0 12px; }
  .opt {
    display: flex; flex-wrap: wrap; gap: 8px; justify-content: space-between; align-items: center;
    padding: 8px 10px 8px 12px; margin: 6px 0; border: 1px solid var(--border); border-radius: 8px;
  }
  .opt .text { flex: 1 1 240px; }
  .opt .conf { display: flex; gap: 6px; }
  .opt .conf button { padding: 4px 12px; font-size: .85rem; }
  .opt.sel-high { border-color: var(--accent); background: var(--accent-soft); }
  .opt.sel-low { border-color: var(--low); background: var(--low-soft); }
  .conf button.on[data-c="high"] { background: var(--accent); border-color: var(--accent); color: #fff; }
  .conf button.on[data-c="low"] { background: var(--low); border-color: var(--low); color: #fff; }
  .skip { margin-top: 10px; }
  .skip.on { background: var(--muted); border-color: var(--muted); color: var(--card); }
  .nav { display: flex; justify-content: flex-end; margin-top: 14px; }

  button {
    font: inherit; padding: 8px 16px; border-radius: 8px; border: 1px solid var(--border);
    background: var(--card); color: var(--text); cursor: pointer;
  }
  button.primary { background: var(--accent); border-color: var(--accent); color: #fff; }
  button:disabled { opacity: .5; cursor: not-allowed; }

  .score { font-size: 1.6rem; font-weight: 600; }
  table { border-collapse: collapse; width: 100%; margin: 8px 0 12px; font-size: .95rem; }
  th, td { text-align: left; padding: 4px 8px; border-bottom: 1px solid var(--border); }
  th { color: var(--muted); font-weight: 500; }
  .review-q { margin: 14px 0 4px; font-weight: 600; }
  .review-opt { padding: 4px 10px; margin: 3px 0; border-radius: 6px; border: 1px solid transparent; }
  .review-opt.correct { border-color: var(--correct); background: var(--correct-bg); }
  .review-opt.wrong { border-color: var(--wrong); background: var(--wrong-bg); }
  .tag { font-size: .75rem; color: var(--muted); margin-left: 6px; }
  details summary { cursor: pointer; font-weight: 600; }
  .line { margin: 6px 0; }
  .speaker { color: var(--muted); font-size: .85rem; margin-right: 6px; }
  .hidden { display: none !important; }
</style>
</head>
<body>
<main>
  <h1>Listening Quiz</h1>
  <p class="sub" id="context"></p>

  <div class="card player">
    <audio id="audio" preload="auto" src="__AUDIO_SRC__"></audio>
    <div id="once-controls" class="row hidden">
      <button type="button" class="primary" id="once-play">▶ Play</button>
      <div class="once-bar"><div id="once-fill"></div></div>
      <span class="time" id="once-time">0:00</span>
    </div>
    <p class="note hidden" id="once-note">The audio can be played only once. You can pause, but not rewind.</p>
    <div class="row speed">Speed:
      <button type="button" data-rate="0.75">0.75×</button>
      <button type="button" data-rate="0.9">0.9×</button>
      <button type="button" data-rate="1" class="active">1×</button>
    </div>
  </div>

  <section id="question" class="card"></section>

  <section id="results" class="hidden">
    <div class="card">
      <h2>Results</h2>
      <div class="score" id="score"></div>
      <table id="breakdown"></table>
      <div class="row">
        <button type="button" class="primary" id="save">Save results</button>
        <button type="button" id="retry">Retry (reshuffle)</button>
      </div>
      <p class="note" id="save-status"></p>
    </div>
    <div class="card"><h2>Review</h2><div id="review"></div></div>
    <details class="card">
      <summary>Transcript</summary>
      <div id="transcript"></div>
    </details>
  </section>
</main>

<script>
const QUIZ = __QUIZ_DATA__;
const CONF_LABEL = { high: "Confident", low: "Not sure" };

const $ = (id) => document.getElementById(id);
const audio = $("audio");

let attempt = 0;
let startedAt, current, options, responses, pending, shownAt, result;
let waitingForAudio = false;  // questions stay hidden until the audio has played through once
const audioStats = { plays: 0, completed: false, listened_seconds: 0 };

// ---------- helpers ----------
function shuffle(arr) {
  const a = arr.slice();
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}
function el(tag, attrs = {}, text) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text !== undefined) e.textContent = text;
  return e;
}
const fmt = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

// ---------- audio ----------
let lastTime = 0;
audio.addEventListener("play", () => {
  if (QUIZ.single_play && audioStats.completed) { audio.pause(); return; }
  if (audio.currentTime < 0.25 || audio.ended) audioStats.plays++;
});
audio.addEventListener("timeupdate", () => {
  const dt = audio.currentTime - lastTime;
  // Small forward steps are normal playback; larger jumps are seeks and don't count.
  if (dt > 0 && dt < 1.5 * Math.max(1, audio.playbackRate)) audioStats.listened_seconds += dt;
  lastTime = audio.currentTime;
  if (QUIZ.single_play && audio.duration) {
    $("once-fill").style.width = `${(audio.currentTime / audio.duration) * 100}%`;
    $("once-time").textContent = `${fmt(audio.currentTime)} / ${fmt(audio.duration)}`;
  }
});
function revealQuestions() {
  if (!waitingForAudio) return;
  waitingForAudio = false;
  showQuestion();
}
// If the audio can't load at all, don't leave the quiz stuck behind it.
audio.addEventListener("error", () => {
  if (audioStats.completed) return;
  revealQuestions();
  $("question").prepend(el("p", { class: "note" }, "The audio failed to load."));
});
audio.addEventListener("ended", () => {
  audioStats.completed = true;
  revealQuestions();
  if (QUIZ.single_play) {
    $("once-play").disabled = true;
    $("once-play").textContent = "Played";
    $("once-fill").style.width = "100%";
    // Drop the source so media keys / devtools play() can't restart it.
    audio.removeAttribute("src");
    audio.load();
  }
});

if (QUIZ.single_play) {
  $("once-controls").classList.remove("hidden");
  $("once-note").classList.remove("hidden");
  // Block seeking backwards (e.g. via media keys or OS media controls).
  let maxTime = 0;
  audio.addEventListener("timeupdate", () => { maxTime = Math.max(maxTime, audio.currentTime); });
  audio.addEventListener("seeking", () => {
    if (audio.currentTime < maxTime - 0.5) audio.currentTime = maxTime;
  });
  $("once-play").addEventListener("click", () => {
    if (audio.paused) { audio.play(); $("once-play").textContent = "❚❚ Pause"; }
    else { audio.pause(); $("once-play").textContent = "▶ Resume"; }
  });
} else {
  audio.controls = true;
}

document.querySelectorAll(".speed button").forEach(b => b.addEventListener("click", () => {
  audio.playbackRate = Number(b.dataset.rate);
  document.querySelectorAll(".speed button").forEach(x => x.classList.toggle("active", x === b));
}));

// ---------- quiz flow ----------
function start() {
  attempt++;
  startedAt = new Date();
  current = 0;
  options = QUIZ.questions.map(q => shuffle([q.answer, ...q.incorrect_answers]));
  responses = [];
  result = null;
  $("save").disabled = false;
  $("save-status").textContent = "";
  $("results").classList.add("hidden");
  $("question").classList.remove("hidden");
  if (audioStats.completed) {
    showQuestion();
  } else {
    waitingForAudio = true;
    $("question").replaceChildren(
      el("p", { class: "note waiting" }, "The questions will appear after the audio finishes playing."),
    );
  }
}

function showQuestion() {
  const q = QUIZ.questions[current];
  const opts = options[current];
  const box = $("question");
  box.innerHTML = "";
  pending = null;
  shownAt = performance.now();

  box.append(
    el("div", { class: "progress" }, `問 ${current + 1} / ${QUIZ.questions.length}`),
    el("p", { class: "qtext" }, q.question),
  );

  const rows = opts.map((opt, oi) => {
    const row = el("div", { class: "opt" });
    row.append(el("span", { class: "text" }, `${oi + 1}. ${opt}`));
    const conf = el("div", { class: "conf" });
    for (const c of ["high", "low"]) {
      const b = el("button", { type: "button", "data-c": c }, CONF_LABEL[c]);
      b.addEventListener("click", () => select({ option: oi, confidence: c }));
      conf.append(b);
    }
    row.append(conf);
    box.append(row);
    return row;
  });

  const skip = el("button", { type: "button", class: "skip" }, "Don't know — skip");
  skip.addEventListener("click", () => select({ option: null, confidence: null }));
  box.append(skip);

  const nav = el("div", { class: "nav" });
  const last = current === QUIZ.questions.length - 1;
  const next = el("button", { type: "button", class: "primary", id: "next" }, last ? "Finish" : "Next →");
  next.disabled = true;
  next.addEventListener("click", commit);
  nav.append(next);
  box.append(nav);

  function select(choice) {
    pending = choice;
    rows.forEach((row, oi) => {
      const on = choice.option === oi;
      row.classList.toggle("sel-high", on && choice.confidence === "high");
      row.classList.toggle("sel-low", on && choice.confidence === "low");
      row.querySelectorAll("button").forEach(b =>
        b.classList.toggle("on", on && b.dataset.c === choice.confidence));
    });
    skip.classList.toggle("on", choice.option === null);
    next.disabled = false;
  }
}

function commit() {
  if (!pending) return;
  const q = QUIZ.questions[current];
  const opts = options[current];
  const selected = pending.option === null ? null : opts[pending.option];
  const outcome = selected === null ? "skipped" : selected === q.answer ? "correct" : "incorrect";
  responses.push({
    index: current,
    type: q.type ?? null,
    question: q.question,
    options: opts,
    selected,
    confidence: pending.confidence,
    correct_answer: q.answer,
    outcome,
    response_ms: Math.round(performance.now() - shownAt),
  });
  current++;
  if (current < QUIZ.questions.length) showQuestion();
  else finish();
}

function finish() {
  const finishedAt = new Date();
  const total = responses.length;
  const count = (pred) => responses.filter(pred).length;
  const correct = count(r => r.outcome === "correct");
  const skipped = count(r => r.outcome === "skipped");
  const attempted = total - skipped;
  const byConf = {};
  for (const c of ["high", "low"]) {
    const rs = responses.filter(r => r.confidence === c);
    byConf[c] = { answered: rs.length, correct: rs.filter(r => r.outcome === "correct").length };
  }
  const pct = (n, d) => d ? Math.round((n / d) * 1000) / 10 : null;

  result = {
    schema_version: 2,
    quiz_id: QUIZ.quiz_id,
    dialog_file: QUIZ.dialog_file,
    dialog_sha256: QUIZ.dialog_sha256,
    attempt,
    started_at: startedAt.toISOString(),
    finished_at: finishedAt.toISOString(),
    duration_seconds: Math.round((finishedAt - startedAt) / 1000),
    audio: {
      single_play: QUIZ.single_play,
      plays: audioStats.plays,
      completed: audioStats.completed,
      listened_seconds: Math.round(audioStats.listened_seconds * 10) / 10,
      playback_rate: audio.playbackRate,
    },
    score: {
      total,
      correct,
      incorrect: attempted - correct,
      skipped,
      percent: pct(correct, total),
      percent_of_attempted: pct(correct, attempted),
      by_confidence: byConf,
    },
    answers: responses,
  };
  renderResults();
}

function renderResults() {
  const s = result.score;
  $("question").classList.add("hidden");
  $("results").classList.remove("hidden");
  $("score").textContent = `${s.correct} / ${s.total}`;

  const t = $("breakdown");
  t.innerHTML = "";
  const head = el("tr");
  ["", "Answered", "Correct", "Accuracy"].forEach(h => head.append(el("th", {}, h)));
  t.append(head);
  const addRow = (label, n, c) => {
    const tr = el("tr");
    [label, n, c ?? "—", n && c != null ? `${Math.round((c / n) * 100)}%` : "—"]
      .forEach(v => tr.append(el("td", {}, String(v))));
    t.append(tr);
  };
  addRow(CONF_LABEL.high, s.by_confidence.high.answered, s.by_confidence.high.correct);
  addRow(CONF_LABEL.low, s.by_confidence.low.answered, s.by_confidence.low.correct);
  addRow("Skipped", s.skipped, null);

  const review = $("review");
  review.innerHTML = "";
  result.answers.forEach((r, i) => {
    review.append(el("div", { class: "review-q" }, `問${i + 1}. ${r.question}`));
    r.options.forEach(opt => {
      const isAns = opt === r.correct_answer;
      const isSel = opt === r.selected;
      const d = el("div", { class: "review-opt" + (isAns ? " correct" : isSel ? " wrong" : "") }, opt);
      if (isSel) d.append(el("span", { class: "tag" }, `← your answer (${CONF_LABEL[r.confidence]})`));
      review.append(d);
    });
    if (r.outcome === "skipped") review.append(el("div", { class: "tag" }, "Skipped"));
  });
  window.scrollTo(0, 0);
}

async function save() {
  if (!result) return;
  const status = $("save-status");
  // Served by `jpn-lt serve`: the server writes the file next to this page.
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
      $("save").disabled = false;
      status.textContent = `Couldn't save on the server (${e.message}); downloading instead.`;
    }
  }
  download();
}

function download() {
  const blob = new Blob([JSON.stringify(result, null, 2)], { type: "application/json" });
  const stamp = result.finished_at.replace(/[:.]/g, "-");
  const a = el("a", { href: URL.createObjectURL(blob), download: `${QUIZ.quiz_id}_${stamp}.json` });
  document.body.append(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 0);
}

// ---------- init ----------
$("context").textContent = QUIZ.context;
QUIZ.transcript.forEach(t => {
  const line = el("div", { class: "line" });
  line.append(el("span", { class: "speaker" }, t.speaker), document.createTextNode(t.text));
  $("transcript").append(line);
});
$("save").addEventListener("click", save);
$("retry").addEventListener("click", start);
// The audio is gone after one play, so a retry would have nothing to listen to.
if (QUIZ.single_play) $("retry").classList.add("hidden");
start();
</script>
</body>
</html>
"""
