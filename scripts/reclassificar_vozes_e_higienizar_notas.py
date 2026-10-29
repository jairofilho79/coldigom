#!/usr/bin/env python3
import sqlite3
import os
import re

DB_PATH = '/Volumes/SSD 2TB SD/dev/coldigom/scripts/validate-acervo/out/snapshot.sqlite'
SQL_OUT = '/Volumes/SSD 2TB SD/dev/coldigom/scripts/aplicar_reclassificacao_vozes_e_notas.sql'

conn = sqlite3.connect(DB_PATH)
c = conn.cursor()

# Carregar mapa de kinds
c.execute('SELECT name, id FROM material_kinds')
KINDS = dict(c.fetchall())

KIND_SOPRANO = KINDS['Soprano Voice']
KIND_ALTO    = KINDS['Alto Voice']
KIND_TENOR   = KINDS['Tenor Voice']
KIND_BASS    = KINDS['Bass Voice']
KIND_BARITONE = KINDS['Baritone Voice']

KIND_CHOIR   = KINDS['Choir']
KIND_AUDIO   = KINDS['Audio']
KIND_DRUMS   = KINDS.get('Drums', KINDS.get('Percussion'))
KIND_SNARE   = KINDS.get('Snare Drum', KINDS.get('Percussion'))
KIND_CYMBAL  = KINDS.get('Cymbal', KINDS.get('Percussion'))
KIND_TIMPANI = KINDS.get('Timpani', KINDS.get('Percussion'))
KIND_PERC    = KINDS.get('Percussion')
KIND_FLUGEL  = KINDS.get('Flugelhorn')
KIND_CLARINET= KINDS.get('Clarinet')
KIND_SCORE   = KINDS.get('Score')
KIND_BASS_INST = KINDS.get('Contra Bass', KINDS.get('Electric Bass'))

statements = []
statements.append('-- Saneamento definitivo de vozes e notas em D1')

deleted_ids = set()

# ----------------------------------------------------------------------
# 1. Ajustar materiais que têm notas 'Soprano', 'Contralto', 'Tenor', 'Baixo'
#    e divisões 'Soprano I/II', 'Tenor I/II', 'Contralto I/II'
# ----------------------------------------------------------------------
c.execute('''
    SELECT pm.id, pm.praise_id, p.name, pm.material_kind, pm.notes, pm.file_path_legacy, pm.url
    FROM praise_materials pm
    JOIN praises p ON pm.praise_id = p.id
    WHERE pm.notes IN ('Soprano', 'Contralto', 'Tenor', 'Baixo', 'Soprano I', 'Soprano II', 'Tenor I', 'Tenor II', 'Contralto I', 'Contralto II')
''')
vocal_rows = c.fetchall()

VOICE_MAP = {
    'Soprano': (KIND_SOPRANO, None),
    'Contralto': (KIND_ALTO, None),
    'Tenor': (KIND_TENOR, None),
    'Baixo': (KIND_BASS, None),
    'Soprano I': (KIND_SOPRANO, 'I'),
    'Soprano II': (KIND_SOPRANO, 'II'),
    'Contralto I': (KIND_ALTO, 'I'),
    'Contralto II': (KIND_ALTO, 'II'),
    'Tenor I': (KIND_TENOR, 'I'),
    'Tenor II': (KIND_TENOR, 'II')
}

for mid, pid, pname, curr_kind, note, fpath, url in vocal_rows:
    tgt_kind, tgt_note = VOICE_MAP[note]
    
    # Verificar se ja existe no mesmo louvor uma versao dessa mesma voz
    c.execute('''
        SELECT id, file_path_legacy, notes 
        FROM praise_materials 
        WHERE praise_id = ? AND material_kind = ? AND id != ?
    ''', (pid, tgt_kind, mid))
    existing = c.fetchall()
    
    is_duplicate = False
    for emid, efpath, enote in existing:
        fn1 = os.path.basename(fpath or url or '').lower()
        fn2 = os.path.basename(efpath or '').lower()
        if fn1 and fn2:
            clean1 = re.sub(r'[^a-z0-9]', '', fn1)
            clean2 = re.sub(r'[^a-z0-9]', '', fn2)
            if clean1 in clean2 or clean2 in clean1 or ('baixo' in clean1 and 'baixo' in clean2) or ('soprano' in clean1 and 'soprano' in clean2) or ('contralto' in clean1 and 'contralto' in clean2) or ('tenor' in clean1 and 'tenor' in clean2):
                is_duplicate = True
                break
                
    if is_duplicate:
        statements.append(f"DELETE FROM praise_materials WHERE id = '{mid}'; -- duplicata {note} em {pname}")
        deleted_ids.add(mid)
    else:
        note_sql = f"'{tgt_note}'" if tgt_note else "NULL"
        statements.append(f"UPDATE praise_materials SET material_kind = '{tgt_kind}', notes = {note_sql} WHERE id = '{mid}'; -- {pname} ({note})")

