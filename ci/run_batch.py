#!/usr/bin/env python3
"""Run one batch of new words on GitHub Actions (no Mac needed).

    python3 ci/run_batch.py batches/2026-12-11.json OUT_DIR

The batch file is either a list of word entries (same format as
add_words.py --words-file) or {"words": [...], "conj": true}.
Steps: add_words.py (JSON + audio + .apkg + push to main), then conjugation
cards for the verbs that were actually added (conj_tools/conj_deck.py, Pealim).
All .apkg files and report.txt go to OUT_DIR.
The ElevenLabs key comes from the ELEVENLABS_API_KEY env var (repo secret HEBREW_CARDS_CLAUDE)
and is written only to the runner's ~/.config/hebrew-json/elevenlabs_key.
"""
import collections, glob, json, os, re, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
batch_path, out_dir = sys.argv[1], sys.argv[2]
name = os.path.splitext(os.path.basename(batch_path))[0]
os.makedirs(out_dir, exist_ok=True)
report = []

def log(line=""):
    print(line, flush=True)
    report.append(line)

# 1. key from the repo secret -> the path add_words.py already reads
key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
if not key:
    log("✗ Нет секрета HEBREW_CARDS_CLAUDE (ключ ElevenLabs) в настройках репо — ничего не делаю.")
    open(os.path.join(out_dir, "report.txt"), "w").write("\n".join(report) + "\n")
    sys.exit(1)
# 1a. check the key before touching the base (no credits spent:
# a valid TTS-only key gets "missing_permissions" here, a wrong one "invalid_api_key")
import urllib.request, urllib.error
shape = (f"длина {len(key)}, начинается с sk_: {'да' if key.startswith('sk_') else 'нет'}, "
         f"кавычки внутри: {'да' if any(q in key for q in '\'\"') else 'нет'}, "
         f"пробелы внутри: {'да' if any(c.isspace() for c in key) else 'нет'}")
try:
    req = urllib.request.Request("https://api.elevenlabs.io/v1/user/subscription", headers={"xi-api-key": key})
    urllib.request.urlopen(req, timeout=30).read()
    verdict = "ok"
except urllib.error.HTTPError as e:
    body = e.read().decode("utf-8", "replace")
    verdict = "invalid" if "invalid_api_key" in body else ("ok" if "missing_permissions" in body else f"http {e.code}")
except Exception as e:
    verdict = f"error {e.__class__.__name__}"
log(f"Ключ ElevenLabs: {verdict} ({shape})")
if verdict == "invalid":
    log("✗ ElevenLabs не принял ключ — базу не трогаю.")
    open(os.path.join(out_dir, "report.txt"), "w", encoding="utf-8").write("\n".join(report) + "\n")
    sys.exit(1)

kdir = os.path.expanduser("~/.config/hebrew-json")
os.makedirs(kdir, mode=0o700, exist_ok=True)
kpath = os.path.join(kdir, "elevenlabs_key")
with open(os.open(kpath, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
    f.write(key)

data = json.load(open(batch_path, encoding="utf-8"))
words = data["words"] if isinstance(data, dict) else data
want_conj = data.get("conj", True) if isinstance(data, dict) else True
tmp_words = os.path.join(os.environ.get("RUNNER_TEMP", "/tmp"), f"batch_{name}.json")
json.dump(words, open(tmp_words, "w", encoding="utf-8"), ensure_ascii=False)

for old in glob.glob(os.path.join(ROOT, "*.apkg")):
    os.remove(old)

# 2. words: JSON + audio + decks + push of hebrew_words.json
head_before = subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
log(f"Партия {name}: {len(words)} слов")
r = subprocess.run([sys.executable, os.path.join(ROOT, "add_words.py"), "--words-file", tmp_words],
                   capture_output=True, text=True, cwd=ROOT)
out = r.stdout + r.stderr
print(out, flush=True)
for line in out.splitlines():
    if line.strip().startswith(("+ ", "Пропущено", "JSON", "→", "⚠", "✗", "✓", "Готово")):
        log(line.rstrip())
failed = r.returncode != 0 or "НЕ опубликована" in out or "Без озвучки" in out or "запасным голосом" in out

# words without sound must not stay in the base, or a rerun would skip them as duplicates
if "Без озвучки" in out:
    head_now = subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if head_now != head_before:
        rv = subprocess.run(["git", "-C", ROOT, "revert", "--no-edit", f"{head_before}..{head_now}"], capture_output=True, text=True)
        ps = subprocess.run(["git", "-C", ROOT, "push", "-q", "origin", "main"], capture_output=True, text=True)
        if rv.returncode == 0 and ps.returncode == 0:
            log("↩ Есть слова без озвучки: изменения базы откатаны, партию можно запустить заново")
        else:
            log("⚠ Не удалось откатить базу: " + (rv.stderr + ps.stderr).strip()[:300])
    for d in glob.glob(os.path.join(ROOT, "*.apkg")):
        os.remove(d)
    log("Колоды без звука не выкладываю. Остановился до спряжений.")
    open(os.path.join(out_dir, "report.txt"), "w", encoding="utf-8").write("\n".join(report) + "\n")
    os.remove(kpath)
    sys.exit(1)

# 3. conjugation cards for verbs that were added in this run
added = set(re.findall(r"^\s*\+ (\S.*?) \(", out, re.M))
by_binyan = collections.defaultdict(list)
for w in words:
    sec = w.get("section", "")
    if sec != "מילים" and w["hebrew"].strip() in added:
        by_binyan[sec.replace(" מילים", "")].append(w["hebrew"].strip())
conj_failed = False
if want_conj:
    for binyan, verbs in by_binyan.items():
        outname = f"conj_{binyan}_{name}"
        log(f"Спряжения {binyan}: {', '.join(verbs)}")
        c = subprocess.run([sys.executable, os.path.join(ROOT, "conj_tools", "conj_deck.py"),
                            "--binyan", binyan, "--verbs", ",".join(verbs), "--out", outname],
                           capture_output=True, text=True, cwd=ROOT)
        cout = c.stdout + c.stderr
        print(cout, flush=True)
        for line in cout.splitlines():
            if line.startswith(("✗", "DONE", "⚠")) or "не удался" in line:
                log(line.rstrip())
        if c.returncode != 0:
            conj_failed = True
            log(f"⚠ Спряжения {binyan} не собраны (код {c.returncode})")

# 4. collect decks
decks = sorted(glob.glob(os.path.join(ROOT, "*.apkg")))
for d in decks:
    shutil.copy(d, out_dir)
log("Файлы: " + (", ".join(os.path.basename(d) for d in decks) or "нет"))
open(os.path.join(out_dir, "report.txt"), "w", encoding="utf-8").write("\n".join(report) + "\n")
os.remove(kpath)
sys.exit(1 if failed else (2 if conj_failed else 0))
