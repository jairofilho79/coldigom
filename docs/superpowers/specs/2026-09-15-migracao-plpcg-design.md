# Migração PLPCG → Coldigom — design

Data: 2026-09-15 · Estado: proposta aprovada em conversa, aguardando revisão do spec

## 1. O problema

O PLPCG (plpcg.com, PWA SvelteKit em `dev/plpcjf`) e o Coldigom guardam o mesmo
acervo em dois bancos e dois buckets. O dono quer desligar o PLPCG. Para isso
três coisas precisam ser verdade, nesta ordem:

1. **toda entrada do PLPCG tem um material equivalente no coldigom**, no
   louvor certo, com o kind certo — mesmo que o arquivo do coldigom seja outra
   versão do mesmo material;
2. **o que só existe no PLPCG entra no coldigom** (upload no R2 + linha em
   `praise_materials`, criando o praise quando ele não existe);
3. **o app Flutter (`dev/coldigui`) passa a ler só do coldigom**, e os links
   antigos do PLPCG (`?s=<short_id>`) continuam resolvendo.

O que torna isso difícil não é volume (4.633 entradas), é confiabilidade: o
PLPCG não guarda id do coldigom, o coldigom não guarda id do PLPCG, e nem todo
material é o mesmo arquivo dos dois lados.

## 2. Inventário medido (D1 `plpcg-catalog` + D1 `coldigom` + disco, 2026-09-15)

### 2.1 O PLPCG

- D1 `plpcg-catalog`, tabela `louvores`: `pdf_id` (base64 urlsafe do caminho
  do PDF), `nome`, `numero`, `classificacao`, `categoria`, `pdf`, `group_id`,
  `short_id`. **4.633 linhas.** Os três `louvores-manifest.json` no disco têm
  4.609/4.627/4.629 — são fotos velhas; **a fonte é o D1**.
- `categoria` (5): Partitura 1.656 · Cifra nível I 1.036 · Cifra nível II
  1.033 · Cifra 654 · Gestos em Gravura 254.
- `group_id` é a identidade **de louvor**: `NNN:slug` (3.753 entradas) ou
  `avulso:slug` (880). **1.897 grupos.** Foi unificado à mão pelo dono em
  `plpcg-admin/scripts/merge-group-ids.py` — é testemunha forte.
- PDFs: 4.620 dos 4.633 `pdf_id` resolvem para arquivo local em
  `dev/plpcjf/assets/`; 13 (prefixo `assets/`, entradas recentes) só existem
  no R2 `pls-louvores` e se baixam de `https://plpcg.com/assets/<caminho>`.
- **2.709 das 4.633 entradas compartilham o PDF com outra entrada.** A página
  da coletânea que contém os louvores 31–34 é o mesmo arquivo nas quatro
  entradas de "Cifra I"; partituras que atravessam página (737/738) idem. O
  coldigom copiou a mesma página para cada louvor (1.890 grupos de hash
  repetido lá). **Hash sozinho nunca decide; decide hash ∩ louvor.**
- `classificacao` não bate com a pasta física: as cifras de "Coletânea
  Adultos" vivem em `Louvores Coletânea de Partituras/NNN - Nome/Cifra I.pdf`.

### 2.2 O coldigom

- 1.690 louvores · 21.223 materiais (pdf 11.283, mp3 6.662, chord 2.271,
  gestures 466, youtube 410, …). Nenhuma coluna de hash, origem ou `pdf_id`.
- O caminho original da coletânea vive no `csvmap`
  (`assets2/files_classification.csv`, 17.810 materiais com id) no formato
  `Coletânea /NNN - Nome/Cifra I.pdf` — **o mesmo padrão do `pdf_id`
  decodificado**. `file_path_legacy` cobre só 9.991 materiais e não tem a
  coletânea.
- `storage/assets/praises/<praise_id>/<material_id>.pdf` é o espelho local
  pré-R2: 11.110 PDFs, 11.085 com id de material vivo. Serve para hash barato;
  a verdade é o R2 `coldigom-assets` (`storage/<r2_key>`).