# ----------------------------------------------------------------------
# 2. Reclassificar Faixas Vocais em Audio (que geravam II, III, IV, V, VI)
# ----------------------------------------------------------------------
c.execute('''
    SELECT pm.id, pm.praise_id, p.name, pm.file_path_legacy, pm.notes
    FROM praise_materials pm
    JOIN praises p ON pm.praise_id = p.id
    JOIN material_kinds mk ON pm.material_kind = mk.id
    WHERE mk.name = 'Audio'
    AND (
        lower(pm.file_path_legacy) LIKE '%soprano%' OR
        lower(pm.file_path_legacy) LIKE '%contralto%' OR
        lower(pm.file_path_legacy) LIKE '%tenor%' OR
        lower(pm.file_path_legacy) LIKE '%baixo%' OR
        lower(pm.file_path_legacy) LIKE '%barítono%' OR
        lower(pm.file_path_legacy) LIKE '%baritono%'
    )
''')
audio_items = c.fetchall()

for mid, pid, pname, fpath, note in audio_items:
    if mid in deleted_ids: continue
    f = (fpath or '').lower()
    tgt_kind = None
    tgt_note = None
    if 'soprano 1' in f or 'soprano1' in f or '1 soprano' in f or '1° soprano' in f or '1º soprano' in f:
        tgt_kind = KIND_SOPRANO; tgt_note = 'I'
    elif 'soprano 2' in f or 'soprano2' in f or '2 soprano' in f or '2° soprano' in f or '2º soprano' in f:
        tgt_kind = KIND_SOPRANO; tgt_note = 'II'
    elif 'soprano' in f:
        tgt_kind = KIND_SOPRANO
    elif 'contralto 1' in f or 'contralto1' in f or '1 contralto' in f or '1° contralto' in f or '1º contralto' in f:
        tgt_kind = KIND_ALTO; tgt_note = 'I'
    elif 'contralto 2' in f or 'contralto2' in f or '2 contralto' in f or '2° contralto' in f or '2º contralto' in f:
        tgt_kind = KIND_ALTO; tgt_note = 'II'
    elif 'contralto' in f:
        tgt_kind = KIND_ALTO
    elif 'tenor 1' in f or 'tenor1' in f or '1 tenor' in f or '1° tenor' in f or '1º tenor' in f:
        tgt_kind = KIND_TENOR; tgt_note = 'I'
    elif 'tenor 2' in f or 'tenor2' in f or '2 tenor' in f or '2° tenor' in f or '2º tenor' in f:
        tgt_kind = KIND_TENOR; tgt_note = 'II'
    elif 'tenor' in f:
        tgt_kind = KIND_TENOR
    elif 'baixo' in f:
        tgt_kind = KIND_BASS
    elif 'baritono' in f or 'barítono' in f:
        tgt_kind = KIND_BARITONE
        
    if tgt_kind:
        note_sql = f"'{tgt_note}'" if tgt_note else "NULL"
        statements.append(f"UPDATE praise_materials SET material_kind = '{tgt_kind}', notes = {note_sql} WHERE id = '{mid}'; -- Audio->{tgt_kind}: {fpath}")

