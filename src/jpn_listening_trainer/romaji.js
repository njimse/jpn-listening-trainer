// Romaji -> kana conversion, IME-style.
//
// lowercase -> hiragana, UPPERCASE -> katakana (decided by the first letter of each syllable).
// `convert(text, final)`: when `final` is false, a trailing partial syllable ("k", "ky", "n",
// "nn", "ts", ...) is left as romaji so typing can continue; when true it is resolved.
// Text that is already kana passes through unchanged, so the function can be re-run on a
// field's whole value after every keystroke.
const Romaji = (() => {
  const T = {};
  const V = "aiueo";
  const rows = {
    "": "あいうえお", k: "かきくけこ", g: "がぎぐげご", s: "さしすせそ", z: "ざじずぜぞ",
    t: "たちつてと", d: "だぢづでど", n: "なにぬねの", h: "はひふへほ", b: "ばびぶべぼ",
    p: "ぱぴぷぺぽ", m: "まみむめも", r: "らりるれろ",
  };
  for (const [c, kana] of Object.entries(rows)) [...kana].forEach((k, i) => { T[c + V[i]] = k; });

  // Consonant + y + vowel: きゃ, しぃ, ちぇ, ...
  const yBase = {
    k: "き", g: "ぎ", s: "し", z: "じ", t: "ち", d: "ぢ", n: "に", h: "ひ", b: "び", p: "ぴ",
    m: "み", r: "り", c: "ち", j: "じ", f: "ふ", v: "ゔ",
  };
  const ySmall = { a: "ゃ", i: "ぃ", u: "ゅ", e: "ぇ", o: "ょ" };
  for (const [c, base] of Object.entries(yBase)) {
    for (const [v, small] of Object.entries(ySmall)) T[c + "y" + v] = base + small;
  }

  Object.assign(T, {
    sha: "しゃ", shi: "し", shu: "しゅ", she: "しぇ", sho: "しょ",
    cha: "ちゃ", chi: "ち", chu: "ちゅ", che: "ちぇ", cho: "ちょ",
    ja: "じゃ", ji: "じ", ju: "じゅ", je: "じぇ", jo: "じょ",
    tsa: "つぁ", tsi: "つぃ", tsu: "つ", tse: "つぇ", tso: "つぉ",
    fa: "ふぁ", fi: "ふぃ", fu: "ふ", fe: "ふぇ", fo: "ふぉ",
    va: "ゔぁ", vi: "ゔぃ", vu: "ゔ", ve: "ゔぇ", vo: "ゔぉ",
    ya: "や", yu: "ゆ", yo: "よ", ye: "いぇ",
    wa: "わ", wi: "うぃ", wu: "う", we: "うぇ", wo: "を",
    thi: "てぃ", thu: "てゅ", dhi: "でぃ", dhu: "でゅ", twu: "とぅ", dwu: "どぅ",
    kwa: "くぁ", gwa: "ぐぁ",
    "n'": "ん", xn: "ん",
    xa: "ぁ", xi: "ぃ", xu: "ぅ", xe: "ぇ", xo: "ぉ",
    xya: "ゃ", xyu: "ゅ", xyo: "ょ", xtu: "っ", xtsu: "っ", xwa: "ゎ", xka: "ゕ", xke: "ゖ",
  });
  for (const k of Object.keys(T)) {
    if (k.startsWith("x") && k !== "xn") T["l" + k.slice(1)] = T[k];  // la = xa, ltu = xtu, ...
  }

  const PUNCT = {
    "-": "ー", ",": "、", ".": "。", "?": "？", "!": "！", "[": "「", "]": "」", "~": "〜", "/": "・",
  };

  const PREFIXES = new Set();
  for (const k of Object.keys(T)) for (let i = 1; i < k.length; i++) PREFIXES.add(k.slice(0, i));

  const VOWEL_Y = "aiueoy";
  const toKatakana = (s) => s.replace(/[ぁ-ゖ]/g, (c) => String.fromCharCode(c.charCodeAt(0) + 0x60));

  function convert(s, final = true) {
    const lower = s.toLowerCase();
    let out = "";
    let i = 0;
    while (i < s.length) {
      const ch = lower[i];
      if (!/[a-z']/.test(ch)) {
        out += PUNCT[s[i]] ?? s[i];
        i++;
        continue;
      }
      const conv = s[i] !== ch ? toKatakana : (h) => h;

      let matched = false;
      for (let len = 4; len >= 1; len--) {
        const key = lower.slice(i, i + len);
        if (key.length === len && T[key]) {
          out += conv(T[key]);
          i += len;
          matched = true;
          break;
        }
      }
      if (matched) continue;

      const next = lower[i + 1];
      if (ch === "n") {
        if (next === "n") {
          // "nn": ん, unless a vowel follows ("konnichiha" -> こんにちは, "konna" -> こんな).
          const after = lower[i + 2];
          if (after === undefined) {
            if (final) { out += conv("ん"); i += 2; } else { out += s.slice(i); i = s.length; }
          } else if (VOWEL_Y.includes(after)) {
            out += conv("ん"); i += 1;
          } else {
            out += conv("ん"); i += 2;
          }
          continue;
        }
        if (next === undefined) {
          if (final) out += conv("ん"); else out += s[i];
          i++;
          continue;
        }
        if (!VOWEL_Y.includes(next) && next !== "'") {
          out += conv("ん");
          i++;
          continue;
        }
      }
      // Doubled consonant -> small tsu: kitte -> きって, matcha -> まっちゃ.
      if (next && ((ch === next && !"aiueon'".includes(ch)) || (ch === "t" && lower.slice(i + 1, i + 3) === "ch"))) {
        out += conv("っ");
        i++;
        continue;
      }
      if (!final && PREFIXES.has(lower.slice(i))) {
        out += s.slice(i);  // partial syllable at the end: keep typing
        break;
      }
      out += s[i];
      i++;
    }
    return out;
  }

  return { convert, toKatakana };
})();

if (typeof module !== "undefined") module.exports = Romaji;