- O mapa categoria→kind já foi fixado pela ingestão original:

  | PLPCG `categoria` | kind do coldigom (família aceita) |
  |---|---|
  | Partitura | `Sheet Music` (coletânea, 776/777) · `Choir` / `Score` (avulsos) |
  | Cifra nível I | `Chord Chart I` (1.034/1.034) |
  | Cifra nível II | `Chord Chart II` (1.031/1.031) |
  | Gestos em Gravura | `CIAs Gestures` (254/254) |
  | Cifra | `Chord Chart` (família: qualquer `Chord Chart*`) |

- Tags por `classificacao`: Coletânea Adultos → `Coletânea` (sem `CIAs`/`PES`);
  Coletânea CIAs → `Coletânea`+`CIAs`; PES → `PES`; PES CIAs → `PES`+`CIAs`;
  Avulsos Diversos → `Avulsos` (+`Diversos`/`Migrados`) ou `GLTM`. A tag é
  desempate, não chave: o arranjo PES do hino 586 está no coldigom só como
  `Coletânea`.

### 2.3 O spike de cruzamento (throwaway, 2026-09-15)

Um script de ~150 linhas cruzou as 4.633 entradas pelas camadas do §5 e mediu:

| categoria | alta | média | faltante | ambíguo | sem louvor | total |
|---|---|---|---|---|---|---|
| Partitura | 1316 | 153 | 7 | 154 | 26 | 1656 |
| Cifra nível I | 1031 | 3 | 1 | 0 | 1 | 1036 |
| Cifra nível II | 1029 | 3 | 0 | 0 | 1 | 1033 |
| Cifra | 21 | 116 | 90 | 109 | 318 | 654 |
| Gestos em Gravura | 252 | 1 | 0 | 0 | 1 | 254 |
| **total** | **3649 (79%)** | 276 | 98 | 263 | 347 | 4633 |

Por louvor (1.897 grupos): 1.029 com tudo em alta · 300 sem ambiguidade ·
230 precisam de revisão · **338 não existem no coldigom**.

Fatos que o spike fixou:

- 3.299 entradas têm **as três camadas concordando** (número + hash +
  caminho). A coletânea está resolvida; o resíduo é Avulsos.
- **338 louvores só no PLPCG, não os ~100 estimados.** Quase todos são cifras
  avulsas em `Adicionados/` (nov/2025 em diante). Os nomes mais próximos no
  coldigom são louvores diferentes; uns 40 são variantes de título
  (`a-ti-que-habitas` ↔ `a-ti-que-habitas-entre-os-querubins`) e caem em
  média pela regra de continência.
- **73 grupos do PLPCG apontam para 2 praises do coldigom — e está certo.** O
  PLPCG agrupa a partitura da coletânea e o arranjo PES do mesmo hino; o
  coldigom mantém dois praises (`Clamo a ti [003]` Coletânea e `Clamo a ti
  [003]` Coletânea+PES). O cruzamento é por entrada, então isso não atrapalha.
- O ambíguo de Partitura é quase todo avulso onde o coldigom tem `Grade` e
  `Coro` e o PDF do PLPCG não é idêntico a nenhum. Só um humano olhando decide.
- O cruzamento denuncia duplicatas do coldigom (`Regozijai - vos` ×
  `Regozijai-vos` no 527; duas grafias no 566). Vão para a Fase 7 do
  validate-acervo, não para este spec.

## 3. Decisões fixadas pelo dono

| # | Decisão |
|---|---|
| D1 | **Protocolo em camadas**: moldura por louvor, evidências em cascata com faixas de confiança, crosswalk persistido no D1. Sem comparação por conteúdo/OCR (a "opção 5" do estudo). |
| D2 | **Resíduo mínimo, revisão humana barata.** Ele prefere revisar à mão um resíduo pequeno a gastar tokens; a régua é taxa de acerto alta na faixa alta. |
| D3 | **Site local de revisão**, fora do coldigom web. Decisões gravadas em `scripts/validate-acervo/gabaritos/plpcg_crosswalk/` (git). |
| D4 | **Os 338 louvores exclusivos são criados automaticamente** (praise + material, `is_reviewed = 0`, com undo). Revisão posterior no coldigom, no ritmo dele. |
| D5 | **Grupo do PLPCG com coletânea + arranjo PES continua sendo dois praises.** Fusão, se um dia, é Fase 7. |
| D6 | **Destino no mesmo spec, fase final**: tabela `plpcg_crosswalk` no D1, endpoint de resolução, manifest gerado pelo coldigom. |
| D7 | **Ele vai apontar padrões de erro e pedir ajuste de regra.** O ciclo detector → site → ajuste → re-rodada é parte do desenho, não exceção. |
| D8 | *(17/09)* **O texto da decisão manda; a marca ✓/✗ não.** Na rodada 1 ele usou ✓/✗ como "onde eu estava". O site passou a ter botões com o vocabulário dele (§6). |
| D9 | *(17/09)* **Adicionar é o padrão.** Uma partitura/cifra do PLPCG que difere da do coldigom é uma variante (arranjo) que ele não quer perder: "é mais fácil remover no coldigom do que voltar no PLPCG desligado". "Não levar" / "manter o do coldigom" = zero upload. |
| D10 | *(17/09)* **`Partitura` do PLPCG é `Choir`**, não `Sheet Music` (77 de 84 vezes que ele nomeou o kind). `Cifra` é `Chord Chart`; nível I/II preservado. |
| D11 | *(17/09)* **Nada disso entra no coldigom (`api/`, `web/`).** Decisões, migração e o `apply` vivem só em `scripts/validate-acervo/`. O coldigom só recebe o resultado: praises, materiais, remoções, `plpcg_crosswalk`. |

