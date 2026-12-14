"""Detector de deficit de espacos em .chord vs geometria do PDF fonte.

Para cada material .chord com PDF fonte (metadata.yml: source_material_id),
mede no PDF o indent de cada acorde solto (glifo -> silaba) e compara com os
espacos que o arquivo atual grava. Saida JSONL (1 linha por item) ordenavel
por deficit. Uso:
  python3 -m agent.detect_spacing [--limit N] [--stride N] [--workers 4]
"""
from __future__ import annotations

import argparse
import difflib
import glob
import json
import os
import re
import sys

import yaml

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.acervo import load_praise
from agent.chords import CHORD_TOKEN_RE
from agent.crop import segment_hymns
from agent.ink import measure
from agent.page import load_page, norm_text
from agent.skeleton import READER_SPACE_PT
from agent import skeleton as sk_mod

ROOT = os.environ.get("COLDIGOM_ROOT") or os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..")
)
STORAGE = os.path.join(ROOT, "storage", "assets", "praises")
STATE_DIR = os.path.join(ROOT, "scripts", "cifras-agent", "out", "correcao_spaces")


def enumerate_items():
    items = []
    for meta_path in sorted(glob.glob(os.path.join(STORAGE, "*", "metadata.yml"))):
        d = os.path.dirname(meta_path)
        try:
            m = yaml.safe_load(open(meta_path, encoding="utf-8")) or {}
        except Exception:
            continue
        for mat in m.get("praise_materiais") or []:
            if mat.get("type") != "chord":
                continue
            src = mat.get("source_material_id")
            chord_id = mat.get("praise_material_id")
            if not src or not chord_id:
                continue
            pdf = os.path.join(d, src + ".pdf")
            chord = os.path.join(d, chord_id + ".chord")
            if os.path.exists(pdf) and os.path.exists(chord):
                items.append({
                    "praise_id": m.get("praise_id"),
                    "number": str(m.get("praise_number") or ""),
                    "name": str(m.get("praise_name") or ""),
                    "chord_id": chord_id,
                    "pdf": pdf,
                    "chord": chord,
                })
    return items


def body_lines(text):
    out = []
    for raw in text.splitlines():
        s = raw.rstrip("\n")
        if not s.strip() or re.match(r"^\s*\{[^}]*\}\s*$", s):
            continue
        if re.fullmatch(r"\s*\[\*[^\]]*\]\s*", s):
            continue
        out.append(s)
    return out


def tokens_of(line):
    toks = []
    for m in CHORD_TOKEN_RE.finditer(line):
        name = m.group(1)
        if name.startswith("*"):
            continue
        j = m.end()
        lead = 0
        while j < len(line) and line[j] == " ":
            lead += 1
            j += 1
        k = m.start() - 1
        trail = 0
        while k >= 0 and line[k] == " ":
            trail += 1
            k -= 1
        before = line[m.start() - 1] if m.start() > 0 else " "
        after = line[m.end()] if m.end() < len(line) else " "
        glued = not (before.isspace() or before == "]") or not (after.isspace() or after == "[")
        toks.append({"name": name, "lead": lead, "trail": trail, "glued": glued})
    return toks


def needed(pt):
    if pt is None:
        return 1
    return max(1, min(12, round(pt / READER_SPACE_PT)))


def analyze(item):
    pm = load_praise(item["pdf"])
    target = (pm.number or item["number"]).lstrip("0") or "0"
    page = load_page(item["pdf"], page_no=0, expected_numbers=pm.catalog_numbers() or None)
    regions = segment_hymns(page)
    region = next((r for r in regions if r.number.lstrip("0") == target), None)
    if region is None:
        return {"skip": "sem_regiao", **item}
    ink = measure(page.img, page.scale, page.line_height())
    sk = sk_mod.build(page, region, ink)

    sk_lines = [l for l in sk.lines if l.kind == "lyric"]
    cur_text = open(item["chord"], encoding="utf-8", errors="ignore").read()
    cur_lines = body_lines(cur_text)
    cur_norm = [norm_text(CHORD_TOKEN_RE.sub("", l)) for l in cur_lines]

    worst = None
    mismatches = 0
    for sl in sk_lines:
        loose = [c for c in sl.chords if c.bar is None and c.x > 0 and c.syllable_x0 is not None]
        if not loose:
            continue
        sn = norm_text(sl.text)
        best_i, best_r = -1, 0.0
        for i, cn in enumerate(cur_norm):
            r = difflib.SequenceMatcher(None, sn, cn).ratio() if sn and cn else 0.0
            if r > best_r:
                best_r, best_i = r, i
        if best_i < 0 or best_r < 0.55:
            mismatches += 1
            continue
        cur_toks = [t for t in tokens_of(cur_lines[best_i]) if not t["glued"]]
        if len(cur_toks) != len(loose):
            mismatches += 1
        for c, tok in zip(loose, cur_toks):
            indent_pt = round(c.syllable_x0 - c.x, 1)
            need_lead = needed(indent_pt)
            deficit_lead = need_lead - tok["lead"]
            deficit_trail = 0
            need_trail = 1
            if c.prev_end_x1 is not None:
                need_trail = needed(c.x - c.prev_end_x1)
                deficit_trail = need_trail - tok["trail"]
            rec = {
                "score": max(deficit_lead, deficit_trail),
                "deficit_lead": deficit_lead,
                "deficit_trail": deficit_trail,
                "chord_raw": c.raw,
                "indent_pt": indent_pt,
                "need_lead": need_lead,
                "actual_lead": tok["lead"],
                "need_trail": need_trail,
                "actual_trail": tok["trail"],
                "line": sl.text[:70],
            }
            if worst is None or rec["score"] > worst["score"]:
                worst = rec
    return {
        "number": item["number"],
        "name": item["name"],
        "chord_id": item["chord_id"],
        "praise_id": item["praise_id"],
        "pdf": item["pdf"],
        "chord": item["chord"],
        "worst": worst,
        "mismatches": mismatches,
        "sk_chords": sum(len(l.chords) for l in sk.lines),
    }


def _job(item):
    try:
        return analyze(item)
    except Exception as e:
        return {"skip": repr(e)[:200], **item}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--stride", type=int, default=1)
    ap.add_argument("--out", default=os.path.join(STATE_DIR, "fila.jsonl"))
    args = ap.parse_args()

    items = enumerate_items()
    if args.stride > 1:
        items = items[:: args.stride]
    if args.limit:
        items = items[: args.limit]
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    print(f"corpus={len(items)} out={args.out}", flush=True)

    def iter_results():
        if args.workers > 1:
            from multiprocessing import Pool
            with Pool(args.workers) as pool:
                yield from pool.imap_unordered(_job, items, chunksize=4)
        else:
            for it in items:
                yield _job(it)

    done = rows = skips = 0
    with open(args.out, "w", encoding="utf-8") as f:
        for r in iter_results():
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            done += 1
            if r.get("skip"):
                skips += 1
            else:
                rows += 1
            if done % 200 == 0:
                print(f"{done}/{len(items)}", flush=True)
    print(f"FIM medidos={rows} skips={skips} -> {args.out}", flush=True)


if __name__ == "__main__":
    main()