# ----------------------------------------------------------------------
# 3. Reclassificar Instrumentos e Vozes em Choir
# ----------------------------------------------------------------------
c.execute('''
    SELECT pm.id, p.name, pm.file_path_legacy, pm.notes
    FROM praise_materials pm
    JOIN praises p ON pm.praise_id = p.id
    JOIN material_kinds mk ON pm.material_kind = mk.id
    WHERE mk.name = 'Choir'
    AND (
        lower(pm.file_path_legacy) LIKE '%caixa clara%' OR
        lower(pm.file_path_legacy) LIKE '%castanhola%' OR
        lower(pm.file_path_legacy) LIKE '%pratos%' OR
        lower(pm.file_path_legacy) LIKE '%tamboril%' OR
        lower(pm.file_path_legacy) LIKE '%triangle%' OR
        lower(pm.file_path_legacy) LIKE '%tubular%' OR
        lower(pm.file_path_legacy) LIKE '%drum%' OR
        lower(pm.file_path_legacy) LIKE '%tímpano%' OR
        lower(pm.file_path_legacy) LIKE '%timpano%' OR
        lower(pm.file_path_legacy) LIKE '%fluguel%' OR
        lower(pm.file_path_legacy) LIKE '%clarienta%' OR
        lower(pm.file_path_legacy) LIKE '%clarineta%' OR
        lower(pm.file_path_legacy) LIKE '%grade%' OR
        lower(pm.file_path_legacy) LIKE '%contrabass%' OR
        lower(pm.file_path_legacy) LIKE '%- baixo.pdf%' OR
        lower(pm.file_path_legacy) LIKE '%voz - %' OR
        lower(pm.file_path_legacy) LIKE '%[soprano]%' OR
        lower(pm.file_path_legacy) LIKE '%[tenor]%'
    )
''')
choir_items = c.fetchall()

for mid, pname, fpath, note in choir_items:
    if mid in deleted_ids: continue
    f = (fpath or '').lower()
    tgt_kind = None
    if 'caixa clara' in f: tgt_kind = KIND_SNARE
    elif 'castanhola' in f or 'tamboril' in f or 'triangle' in f or 'tubular' in f: tgt_kind = KIND_PERC
    elif 'pratos' in f: tgt_kind = KIND_CYMBAL
    elif 'drum' in f: tgt_kind = KIND_DRUMS
    elif 'timpano' in f or 'tímpano' in f: tgt_kind = KIND_TIMPANI
    elif 'fluguel' in f: tgt_kind = KIND_FLUGEL
    elif 'clarienta' in f or 'clarineta' in f: tgt_kind = KIND_CLARINET
    elif 'grade' in f: tgt_kind = KIND_SCORE
    elif 'contrabass' in f: tgt_kind = KIND_BASS_INST
    elif 'baixo.pdf' in f: tgt_kind = KIND_BASS
    elif 'soprano' in f: tgt_kind = KIND_SOPRANO
    elif 'contralto' in f: tgt_kind = KIND_ALTO
    elif 'tenor' in f: tgt_kind = KIND_TENOR
    elif 'baixo' in f: tgt_kind = KIND_BASS
    
    if tgt_kind:
        statements.append(f"UPDATE praise_materials SET material_kind = '{tgt_kind}', notes = NULL WHERE id = '{mid}'; -- Choir->{tgt_kind}: {fpath}")

# ----------------------------------------------------------------------
# 4. Limpezas pontuais específicas
# ----------------------------------------------------------------------
# Clarineta-baixo no Hino Nacional: zerar nota
statements.append("UPDATE praise_materials SET notes = NULL WHERE file_path_legacy LIKE '%Hino Nacional - Clarineta-baixo.pdf%';")
# Clarineta 3 no Hino Nacional: nota III
statements.append("UPDATE praise_materials SET notes = 'III' WHERE file_path_legacy LIKE '%Hino Nacional - Clarineta3.pdf%';")

# ----------------------------------------------------------------------
# 5. Zerar notas de materiais que se tornaram isolados em seu tipo
# ----------------------------------------------------------------------
statements.append('''
UPDATE praise_materials 
SET notes = NULL 
WHERE notes IS NOT NULL 
AND (
    SELECT count(*) 
    FROM praise_materials pm2 
    WHERE pm2.praise_id = praise_materials.praise_id 
    AND pm2.material_kind = praise_materials.material_kind
) = 1;
''')

with open(SQL_OUT, 'w', encoding='utf-8') as f:
    f.write('\n'.join(statements) + '\n')

print(f'SQL gerado com sucesso em: {SQL_OUT}')
print(f'Total de statements gerados: {len(statements)}')