## 4. Arquitetura

Tudo vive em `scripts/validate-acervo/`, reaproveitando o arnês que já existe
(snapshot, findings, apply/undo, gabaritos). Nada de novo no coldigom web.

```
D1 plpcg-catalog ──wrangler export──┐
dev/plpcjf/assets (PDFs) ──sha256───┤
plpcg.com/assets (13 só no R2) ─────┤
                                    ▼
                     detectors/plpcg_crosswalk.py
                     (camadas §5; lê out/snapshot.sqlite + csvmap + hashes)
                                    │
                                    ▼
                     out/plpcg_crosswalk/findings.jsonl  (+ candidatos por entrada)
                                    │
             ┌──────────────────────┼──────────────────────┐
             ▼                      ▼                      ▼
        faixa alta            média / ambíguo         sem louvor
             │                      │                      │
             │            site local (§6)                  │
             │            gabaritos/plpcg_crosswalk/       │
             │            decisoes.jsonl                   │
             │                      │                      │
             └──────────► core/apply.py --execute ◄────────┘
                          link_plpcg · import_plpcg_material · create_praise_plpcg
                          (D1 coldigom + R2 coldigom-assets, log com undo)
                                    │
                                    ▼
                     D1: plpcg_crosswalk · praises · praise_materials
                                    │
                                    ▼
                     GET /api/plpcg/resolve/:short_id · GET /api/plpcg/manifest
                     coldigui sai do modo dual · plpcjf/plpcg-admin congelam
```

Componentes, cada um com uma responsabilidade:

| unidade | faz | depende de |
|---|---|---|
| `core/plpcg.py` | exporta o D1 do PLPCG para `out/plpcg/plpcg.sqlite`; decodifica `pdf_id`; localiza/baixa o PDF; calcula e cacheia sha256 dos dois lados (`out/hashes.sqlite`) | wrangler (cwd `dev/plpcg-admin/worker`), disco, `plpcg.com` |
| `detectors/plpcg_crosswalk.py` | as camadas do §5; emite um finding por entrada e um por grupo sem louvor, com lista de candidatos | snapshot, csvmap, `core/plpcg.py` |
| `revisao/` (servidor + uma página) | revisão humana do resíduo; grava decisões | findings, PDFs locais, `plpcg.com`, coldigom web (link) |
| `core/apply.py` (três ações novas) | escreve no D1 e no R2, simula por padrão, undo por `run_id` | wrangler, S3 do R2 |
| `api/migrations/019_plpcg_crosswalk.sql` + rotas | tabela e endpoints de resolução/manifest | D1 |

## 5. O cruzamento por camadas

Por entrada do PLPCG, nesta ordem. Cada camada nomeia sua testemunha na
evidência.

**Camada L — louvor.** Candidatos do coldigom para o grupo:

1. `NNN:` → todos os praises com `int(number) == NNN`, qualquer tag;
2. se mais de um, fica quem tem `slug(name) == slug` do grupo;
3. se ainda mais de um, fica quem tem as tags compatíveis com `classificacao`;
4. `avulso:` (ou número sem candidato) → praises com slug igual; depois
   continência (`a-b` é prefixo de `a-b-c`, ≥ 10 chars); depois similaridade
   ≥ 0,8. Tudo que veio por nome aproximado é marcado `nome~` e **nunca chega
   a alta sozinho**.

