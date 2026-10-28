#!/usr/bin/env python3
import sqlite3
import base64
import os
import re
from collections import defaultdict

DB_PATH = '/Volumes/SSD 2TB SD/dev/coldigom/scripts/validate-acervo/out/snapshot.sqlite'
DEST_PATHS = [
    '/Volumes/SSD 2TB SD/dev/coldigom/docs/notas-praise-materials.md',
    '/Volumes/SSD 2TB SD/dev/coldigui/docs/notas-praise-materials.md',
    '/Users/jairofilho79/.antigravity-profiles/conta2/.gemini/antigravity-cli/brain/9de5f5e8-d682-4e54-a440-98cbac1f739c/notas-praise-materials.md'
]

def is_uuid(s):
    if not s: return False
    base = os.path.splitext(os.path.basename(s))[0]
    return bool(re.match(r'^[0-9a-fA-F-]{36}$', base))

def try_decode_b64(path):
    if not path: return ''
    m = re.search(r'/([A-Za-z0-9_\-\+=]{16,})\.(pdf|mp3|chord|wav)$', path)
    if m:
        candidate = m.group(1)
        if re.match(r'^[0-9a-fA-F-]{36}$', candidate): return path
        try:
            b64_str = candidate.replace('-', '+').replace('_', '/')
            mod = len(b64_str) % 4
            if mod == 2: b64_str += '=='
            elif mod == 3: b64_str += '='
            decoded = base64.b64decode(b64_str).decode('utf-8', errors='ignore')
            if decoded and any(ch.isalnum() for ch in decoded):
                return decoded
        except Exception:
            pass
    return path

CATEGORIES = {
    'I': 'Numeração Romana (Partes / Vozes)',
    'II': 'Numeração Romana (Partes / Vozes)',
    'III': 'Numeração Romana (Partes / Vozes)',
    'IV': 'Numeração Romana (Partes / Vozes)',
    'V': 'Numeração Romana (Partes / Vozes)',
    'VI': 'Numeração Romana (Partes / Vozes)',
    'VII': 'Numeração Romana (Partes / Vozes)',
    'I e II': 'Partes Combinadas / Dobras',
    'II e III': 'Partes Combinadas / Dobras',
    'Soprano': 'Naipes Vocais / Faixas de Áudio / Guias',
    'Soprano I': 'Naipes Vocais / Faixas de Áudio / Guias',
    'Soprano II': 'Naipes Vocais / Faixas de Áudio / Guias',
    'Contralto': 'Naipes Vocais / Faixas de Áudio / Guias',
    'Contralto I': 'Naipes Vocais / Faixas de Áudio / Guias',
    'Contralto II': 'Naipes Vocais / Faixas de Áudio / Guias',
    'Contralto III': 'Naipes Vocais / Faixas de Áudio / Guias',
    'Tenor': 'Naipes Vocais / Faixas de Áudio / Guias',
    'Tenor I': 'Naipes Vocais / Faixas de Áudio / Guias',
    'Tenor II': 'Naipes Vocais / Faixas de Áudio / Guias',
    'Baixo': 'Naipes Vocais / Faixas de Áudio / Guias',
    'Baixo I': 'Naipes Vocais / Faixas de Áudio / Guias',
    'Baixo II': 'Naipes Vocais / Faixas de Áudio / Guias',
    'Geral': 'Naipes Vocais / Faixas de Áudio / Guias',
    'Guia Vocal': 'Naipes Vocais / Faixas de Áudio / Guias',
    'Ensaio': 'Naipes Vocais / Faixas de Áudio / Guias',
    'Solo': 'Naipes Vocais / Faixas de Áudio / Guias',
    'Playback': 'Funcional / Pedagógico / Praticidade',
    'Grade': 'Funcional / Pedagógico / Praticidade',
    'Simplificada': 'Funcional / Pedagógico / Praticidade',
    'Iniciante': 'Funcional / Pedagógico / Praticidade',
    'Cifrado': 'Funcional / Pedagógico / Praticidade',
    'Clarone': 'Instrumentação Específica do Arranjador',
    'Piano': 'Instrumentação Específica do Arranjador'
}

