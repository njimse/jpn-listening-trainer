"""Generate a self-contained HTML quiz page for a listening exercise."""

import base64
import hashlib
import html
import json
import mimetypes
import os
from pathlib import Path

from jpn_listening_trainer.models import Exercise


def _audio_data_uri(audio_path: Path) -> str:
    mime, _ = mimetypes.guess_type(audio_path.name)
    if mime is None:
        mime = "audio/mpeg"
    encoded = base64.b64encode(audio_path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def _json_for_script(data) -> str:
    # Prevent "</script>" (or "<!--") inside data from terminating the script block.
    return (
        json.dumps(data, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )


def generate_quiz_html(dialog_file: str, audio_file: str, output_file: str, embed_audio: bool = True):
    dialog_path = Path(dialog_file)
    audio_path = Path(audio_file)
    output_path = Path(output_file)

    raw = dialog_path.read_text(encoding="utf-8")
    exercise = Exercise.model_validate_json(raw)

    if embed_audio:
        audio_src = _audio_data_uri(audio_path)
    else:
        # Reference the audio relative to the HTML file's location.
        try:
            audio_src = Path(
                os.path.relpath(audio_path.resolve(), output_path.resolve().parent)
            ).as_posix()
        except ValueError:  # e.g. different drives on Windows
            audio_src = audio_path.resolve().as_uri()

    # Library layout is <library>/<date>/<index>/dialog.json, so a bare "dialog"
    # stem isn't a useful identifier; use "<date>_<index>" instead.
    quiz_id = dialog_path.stem
    if quiz_id == "dialog":
        quiz_id = "_".join(dialog_path.resolve().parts[-3:-1])

    quiz_data = {
        "quiz_id": quiz_id,
        "dialog_file": str(dialog_path),
        "dialog_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        "context": exercise.narration.context,
        "questions": [
            {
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
        .replace("__QUIZ_DATA__", _json_for_script(quiz_data))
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
    --border: #e2e0db; --accent: #3b5bdb; --correct: #2b8a3e; --correct-bg: #ebfbee;
    --wrong: #c92a2a; --wrong-bg: #fff5f5;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --bg: #161618; --card: #202023; --text: #ececf0; --muted: #9a9aa2;
      --border: #34343a; --accent: #7c96ff; --correct: #69db7c; --correct-bg: #1b2e20;
      --wrong: #ff8787; --wrong-bg: #331c1c;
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
  .sub { color: var(--muted); margin: 0 0 20px; }
  .card {
    background: var(--card); border: 1px solid var(--border); border-radius: 12px;
    padding: 16px 18px; margin-bottom: 16px;
  }
  .player { position: sticky; top: 0; z-index: 2; }
  audio { width: 100%; }
  .speed { display: flex; gap: 6px; margin-top: 8px; align-items: center; color: var(--muted); font-size: .9rem; }
  .speed button { padding: 2px 10px; font-size: .85rem; }
  .speed button.active { background: var(--accent); color: #fff; border-color: var(--accent); }
  .qhead { display: flex; justify-content: space-between; gap: 8px; align-items: baseline; }
  .qnum { font-weight: 600; }
  .qtype { font-size: .75rem; color: var(--muted); text-transform: uppercase; letter-spacing: .05em; }
  .qtext { font-size: 1.1rem; margin: 4px 0 12px; }
  .opt {
    display: flex; gap: 10px; align-items: flex-start; padding: 10px 12px; margin: 6px 0;
    border: 1px solid var(--border); border-radius: 8px; cursor: pointer;
  }
  .opt:hover { border-color: var(--accent); }
  .opt input { margin-top: 5px; }
  .opt.correct { border-color: var(--correct); background: var(--correct-bg); }
  .opt.wrong { border-color: var(--wrong); background: var(--wrong-bg); }
  .locked .opt { cursor: default; }
  .locked .opt:hover { border-color: var(--border); }
  .locked .opt.correct:hover { border-color: var(--correct); }
  .locked .opt.wrong:hover { border-color: var(--wrong); }
  .actions { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
  button {
    font: inherit; padding: 8px 16px; border-radius: 8px; border: 1px solid var(--border);
    background: var(--card); color: var(--text); cursor: pointer;
  }
  button.primary { background: var(--accent); border-color: var(--accent); color: #fff; }
  button:disabled { opacity: .5; cursor: not-allowed; }
  .score { font-size: 1.2rem; font-weight: 600; }
  .hint { color: var(--muted); font-size: .9rem; }
  details summary { cursor: pointer; font-weight: 600; }
  .line { margin: 6px 0; }
  .speaker { color: var(--muted); font-size: .85rem; margin-right: 6px; }
  .hidden { display: none; }
</style>
</head>
<body>
<main>
  <h1>Listening Quiz</h1>
  <p class="sub" id="context"></p>

  <div class="card player">
    <audio id="audio" controls preload="auto" src="__AUDIO_SRC__"></audio>
    <div class="speed">Speed:
      <button data-rate="0.75">0.75×</button>
      <button data-rate="0.9">0.9×</button>
      <button data-rate="1" class="active">1×</button>
    </div>
  </div>

  <form id="quiz"></form>

  <div class="card">
    <div class="actions">
      <button type="button" class="primary" id="submit">Check answers</button>
      <button type="button" id="save" class="hidden">Save results</button>
      <button type="button" id="retry" class="hidden">Retry (reshuffle)</button>
      <span class="score" id="score"></span>
    </div>
    <p class="hint" id="hint"></p>
  </div>

  <details class="card hidden" id="transcript-box">
    <summary>Transcript</summary>
    <div id="transcript"></div>
  </details>
</main>

<script>
const QUIZ = __QUIZ_DATA__;

const $ = (id) => document.getElementById(id);
const audio = $("audio");
let startedAt = null;
let shuffled = [];   // per question: array of option strings in display order
let submitted = false;
let result = null;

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

function render() {
  const form = $("quiz");
  form.innerHTML = "";
  form.classList.remove("locked");
  shuffled = QUIZ.questions.map(q => shuffle([q.answer, ...q.incorrect_answers]));
  QUIZ.questions.forEach((q, qi) => {
    const card = el("div", { class: "card", id: `q${qi}` });
    const head = el("div", { class: "qhead" });
    head.append(el("span", { class: "qnum" }, `問${qi + 1}`));
    if (q.type) head.append(el("span", { class: "qtype" }, q.type));
    card.append(head, el("div", { class: "qtext" }, q.question));
    shuffled[qi].forEach((opt, oi) => {
      const label = el("label", { class: "opt" });
      const input = el("input", { type: "radio", name: `q${qi}`, value: String(oi) });
      input.addEventListener("change", updateHint);
      label.append(input, el("span", {}, `${oi + 1}. ${opt}`));
      card.append(label);
    });
    form.append(card);
  });
  submitted = false;
  result = null;
  startedAt = new Date();
  $("submit").classList.remove("hidden");
  $("save").classList.add("hidden");
  $("retry").classList.add("hidden");
  $("transcript-box").classList.add("hidden");
  $("transcript-box").open = false;
  $("score").textContent = "";
  updateHint();
}

function selections() {
  return QUIZ.questions.map((_, qi) => {
    const checked = document.querySelector(`input[name="q${qi}"]:checked`);
    return checked ? Number(checked.value) : null;
  });
}

function updateHint() {
  if (submitted) return;
  const sel = selections();
  const remaining = sel.filter(s => s === null).length;
  $("hint").textContent = remaining
    ? `${remaining} question(s) unanswered — unanswered questions count as incorrect.`
    : "All questions answered.";
}

function submit() {
  const sel = selections();
  const finishedAt = new Date();
  let correct = 0;
  const answers = QUIZ.questions.map((q, qi) => {
    const opts = shuffled[qi];
    const chosen = sel[qi] === null ? null : opts[sel[qi]];
    const isCorrect = chosen === q.answer;
    if (isCorrect) correct++;
    const card = $(`q${qi}`);
    card.querySelectorAll(".opt").forEach((label, oi) => {
      label.querySelector("input").disabled = true;
      if (opts[oi] === q.answer) label.classList.add("correct");
      else if (oi === sel[qi]) label.classList.add("wrong");
    });
    return {
      index: qi,
      type: q.type ?? null,
      question: q.question,
      options: opts,
      selected: chosen,
      correct_answer: q.answer,
      is_correct: isCorrect,
    };
  });
  $("quiz").classList.add("locked");
  submitted = true;

  const total = QUIZ.questions.length;
  result = {
    schema_version: 1,
    quiz_id: QUIZ.quiz_id,
    dialog_file: QUIZ.dialog_file,
    dialog_sha256: QUIZ.dialog_sha256,
    started_at: startedAt.toISOString(),
    finished_at: finishedAt.toISOString(),
    duration_seconds: Math.round((finishedAt - startedAt) / 1000),
    audio_playback_rate: audio.playbackRate,
    score: { correct, total, percent: Math.round((correct / total) * 1000) / 10 },
    answers,
  };

  $("score").textContent = `${correct} / ${total}`;
  $("hint").textContent = "";
  $("submit").classList.add("hidden");
  $("save").classList.remove("hidden");
  $("retry").classList.remove("hidden");
  $("transcript-box").classList.remove("hidden");
}

function save() {
  if (!result) return;
  const blob = new Blob([JSON.stringify(result, null, 2)], { type: "application/json" });
  const stamp = result.finished_at.replace(/[:.]/g, "-");
  const a = el("a", { href: URL.createObjectURL(blob), download: `${QUIZ.quiz_id}_${stamp}.json` });
  document.body.append(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 0);
}

$("context").textContent = QUIZ.context;
QUIZ.transcript.forEach(t => {
  const line = el("div", { class: "line" });
  line.append(el("span", { class: "speaker" }, t.speaker), document.createTextNode(t.text));
  $("transcript").append(line);
});
document.querySelectorAll(".speed button").forEach(b => b.addEventListener("click", () => {
  audio.playbackRate = Number(b.dataset.rate);
  document.querySelectorAll(".speed button").forEach(x => x.classList.toggle("active", x === b));
}));
$("submit").addEventListener("click", submit);
$("save").addEventListener("click", save);
$("retry").addEventListener("click", () => { render(); window.scrollTo(0, 0); });
render();
</script>
</body>
</html>
"""