**Camada H — hash.** sha256 do PDF do PLPCG ∈ sha256 dos PDFs do coldigom
(`storage/` local; os 13 sem arquivo local baixam de plpcg.com). Devolve um
*conjunto* de materiais (páginas compartilhadas).

**Camada P — caminho.** `pdf_id` decodificado transformado para a forma do
`csvmap`: prefixo mapeado (`ColAdultos`/`Louvores Coletânea de Partituras` →
`Coletânea `; `ColCIAs`/`Louvores Coletânea CIAs` → `Coletânea CIAs`;
`Avulsos`/`Adicionados` → qualquer prefixo avulso), número da pasta ou nome
normalizado, basename normalizado (`ColAdultos/NNN.pdf` ≡ `…/Partitura.pdf`).

**Corroboração.** Materiais tipo `pdf` dos praises candidatos que estão em H
ou em P. Um só → ele escolhe o material **e** o louvor. O kind do coldigom é
registrado; divergir da família esperada vira nota, não rebaixa (o hash prova
que é o mesmo arquivo — a classificação é assunto da Fase 2).

### 5.1 Faixas — coerente com o §5.1 do spec de validação

| faixa | condição | destino |
|---|---|---|
| **alta** | louvor por número/slug exato **e** exatamente um material corroborado por H ou P | `link_plpcg` aplica direto |
| **média** | louvor único, um só material `pdf` da família, sem corroboração; ou louvor por `nome~` com corroboração; ou só H aponta para um único louvor | site |
| **faltante** | louvor único (exato), nenhum material da família | `import_plpcg_material` aplica direto (D4) |
| **ambíguo** | mais de um louvor ou mais de um material sem desempate | site |
| **sem louvor** | nenhum candidato em L, nada em H | `create_praise_plpcg` + `import_plpcg_material` aplicam direto (D4); o finding leva o nome mais parecido como aviso |

A alta exige duas testemunhas independentes (identidade do louvor + identidade
do arquivo), como manda a regra única.

### 5.2 O finding

Usa o contrato de `core/findings.py` com `target_type = "plpcg"`,
`target_id = pdf_id` (ou `group_id` para `create_praise_plpcg`). A evidência
carrega `path`, `sha256`, `evidencias` (`num`, `slug`, `classe`, `nome~`,
`hash`, `path`, `kind-unico`, `hash-so`), `praise_id`, `material_id`,
`kind_coldigom`, `nota` e **`candidatos`**: até 5 `(praise_id, material_id?,
score, por_que)` — é o que o site mostra. `finding_id` é determinístico por
`pdf_id`, então re-rodar não duplica.

### 5.3 Portão de promoção

Como no §5.2 do spec de validação, com uma diferença: `link_plpcg` não é
destrutivo (é uma linha nova numa tabela nova), então o gabarito cego da alta
pode ser menor. Regra: **30 entradas sorteadas da alta, estratificadas por
categoria, rotuladas às cegas no site (modo gabarito: mostra o PDF do PLPCG e
os materiais do louvor, esconde a proposta)**. Promove com ≥ 98 % e zero erro
de louvor. Média/ambíguo não têm portão: o site é o veredito.

Para D4 (criação automática): antes do `--execute`, o site lista os 338 com o
nome mais parecido ao lado; o dono passa o olho, não clica um a um. Um
`ignorar`/`é este` pontual retira o item da criação.

## 6. O site local de revisão

`python3 -m revisao.serve` sobe `http://localhost:8765` com `http.server` e uma
página estática (HTML + JS sem build, sem framework). Nada disso entra no
coldigom web nem na catraca de cobertura.

**Lista** (esquerda): entradas filtráveis por faixa, categoria, classificação,
evidência e **estado** (pendentes · decididas · todas); **agrupadas por louvor
do PLPCG**, para revisar um hino de cada vez. Contadores por faixa no topo.
Decididas somem por padrão. Modos extras: **Louvores novos** (os grupos só
do PLPCG), **Revisão 2** (linhas com `tipo: null` + `duvida`, vindas da
migração ou do chat) e **Revisão 3** (decisão `criar` cujo nome é igual ou
parecido — Jaccard das palavras ≥ 0,6 — ao de um praise do coldigom que o
detector não mostrou; sai da lista quando ele confirma `criar` de novo ou
troca por `adicionar` no homônimo).