def main():
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()

    cur.execute('''
    SELECT 
        pm.notes,
        pm.id as material_id,
        pm.praise_id,
        p.name as praise_name,
        p.number as praise_number,
        COALESCE(mkt.label, mk.name) as material_kind,
        UPPER(pm.type) as material_type,
        COALESCE(pm.file_path_legacy, pm.r2_key, '') as raw_path
    FROM praise_materials pm
    JOIN praises p ON p.id = pm.praise_id
    JOIN material_kinds mk ON mk.id = pm.material_kind
    LEFT JOIN material_kind_translations mkt ON mkt.material_kind_id = mk.id AND mkt.locale = 'pt-BR'
    WHERE pm.notes IS NOT NULL AND pm.notes != ''
    ORDER BY p.name, material_kind;
    ''')
    rows = cur.fetchall()

    total_materials = len(rows)
    distinct_praises_total = len(set(r[2] for r in rows))

    by_note = defaultdict(list)
    for r in rows:
        by_note[r[0]].append(r)

    # Ordenar por frequência decrescente, e depois por nome
    sorted_notes = sorted(by_note.keys(), key=lambda k: (-len(by_note[k]), k))

    def get_best_examples(items):
        def sort_key(it):
            path = try_decode_b64(it[7])
            fn = os.path.basename(path)
            has_real_name = not is_uuid(fn) and len(fn) > 3
            has_path = bool(it[7] and not it[7].startswith('assets/'))
            has_num = bool(it[4])
            return (not has_real_name, not has_path, not has_num, it[3])
        return sorted(items, key=sort_key)

    lines = []
    lines.append('# Catálogo de Notas Geradas para Praise Materials (v2 Consolidada)')
    lines.append('')
    lines.append(f'> Relatório gerado a partir de **{total_materials:,} materiais** anotados via esteira determinística canônica (v2) sobre os clusters de materiais duplicados no acervo Coldigom.')
    lines.append('>')
    lines.append('> Todas as partes instrumentais duplicadas receberam anotações simétricas em algarismos romanos (`I`, `II`, `III`...), naipes vocais e faixas de ensaio foram normalizados canonicamente, variantes de conteúdo foram padronizadas e ruídos legados (algarismos arábicos soltos, versões genéricas e referências a harpa) foram totalmente eliminados.')
    lines.append('')
    lines.append('---')
    lines.append('')
    lines.append('## 📊 Visão Geral e Tabela Consolidada')
    lines.append('')
    lines.append('| # | Nota | Ocorrências | Louvores Distintos | Categoria Funcional | Exemplo Principal (Abrir no Coldigom) |')
    lines.append('|---|---|:---:|:---:|---|---|')

    for idx, note in enumerate(sorted_notes, 1):
        items = by_note[note]
        occ = len(items)
        p_cnt = len(set(it[2] for it in items))
        cat = CATEGORIES.get(note, 'Geral / Outros')
        
        best_list = get_best_examples(items)
        primary = best_list[0]
        p_id = primary[2]
        m_id = primary[1]
        p_name = primary[3]
        m_kind = primary[5]
        link_url = f'https://coldigom-web.pages.dev/praise/{p_id}?materialId={m_id}#material-{m_id}'
        link_text = f'[{p_name} ({m_kind})]({link_url})'
        lines.append(f'| {idx} | **`{note}`** | {occ:,} | {p_cnt:,} | {cat} | {link_text} |')

    lines.append('')
    lines.append('---')
    lines.append('')
    lines.append(f'## 🔍 Detalhamento das {len(sorted_notes)} Notas Únicas com Exemplos Diretos')
    lines.append('')

    for idx, note in enumerate(sorted_notes, 1):
        items = by_note[note]
        occ = len(items)
        p_cnt = len(set(it[2] for it in items))
        cat = CATEGORIES.get(note, 'Geral / Outros')
        
        best_list = get_best_examples(items)
        primary = best_list[0]
        p_id = primary[2]
        m_id = primary[1]
        p_name = primary[3]
        p_num = f' (#{primary[4]})' if primary[4] else ''
        m_kind = primary[5]
        m_type = primary[6]
        raw_p = primary[7]
        decoded_p = try_decode_b64(raw_p)
        fn = os.path.basename(decoded_p) if decoded_p else os.path.basename(raw_p)
        
        lines.append(f'### {idx}. Nota: `{note}`')
        lines.append(f'- **Categoria:** {cat}')
        lines.append(f'- **Total de materiais anotados:** {occ:,}')
        lines.append(f'- **Louvores impactados:** {p_cnt:,}')
        lines.append('')
        lines.append('#### 🎯 Exemplo em Destaque:')
        lines.append(f'- **Louvor:** **{p_name}**{p_num}')
        lines.append(f'- **Material Kind:** `{m_kind}` | **Tipo:** `{m_type}`')
        lines.append(f'- **Material ID:** `{m_id}`')
        lines.append(f'- **Praise ID:** `{p_id}`')
        lines.append(f'- **Arquivo Original:** `{fn}`')
        lines.append(f'- **Caminho no Acervo:** `{decoded_p or raw_p}`')
        lines.append(f'- 🚀 **Acessar no Coldigom:** [Abrir Material no Coldigom Web](https://coldigom-web.pages.dev/praise/{p_id}?materialId={m_id}#material-{m_id})')
        lines.append(f'- 🔗 **Endpoint API:** [Consultar Louvor na API D1](https://coldigom-api.jairofilho79.workers.dev/api/praises/{p_id})')
        lines.append('')
        
        others = best_list[1:4]
        if others:
            lines.append(f'**Outros exemplos com `{note}`:**')
            for oth in others:
                o_pid = oth[2]
                o_mid = oth[1]
                o_pname = oth[3]
                o_kind = oth[5]
                o_raw = oth[7]
                o_dec = try_decode_b64(o_raw)
                o_fn = os.path.basename(o_dec) if o_dec else os.path.basename(o_raw)
                o_url = f'https://coldigom-web.pages.dev/praise/{o_pid}?materialId={o_mid}#material-{o_mid}'
                lines.append(f'- [{o_pname} — {o_kind} ({o_fn})]({o_url})')
            lines.append('')
        lines.append('---')
        lines.append('')

    full_markdown = '\n'.join(lines) + '\n'

    for pth in DEST_PATHS:
        os.makedirs(os.path.dirname(pth), exist_ok=True)
        with open(pth, 'w', encoding='utf-8') as f:
            f.write(full_markdown)
        print(f'Relatório salvo com sucesso em: {pth} ({len(full_markdown):,} bytes)')

if __name__ == '__main__':
    main()
