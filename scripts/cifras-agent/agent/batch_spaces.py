"""Runner autonomo de correcao de espacos (estrato seguro) em lotes.

Para cada item da fila (detect_spacing) ainda nao processado, com portoes:
- mismatches==0 no detector e pior recuo <=32pt;
- reconstrucao do esqueleto: toda linha com soltos casa com o .chord atual
  por similaridade, contagem de tokens igual, e classificacao solto/colado
  do arquivo igual a do esqueleto em todos os tokens (sem flips);
- barras do esqueleto == colados do arquivo nas linhas tocadas;
- reescrita so de espacos ao redor de soltos; nomes/letra/colados intactos.
Publica com backup previo no R2, readback por SHA-256 e manifesto append-only.
Item que falha qualquer portao vai para a fila de agentes (estado=agente).

Uso:
  python3 -m agent.batch_spaces [--batch 25] [--dry-run]
Estado/manifesto/backups em scripts/cifras-agent/out/correcao_spaces/.
"""
from __future__ import annotations

import argparse
import difflib
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.acervo import load_praise
from agent.chords import CHORD_TOKEN_RE, glued_and_loose, is_chord
from agent.crop import segment_hymns
from agent.ink import measure
from agent.page import load_page, norm_text
from agent.skeleton import READER_SPACE_PT
from agent import skeleton as sk_mod
from agent.detect_spacing import body_lines, tokens_of, STATE_DIR

API_DIR = os.path.join(
    os.environ.get("COLDIGOM_ROOT")
    or os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")),
    "api",
)
FILA = os.path.join(STATE_DIR, "fila.jsonl")
ESTADO = os.path.join(STATE_DIR, "estado.json")
MANIFESTO = os.path.join(STATE_DIR, "manifesto.jsonl")
BACKUPS = os.path.join(STATE_DIR, "backups")
BUCKET_KEY = "storage/assets/praises/{praise_id}/{chord_id}.chord"


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    return sha_bytes(open(p, "rb").read())


def spaces(pt):
    if pt is None:
        return 1
    return max(1, min(12, round(pt / READER_SPACE_PT)))


def wrangler(*args):
    r = subprocess.run(["wrangler", *args], cwd=API_DIR, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout)[-400:])
    return r.stdout