**Painel** (direita), por entrada: o PDF do PLPCG (iframe local; fallback
`plpcg.com/assets/…`); os candidatos (§5.2) e os homônimos, cada um com o PDF
do coldigom (achado por `material_id` no espelho `storage/`; fallback link
para o coldigom web), nome, número, tags, kind e *por que*; e a barra de
decisão, fixa no rodapé, com os **botões no vocabulário do dono** (D8):

| tipo | significa | o `apply` (§7) faz |
|---|---|---|
| `link` ("Já existe") | o arquivo já está no coldigom (hash idêntico) | `link_plpcg` |
| `adicionar` | material novo no praise escolhido (o padrão, D9) | `import_plpcg_material` |
| `substituir` | importa e tira o material do coldigom que estava errado | `replace_plpcg_material` |
| `criar` | praise novo com este material | `create_praise_plpcg` |
| `nao_levar` | zero upload ("não precisa levar", "manter o do coldigom") | nada; a `pdf_id` fica no `apply_log` como decidida-sem-escrita |
| `descartar` | o PDF é lixo (em branco, duplicado) | idem |

Mais: `kind` (pré-selecionado por D10, editável entre os `material_kinds` do
snapshot), `nome` (para criar, editável), `junto com <short_id>` (o material
vai para o praise que aquela outra entrada usa ou cria — é como ele junta
Cifra + Partitura do mesmo louvor que o detector separou), motivo em texto
livre, **Desfazer** (volta para "sem decisão"), teclas `a`/`c`/`n`.

**Persistência**: `POST /decide` faz append em
`gabaritos/plpcg_crosswalk/decisoes.jsonl` (`pdf_id` ou `group_id`, `short_id`,
`tipo`, `praise_id`, `material_id`, `kind`, `junto_com` (pdf_id), `nome`,
`tags`, `motivo`, `duvida`, `proposta`, `confirma`, `origem`, `quando`).
Append-only, a última linha por chave vale. É gabarito humano: entra no git,
nunca fica só em `out/`. Validação por tipo em `revisao/decisoes.py`
(`adicionar` exige praise ou `junto_com`; `substituir`/`link` exigem praise e
material; `criar` exige nome; kind tem que existir no snapshot).

**Rodada 1 (15–17/09, o que aconteceu):** o dono anotou 1040 entradas com
marca + texto livre no `localStorage`; `revisao.migrar_anotacoes` converteu
pelo texto (D8) em decisões `origem: rodada1-texto`, com 57 dúvidas; ele
fechou Revisão 2 (63 cliques) e Revisão 3 (94 cliques). Contra essas 1240
decisões o detector teve: alvo proposto aceito em 179/198 média, 104/107
ambíguo, 91/91 faltante, 70/70 alta; 319/326 "sem louvor" confirmados como
criar; 50 casos em que ele propôs praise e o dono criou outro (colisões de
`[num]` e `nome~`); 7 praises que só a busca de homônimos achou. **Não houve
rodada 2 do detector**: com tudo decidido por `pdf_id`, ajustar regra só
mudaria a apresentação. D7 fica registrado como lição para o próximo
detector (sufixo "(Coro Masculino)/(Misto)", `[num]` sozinho é fraco,
homônimos antes de criar), não como re-rodada.

**Modo gabarito** (`?cego=1`) e `core.gold` desta migração não foram feitos:
a medição acima, contra decisões reais, cumpriu o papel do §5.3.

## 7. Escrita: as ações do `apply` (Fase C)

Entrada: `decisoes.jsonl` (última linha por `pdf_id`) + `findings.jsonl` da
rodada 1 (hash, path, kind_esperado) + snapshot fresco. Regras de leitura:

- **alta sem decisão = `link`** (3588 entradas): hash idêntico num praise
  casado por número/nome; o dono amostrou 70 e confirmou. Não geram linha no
  `decisoes.jsonl` (gabarito humano fica humano); o `apply_log` registra
  `decidido_por: detector`.
- `nao_levar` / `descartar`: nenhuma escrita; o `apply_log` registra a
  `pdf_id` como decidida-sem-escrita, para o §12 fechar em 100 %.
