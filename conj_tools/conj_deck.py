#!/usr/bin/env python3
"""Build a conjugation deck for a list of verbs.

    python3 conj_tools/conj_deck.py --binyan פעל --verbs "לכתוב,לסגור" --out conj_פעל_new
        -> one binyan, deck Hebrew-Russian::Спряжения::<binyan>
    python3 conj_tools/conj_deck.py --group "פעל=לכתוב,לסגור" --group "פיעל=לדבר" --out conj_batch
        -> several binyanim in ONE .apkg, deck Hebrew-Russian::Спряжения

Forms come from pealim.com (Russian version), N random forms per verb
(one past, one future, one present/imperative). Audio: ElevenLabs, falls back
to macOS Carmit. Output: <project>/<out>.apkg + a copy on the Desktop.
Does NOT touch hebrew_words.json.
"""
import argparse, json, os, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
BINYAN_RU = {"פעל": "ПААЛЬ", "פיעל": "ПИЭЛЬ", "הפיעל": "hИФЪИЛЬ",
             "התפעל": "hИТПАЭЛЬ", "נפעל": "НИФЪАЛЬ"}

ap = argparse.ArgumentParser()
ap.add_argument("--binyan", choices=BINYAN_RU)
ap.add_argument("--verbs", help="comma-separated infinitives without nikud")
ap.add_argument("--group", action="append", default=[],
                help='BINYAN=verb1,verb2 (repeatable): all groups go into one .apkg')
ap.add_argument("--out", required=True, help="output name without .apkg, e.g. conj_פעל_new")
ap.add_argument("--force", default="", help='verb=/ru/dict/<id>-<slug>/,... when search misses the page')
ap.add_argument("--seed", type=int, default=int(time.time()))
a = ap.parse_args()

if a.group:
    if a.binyan or a.verbs:
        ap.error("use either --group or --binyan/--verbs")
    groups = []
    for g in a.group:
        b, _, v = g.partition("=")
        if b not in BINYAN_RU or not v:
            ap.error(f"bad --group {g!r}: need BINYAN=verb1,verb2 with BINYAN in {', '.join(BINYAN_RU)}")
        groups.append((b, v))
    deck = "Hebrew-Russian::Спряжения"
elif a.binyan and a.verbs:
    groups = [(a.binyan, a.verbs)]
    deck = f"Hebrew-Russian::Спряжения::{a.binyan}"
else:
    ap.error("need --binyan and --verbs, or --group")

tmp = tempfile.mkdtemp(prefix="conj_")
merged, failed = [], []
for i, (b, verbs) in enumerate(groups):
    part = os.path.join(tmp, f"entries_{i}.json")
    env = dict(os.environ, SEED=str(a.seed + i), OUT=part, FORCE=a.force)
    r = subprocess.run([sys.executable, os.path.join(HERE, "build_conj.py"),
                        b, BINYAN_RU[b], verbs], env=env)
    if r.returncode or not os.path.exists(part):
        print(f"✗ сбор форм с pealim не удался: {b}", flush=True)
        failed.append(b)
        continue
    for e in json.load(open(part, encoding="utf-8")):
        e["binyan"] = b  # make_apkg2 uses it for the Russian meaning, then drops it
        merged.append(e)
if not merged:
    sys.exit("✗ сбор форм с pealim не удался")
entries = os.path.join(tmp, "entries.json")
json.dump(merged, open(entries, "w", encoding="utf-8"), ensure_ascii=False)
subprocess.run([sys.executable, os.path.join(HERE, "make_apkg2.py"),
                entries, a.out, groups[0][0], deck], check=True)
if failed:
    sys.exit(f"⚠ без спряжений остались биньяны: {', '.join(failed)}")