def load_fila():
    rows = []
    with open(FILA, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def load_estado():
    if os.path.exists(ESTADO):
        return json.load(open(ESTADO, encoding="utf-8"))
    return {}


def save_estado(est):
    os.makedirs(STATE_DIR, exist_ok=True)
    json.dump(est, open(ESTADO, "w"), ensure_ascii=False, indent=1)


def build_corrected(item):
    """Retorna (novo_texto, changes) ou levanta ValueError com o motivo do portao."""
    pm = load_praise(item["pdf"])
    target = (pm.number or item["number"]).lstrip("0") or "0"
    page = load_page(item["pdf"], page_no=0, expected_numbers=pm.catalog_numbers() or None)
    regions = segment_hymns(page)
    region = next((r for r in regions if r.number.lstrip("0") == target), None)
    if region is None:
        raise ValueError("sem_regiao")
    ink = measure(page.img, page.scale, page.line_height())
    sk = sk_mod.build(page, region, ink)

    src = open(item["chord"], encoding="utf-8", errors="ignore").read()
    lines = src.split("\n")
    body_idx = []
    for i, s in enumerate(lines):
        if not s.strip() or re.match(r"^\s*\{[^}]*\}\s*$", s):
            continue
        if re.fullmatch(r"\s*\[\*[^\]]*\]\s*", s):
            continue
        body_idx.append(i)
    body = [lines[i] for i in body_idx]
    cur_norm = [norm_text(CHORD_TOKEN_RE.sub("", l)) for l in body]
    sk_lines = [l for l in sk.lines if l.kind == "lyric"]

    changes = []
    used = set()
    for sl in sk_lines:
        if not any(c.bar is None and c.x > 0 for c in sl.chords):
            continue
        sn = norm_text(sl.text)
        best_i, best_r = -1, 0.0
        for i, cn in enumerate(cur_norm):
            if i in used:
                continue
            r = difflib.SequenceMatcher(None, sn, cn).ratio() if sn and cn else 0.0
            if r > best_r:
                best_r, best_i = r, i
        if best_i < 0 or best_r < 0.6:
            raise ValueError(f"linha sem match: {sl.text[:40]!r}")
        used.add(best_i)
        raw_line = body[best_i]
        toks = [t for t in CHORD_TOKEN_RE.finditer(raw_line) if not t.group(1).startswith("*")]
        if len(toks) != len(sl.chords):
            raise ValueError(f"contagem diverge linha {sl.text[:30]!r}: esq={len(sl.chords)} arq={len(toks)}")
        cur_toks = tokens_of(raw_line)
        if len(cur_toks) != len(toks):
            raise ValueError("tokens_of diverge")
        # portao: classificacao solto/colado identica token a token
        for tok, chord in zip(cur_toks, sl.chords):
            sk_loose = chord.bar is None and chord.x > 0
            if sk_loose == tok["glued"]:
                raise ValueError(f"flip solto/colado em {tok['name']!r} linha {sl.text[:30]!r}")
        # portao: barras do esqueleto == colados do arquivo na linha
        glued_file, _ = glued_and_loose(raw_line)
        if glued_file != len(sl.bars):
            raise ValueError(f"barras divergem linha {sl.text[:30]!r}: esq={len(sl.bars)} arq={glued_file}")

        out = []
        pos = 0
        changed = False
        for ti, (tok_m, chord) in enumerate(zip(toks, sl.chords)):
            seg_before = raw_line[pos:tok_m.start()]
            trail_old = len(seg_before) - len(seg_before.rstrip(" "))
            j = tok_m.end()
            lead_old = 0
            while j < len(raw_line) and raw_line[j] == " ":
                lead_old += 1
                j += 1
            is_loose = chord.bar is None and chord.x > 0
            if is_loose and chord.syllable_x0 is not None:
                need_lead = spaces(chord.syllable_x0 - chord.x)
                need_trail = spaces(chord.x - chord.prev_end_x1) if chord.prev_end_x1 is not None else 1
                has_next = ti < len(toks) - 1
                next_same = (has_next and sl.chords[ti + 1].bar is None
                             and sl.chords[ti + 1].syllable_x0 == chord.syllable_x0)
                if next_same:
                    need_lead = 1
                seg = seg_before.rstrip(" ")
                if seg.strip():
                    seg += " " * need_trail
                    if need_trail != trail_old:
                        changed = True
                out.append(seg + tok_m.group(0))
                out.append(" " * need_lead)
                if need_lead != lead_old:
                    changed = True
                if changed:
                    changes.append({"line": sl.text[:56], "chord": tok_m.group(1),
                                    "trail": [trail_old, need_trail], "lead": [lead_old, need_lead]})
            else:
                out.append(seg_before + tok_m.group(0))
                out.append(raw_line[tok_m.end():j])
            pos = j
        out.append(raw_line[pos:])
        if changed:
            lines[body_idx[best_i]] = "".join(out)
    new_text = "\n".join(lines)

    # verificacao mecanica global
    def strip_spaces(t):
        return [re.sub(r"\s+", " ", CHORD_TOKEN_RE.sub("", l)).strip() for l in t.split("\n")]
    if strip_spaces(src) != strip_spaces(new_text):
        raise ValueError("letra mudou alem dos espacos")
    def names(t):
        return [m.group(1) for l in t.split("\n") for m in CHORD_TOKEN_RE.finditer(l)
                if not m.group(1).startswith("*")]
    if names(src) != names(new_text):
        raise ValueError("sequencia de acordes mudou")
    for n in names(new_text):
        if not is_chord(n):
            raise ValueError(f"nome invalido pos-reescrita: {n!r}")
    return new_text, changes


def publish(item, new_text, dry_run):
    chord_id = item["chord_id"]
    praise_id = item["praise_id"]
    key = BUCKET_KEY.format(praise_id=praise_id, chord_id=chord_id)
    cand = os.path.join(STATE_DIR, f".cand-{chord_id}.chord")
    os.makedirs(STATE_DIR, exist_ok=True)
    open(cand, "w", encoding="utf-8").write(new_text)
    cand_sha = sha_file(cand)
    if dry_run:
        os.remove(cand)
        return {"dry_run": True, "candidate_sha256": cand_sha}
    # backup do remoto atual + conferencia com o espelho local
    os.makedirs(BACKUPS, exist_ok=True)
    backup = os.path.join(BACKUPS, f"{chord_id}.chord")
    wrangler("r2", "object", "get", f"coldigom-assets/{key}", "--remote", f"--file={backup}")
    old_sha = sha_file(backup)
    local_sha = sha_file(item["chord"])
    if old_sha != local_sha:
        raise ValueError(f"remoto diverge do espelho local (remoto {old_sha[:8]} local {local_sha[:8]})")
    backup_named = os.path.join(BACKUPS, f"{chord_id}.chord.bak-{old_sha[:8]}")
    if not os.path.exists(backup_named):
        shutil.copy(backup, backup_named)
    wrangler("r2", "object", "put", f"coldigom-assets/{key}", "--remote", f"--file={cand}")
    readback = os.path.join(STATE_DIR, f".read-{chord_id}.chord")
    wrangler("r2", "object", "get", f"coldigom-assets/{key}", "--remote", f"--file={readback}")
    if sha_file(readback) != cand_sha:
        raise RuntimeError("readback diverge do candidato")
    mirrors = [item["chord"]] + glob.glob(os.path.join(API_DIR, "*", f"{chord_id}.chord"))
    for m in mirrors:
        shutil.copy(cand, m)
    os.remove(cand)
    os.remove(readback)
    rec = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "number": item["number"], "name": item["name"],
        "praise_id": praise_id, "chord_id": chord_id, "r2_key": key,
        "old_sha256": old_sha, "new_sha256": cand_sha,
        "backup_path": backup_named, "mirrors": mirrors,
    }
    with open(MANIFESTO, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", type=int, default=25)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    rows = [r for r in load_fila() if not r.get("skip")]
    est = load_estado()

    def score(r):
        return ((r.get("worst") or {}).get("score") or 0)

    def eligible(r):
        cid = r["chord_id"]
        if cid in est and est[cid].get("status") in ("publicado", "agente", "erro", "divergente"):
            return False
        w = r.get("worst") or {}
        mism = r.get("mismatches")
        if mism is None or mism != 0:
            return False
        if (w.get("indent_pt") or 999) > 32:
            return False
        if score(r) < 1:
            return False
        return True

    cand = sorted([r for r in rows if eligible(r)],
                  key=lambda r: (-score(r), -((r.get("worst") or {}).get("indent_pt") or 0)))
    batch = cand[: args.batch]
    summary = {"batch": len(batch), "publicados": 0, "dry_ok": 0, "agente": 0, "erros": []}
    for item in batch:
        cid = item["chord_id"]
        try:
            new_text, changes = build_corrected(item)
            if not changes and not args.dry_run:
                est[cid] = {"status": "sem_mudanca", "number": item["number"]}
                save_estado(est)
                continue
            rec = publish(item, new_text, args.dry_run)
            if args.dry_run:
                summary["dry_ok"] += 1
                est[cid] = {"status": "dry_ok", "number": item["number"], "changes": len(changes)}
            else:
                summary["publicados"] += 1
                est[cid] = {"status": "publicado", "number": item["number"],
                            "name": item["name"], "new_sha256": rec["new_sha256"],
                            "old_sha256": rec["old_sha256"], "changes": len(changes)}
            save_estado(est)
        except ValueError as e:
            msg = str(e)
            if msg.startswith("remoto diverge"):
                est[cid] = {"status": "divergente", "number": item["number"], "erro": msg}
            else:
                est[cid] = {"status": "agente", "number": item["number"], "erro": msg}
                summary["agente"] += 1
            save_estado(est)
        except Exception as e:
            est[cid] = {"status": "erro", "number": item["number"], "erro": repr(e)[:200]}
            summary["erros"].append({"chord_id": cid, "number": item["number"], "erro": repr(e)[:160]})
            save_estado(est)
    print(json.dumps(summary, ensure_ascii=False))
    print(f"restantes_elegiveis={len(cand) - len(batch)}")


if __name__ == "__main__":
    main()