- `junto_com`: resolvido em cadeia até uma entrada com `praise_id` ou
  `criar`; ciclo ou ponta solta = recusa.
- `criar` repetido para o mesmo nome normalizado (ex. Cifra e Partitura de
  "A palavra de poder") = **um** praise com todos os materiais. Nome = campo
  `nome` da decisão; número só se grupo numerado de coletânea; tags pelo
  mapa `TAGS_POR_CLASSE`; `is_reviewed = 0` (D4).
- kind = campo `kind` da decisão (D10 já veio pré-selecionado no site).

Todas simulam por padrão, geram `.sql` em `out/sql/<run_id>/`, gravam no
`apply_log.jsonl` com o estado anterior, e são desfeitas por `--undo <run_id>`.

| ação | escreve | undo |
|---|---|---|
| `link_plpcg` | `INSERT INTO plpcg_crosswalk (pdf_id, short_id, group_id, praise_material_id, praise_id, evidencia, confianca, decidido_por, run_id)` | `DELETE` pela `pdf_id` |
| `import_plpcg_material` | upload S3 para `storage/assets/praises/<praise_id>/<material_id>.pdf` (chave nova, uuid4); `INSERT INTO praise_materials (type='pdf', material_kind=kind da decisão, is_reviewed=0)`; depois `link_plpcg` | `DELETE` da linha + `DeleteObject` no R2 (a chave fica no log) |
| `replace_plpcg_material` | `import_plpcg_material` + `DELETE FROM praise_materials WHERE id = <material_id da decisão>` (o objeto R2 antigo **fica**: órfão é inofensivo e reversível) | re-`INSERT` da linha antiga (estado anterior no log) + undo do import |
| `create_praise_plpcg` | `INSERT INTO praises (name, number)` + `praise_tags`; depois `import_plpcg_material` para cada entrada que cria ou aponta (`junto_com`) para ele | `DELETE` em cascata (materiais, tags, praise), R2 idem |

Pré-condições (recusa em vez de escrever): `praise_id`/`material_id` ainda
existem no D1 remoto; `pdf_id` ainda não está em `plpcg_crosswalk`; para
importar, o hash do PDF local confere com o registrado no finding; para criar,
nenhum praise com o mesmo slug e mesma tag-base apareceu desde o snapshot
(refazer `core.snapshot` antes de aplicar, como manda o README).

Credenciais: R2 via `wrangler r2 object put|delete coldigom-assets/storage/…
--remote`, mesma autenticação do D1; nenhuma credencial é lida na simulação.

Pendência anotada para a Fase C: o material `Chord Chart I/II` de "Tu que
estás assentado" (PLPCG 506) está arquivado dentro de "O Sol Escurecerá 507"
no coldigom (foi o `hash-so`); o dono quer o 506 como praise novo, e aquele
material do 507 é candidato a limpeza depois.

## 8. Destino

### 8.1 Tabela `plpcg_crosswalk` (migração 019)

```sql
CREATE TABLE plpcg_crosswalk (
  pdf_id            TEXT PRIMARY KEY,
  short_id          TEXT NOT NULL,
  group_id          TEXT NOT NULL,
  praise_id         TEXT NOT NULL,
  praise_material_id TEXT NOT NULL,
  evidencia         TEXT NOT NULL,   -- "num+slug+hash+path" | "site:é este" …
  confianca         TEXT NOT NULL,   -- alta | media | humano
  decidido_por      TEXT NOT NULL,   -- detector | jairo
  run_id            TEXT NOT NULL,
  created_at        TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX idx_plpcg_crosswalk_short ON plpcg_crosswalk(short_id);
CREATE INDEX idx_plpcg_crosswalk_praise ON plpcg_crosswalk(praise_id);
```

Sem FK (padrão da casa); a integridade é do `apply`. Um material do coldigom
pode ter várias `pdf_id` (duplicatas internas do PLPCG — 56 casos medidos).

### 8.2 Endpoints *(Fase D, 17/09)*

Três rotas públicas em `api/src/routes/plpcg.ts` (sem sessão, como
`/api/plpcg/praises`; o CORS já cobre `*plpcg.com` e `plpcjf.org`):

- `GET /api/plpcg/manifest` → **array JSON no formato do
  `louvores-manifest.json`**, uma entrada por linha de `plpcg_crosswalk`
  (JOIN interno com `praise_materials` e `praises`: material apagado no app
  some do manifest em vez de apontar 404):

  | chave | de onde vem |
  |---|---|
  | `pdfId`, `groupId`, `shortId` | os do PLPCG (`plpcg_crosswalk`) — chaves de cache e `?s=` sobrevivem |
  | `nome`, `numero` | `praises.name`, `praises.number` (`''` sem número) |
  | `classificacao` | rótulos das tags do praise (`pai · filha`, como no catálogo), separados por `, ` |
  | `categoria` | as cinco do PLPCG a partir do kind (D10 ao contrário): `Chord Chart` → `Cifra`, `Chord Chart I/II` → `Cifra nível I/II`, `CIAs Gestures` → `Gestos em Gravura`, **qualquer outro** → `Partitura` |
  | `pdf` | URL absoluta na origem da API: `<origem>/<r2_key>` (`assets/praises/<praise_id>/<material_id>.pdf`) |
  | `praiseId`, `materialId` | extras, para o cliente casar com `/api/plpcg/catalog` sem decodificar nada |

  `ETag: "<sha256 do corpo>"`, `Cache-Control: public, max-age=300`;
  `If-None-Match` igual → `304`. Ordem: `praises.number, praises.name, pdf_id`.
- `GET /api/plpcg/manifest/checksum` → o mesmo hex em `text/plain`
  (`204` com `If-None-Match` igual) — o contrato do `/api/catalog/checksum`
  do Worker `plpcg-catalog`, para o coldigui trocar de fonte mudando só a
  URL base.
- `GET /api/plpcg/resolve/:shortId` → `200 {pdf_id, praise_id, material_id,
  url}`; `?redirect=1` → `302 Location: <url>`; o id é normalizado (trim,
  minúsculas) e dá `400` fora de `^[0-9a-f]{1,16}$`; `404` sem linha no
  crosswalk ou material apagado. É o que faz `plpcg.com/?s=…` continuar vivo.
- `POST /api/plpcg/crosswalk` → exatamente uma lista de 1 a 500:
  `{"pdfIds": [string, …]}` para IDs longos guardados pelo app ou
  `{"shortIds": [string, …]}` para o `?s=` do site v1. Repetidos saem e a
  resposta é `200 {"items": {"<id de entrada>": {praiseId, materialId, url}}}`.
  Desconhecidos e materiais apagados ficam de fora. `praiseId` é o dono
  **atual** do material e `url` sai do `r2_key` real (acerta fundidos e
  movidos). `400` fora do contrato; `Cache-Control: no-store`. É o mesmo
  crosswalk usado para normalizar IDs guardados e importar listas v1.

**`praises.short_id` (migração 023, 23/09 — spec coldigui `2026-09-23-fim-fonte-plpcg` §7.1).** Id curto do
*louvor* (não do material, como o `shortId` do manifest): hex minúsculo `printf('%03x', n)`, único, imutável,
nunca reutilizado, atribuído por gatilho em todo INSERT de `praises`. Sai como `shortId` em cada praise de
`/api/plpcg/catalog` (omitido se nulo) e como `short_id` em `GET /api/praises/:id` e nos itens de
`/api/plpcg/praises`.

O que **não** está no manifest: as `pdf_id` decididas como `nao_levar`/
`descartar` (198) e as pendentes de Revisão 2 — por decisão do dono não
existem no coldigom. Os materiais do coldigom sem crosswalk continuam vindo
só por `/api/plpcg/catalog`.

### 8.3 Desligamento (fora deste repo, mas é o critério de pronto)

1. coldigui: `manifestUrl` → `coldigom-api/api/plpcg/manifest`; modo dual
   desligado; short links via `resolve`.
2. plpcjf: idem, ou congelado.
3. plpcg-admin: publicação de manifest desativada; D1 `plpcg-catalog` vira
   somente leitura (última exportação guardada por `python3 -m core.plpcg --guardar-final` em
   `gabaritos/plpcg_crosswalk/plpcg_catalog_final.sql`, com data e checksum
   no cabeçalho — rodar de novo no dia do congelamento).

## 9. Fases e portões

| fase | entrega | portão |
|---|---|---|
| **A — arnês** | `core/plpcg.py`, `detectors/plpcg_crosswalk.py` com testes de fixture (uma entrada por faixa, páginas compartilhadas, grupo com 2 praises, `nome~`), `findings.jsonl` da rodada 1, migração 019 aplicada | tabela do §2.3 reproduzida (± ajustes de regra) |
| **B — site + gabarito** *(feita 17/09)* | `revisao/` com botões (§6), `decisoes.jsonl` com 1240 decisões, Revisão 2 e 3 fechadas; a medição contra decisões reais substituiu o gabarito cego | 1040/1045 entradas não-alta decididas (5 em Revisão 2) |
| **C — aplicação** | `apply` com as quatro ações do §7 lendo `decisoes.jsonl`; `--execute` dos `link` (alta), depois `adicionar`/`substituir`, depois `criar` | `plpcg_crosswalk` cobre 100 % das `pdf_id`; undo testado numa corrida real e desfeita |
| **D — destino** *(API feita 17/09)* | `GET /api/plpcg/manifest`, `/manifest/checksum`, `/resolve/:shortId` (§8.2); `schema.sql` com a 019; exportação final via `--guardar-final` | coldigui apontado e em modo único por uma semana sem "não encontrado" (fora deste repo, §8.3) |

Dentro de C a ordem é: primeiro `link_plpcg` (não destrutivo: alta + `link`
do site) → snapshot novo → `import_plpcg_material` / `replace` dos
`adicionar`/`substituir` → `create_praise_plpcg` dos `criar` (com os
`junto_com` que apontam para eles) → snapshot novo. Cada `--execute` é um `run_id` e um
registro em `gabaritos/plpcg_crosswalk/execucao/` (a regra que ficou da
Fase 1: `out/` é git-ignored e já morreu com um worktree; nada fica só lá).

## 10. Riscos

| risco | mitigação |
|---|---|
| `storage/` local ≠ R2 (materiais nascidos depois, arquivo trocado no web) | hash local é só testemunha; o `apply` confere existência no D1 remoto; materiais sem arquivo local aparecem no site com link para o coldigom web |
| Página compartilhada casa com o vizinho | corroboração só conta dentro do louvor escolhido por número/slug; o gabarito cego mede exatamente isso |
| Criar praise duplicado nos 338 | finding leva o nome mais parecido; lista de pré-visualização antes do `--execute`; undo por `run_id`; duplicata que escapar é caso da Fase 7 |
| O D1 do PLPCG muda durante o trabalho (`short_id_next`, `checksum` em `catalog_meta`) | `core/plpcg.py` registra o `checksum`; re-rodar o detector lista só as `pdf_id` novas |
| `wrangler d1 execute --remote` falha transitoriamente | chunks de 300 statements e log retomável, como já é |
| Apontar o coldigui e descobrir kind/nome errado em produção | o site permite anotar kind/tag junto da decisão; `is_reviewed = 0` em tudo que foi importado |

## 11. Fora de escopo

- Fusão de praises coletânea × arranjo PES (D5) e as duplicatas do coldigom
  que o cruzamento revelou (Fase 7).
- Reclassificar kinds existentes do coldigom (Fase 2), mesmo quando o hash
  mostra `Choir` onde o PLPCG diz `Partitura`.
- Comparação por conteúdo/OCR (D1).
- Mudanças no coldigui e no plpcjf (repos próprios) — este spec entrega a API;
  a troca de fonte é uma tarefa lá, citada no §8.3 como critério de pronto.
- Migrar listas/favoritos de usuários do PLPCG.

## 12. Como se sabe que acabou

- `SELECT COUNT(*) FROM plpcg_crosswalk` = número de linhas em `louvores` do
  PLPCG na exportação final, e toda `praise_material_id` existe.
- Zero entradas em `decisoes.jsonl` sem aplicação correspondente no
  `apply_log`.
- `GET /api/plpcg/manifest` devolve uma entrada por linha de `plpcg_crosswalk`
  (= `louvores` do PLPCG menos as `pdf_id` decididas como não levar) e o
  coldigui roda em modo único.
- `gabaritos/plpcg_crosswalk/` tem: exportação final do PLPCG, decisões, gabarito
  cego com métrica, `execucao/` de cada `run_id`.

## 13. Como este spec vira plano

Um plano por fase (A → D), cada um executável em sessão própria com
`superpowers:executing-plans`. A fase A começa com o detector reproduzindo os
números do §2.3; a B só abre depois que o dono viu o site com dados reais e
apontou a primeira leva de padrões (D7).
