# Teste E2E - FUVEST 2026 Fase 1

Data local do teste: 2026-07-05  
PDF: `D:\PROVAS_BANCA_ANO\FUVEST_2026_FUVEST2026_FASE1_PROVA_V1.pdf`  
Comando executado:

```powershell
node .agents\skills\run-provas-ai\driver.mjs full "D:\PROVAS_BANCA_ANO\FUVEST_2026_FUVEST2026_FASE1_PROVA_V1.pdf" --start 1 --pages 5 --timeout 900 --require-multiple-choice
```

Antes da execucao, nao havia pasta correspondente a `FUVEST_2026_FUVEST2026_FASE1_PROVA_V1` em `saida/ui_pdf/`.

## Resultado

- Job id: `ae4530ae-0bb0-41ad-8a5d-584dbca7fb0b`
- Status final: `review`
- Progresso final: `92%`
- Driver: exit code `0`
- Tempo do job pelos logs: ~75 s (`2026-07-05 21:36:15` a `21:37:30`, horario Bahia; logs UTC `2026-07-06T00:36:15Z` a `00:37:30Z`)
- Tempo wall-clock do comando: ~82,4 s
- Run dir: `D:\PDF CSV\saida\ui_pdf\FUVEST_2026_FUVEST2026_FASE1_PROVA_V1_1783298175131_2f607bb5`

O fluxo parou em `review`, como esperado. O driver nao chamou `/api/jobs/:id/publish`, nao publicou imagens no Cloudinary e nao salvou CSV final na pasta de CSV cru.

## Extracao

- Document AI processou 5 paginas.
- Document AI retornou 18.075 caracteres e 14 questoes parseadas.
- Antes do enriquecimento, 8 questoes foram aceitas para CSV objetivo.
- 6 questoes/blocos ficaram fora do template A-D; 1 delas foi mantida na revisao manual.
- Conjunto final revisavel/enriquecido: 9 questoes.
- Linhas de revisao pre-export: 28.
- Pendencias de revisao: 28.
- Pendencias criticas: 2.

Contagem por `status_validacao` em `questions_enriched.jsonl`:

| status_validacao | quantidade |
|---|---:|
| `auto_valid` | 7 |
| `needs_review` | 1 |
| `bloqueio_revisao` | 1 |
| `codigo_duplicado` | 0 |

Questoes no conjunto final:

| codigo | pagina | status_validacao | resposta | observacao curta |
|---|---:|---|---|---|
| `FV2026-Q01` | 2 | `auto_valid` | A | texto-base aplicado; asset de pagina bloqueado |
| `FV2026-Q02` | 2 | `auto_valid` | B | texto-base aplicado; taxonomia corrigida por idioma espanhol |
| `FV2026-Q03` | 2 | `auto_valid` | C | asset de pagina bloqueado |
| `FV2026-Q04` | 3 | `bloqueio_revisao` | vazio | fora do template A-D / possivel discursiva ou incompleta |
| `FV2026-Q05` | 3 | `needs_review` | A | baixa confianca IA (`ia_confianca=0.25`) |
| `FV2026-Q06` | 4 | `auto_valid` | E | asset de pagina bloqueado |
| `FV2026-Q08` | 4 | `auto_valid` | C | asset de pagina bloqueado |
| `FV2026-Q09` | 5 | `auto_valid` | C | asset de pagina bloqueado |
| `FV2026-Q10` | 5 | `auto_valid` | D | asset de pagina bloqueado |

Observacao: a questao `FV2026-Q07` apareceu entre os rejeitados por estar fora do template A-D no recorte processado, e tambem houve falsos candidatos `FV2026-Q00`/`000` rejeitados.

## CSV

Confirmado: `questoes_para_banco.csv` tem cabecalho identico ao `project/template.csv`.

- Colunas do CSV gerado: 19.
- Colunas do template: 19.
- Separador: `;`.
- BOM tratado na comparacao.

## Logs e APIs

Fontes presentes nos logs do job:

| fonte | apareceu | erro/warn |
|---|---:|---|
| `system` | sim | nenhum |
| `python` | sim | nenhum |
| `documentai` | sim | nenhum |
| `google` / Gemini / Vision | sim | nenhum |
| `openai` | sim | nenhum |
| `cloudinary` | sim | nenhum |

Credenciais/status no inicio:

- Cloudinary: configurado (`split_vars`), mas sem publish; finalizou com `0 uploads, 0 falhas`.
- Document AI: configurado via ADC; processor `d140143be406d97c`, regiao `us`.
- Gemini: configurado; modelo `gemini-3.1-flash-lite`.
- OpenAI: configurado; modelo `gpt-5.4-nano`.
- Vision: configurado via API key.

Fora dos logs do job, o Node emitiu apenas o warning conhecido de `node:sqlite` experimental.

## Padrao FUVEST

O padrao `config/banca_patterns/fuvest.json` existia antes do teste. O pipeline reconheceu a banca como `FUVEST` nos 9 registros finais e o servidor registrou:

```text
Banca aprendida automaticamente - FUVEST; 5 insight(s) gerado(s)
```

Tambem ficou salvo em `bancaLearning` do job:

- `Aprendi 9 questao(oes) para FUVEST.`
- `Nao detectei imagem segura em questoes desta execucao.`
- `Detectei 8 texto(s)-base para preservar junto das questoes.`
- `19 imagem(ns) ficaram sem dono seguro e nao devem ser usadas por chute.`
- `O aprendizado e opcional: revisar a banca nao bloqueia salvar ou baixar o CSV.`

Nao apareceu log explicito de aplicacao de ajuste de corte aprendido (`Padrao de corte aprendido`). Portanto, o reconhecimento da banca foi confirmado; uso efetivo de regra de corte versionada nao ficou evidenciado pelos logs deste run.

Verificacao posterior do arquivo local: nesta workspace, `config/banca_patterns/fuvest.json` aparece com `LastWriteTime` em `05/07/2026 21:37:30` e `updatedAt` em `2026-07-06T00:37:30.071Z`, contendo insights/examples do job FUVEST 2026. Se outra copia/visao do arquivo ainda mostra `03/07`, essa divergencia nao foi reproduzida aqui; a evidencia local indica persistencia do aprendizado durante o run, sem edicao manual de codigo.

## Imagens e Layout

Resumo de layout:

- Total de assets no `layout_manifest`: 62.
- Por tipo:
  - `formula_text`: 39
  - `native_image`: 17
  - `layout_visual`: 1
  - `page_raster`: 5
- Assets considerados publicaveis/localmente rastreados no mapa de associacao: 57.
- Assets associados a questoes: 0.
- Assets ignorados como nao-questao: 38.
- Assets bloqueados sem dono seguro: 19.
- Questoes com asset de pagina bloqueado: 9.
- Questoes com `imagem_url`: 0.
- Questoes com `alternativas_imagem`: 0.
- Questoes com imagem composta: 0.

Campos de layout nas 9 questoes finais:

- `layout_column`: todas vieram como `-1`.
- `bbox`: 0 questoes com bbox preenchido.
- `page_width/page_height`: 0 questoes com dimensoes preenchidas.

## Investigacao e correcao posterior

Os dois problemas de produto observados acima foram confirmados em codigo e corrigidos de forma aditiva:

- Causa raiz 1: o parser de layout nao reconhecia marcadores FUVEST no formato `{01}` como inicio explicito de questao. Com isso, `_layout_question_chunks` nao criava regioes por questao para este PDF; `build_question_asset_map` ficava vazio e todos os assets terminavam como `sem dono seguro`.
- Causa raiz 2: no caminho com Document AI, as questoes primarias vinham de `parse_marked_text_questions`. Mesmo quando o fallback PyMuPDF encontrava bbox, coluna e assets, `_merge_fallback_questions` descartava o registro fallback quando a questao ja existia, sem copiar os metadados de layout para o registro final.

Correcao aplicada:

- `EXPLICIT_QUESTION_RE` agora reconhece marcadores entre chaves/colchetes, como `{01}`, sem aceitar numeros soltos de grafico como questao.
- `_merge_fallback_questions` agora copia metadados ausentes de layout/imagem do fallback para a questao primaria: `bbox`, `page_width`, `page_height`, `layout_column`, `imagem_url` e `alternativas_imagem`.

Verificacao local pos-correcao:

- `build_question_asset_map` passou a associar assets a questoes FUVEST nas paginas processadas.
- `parse_pdf_questions` passou a preencher bbox/coluna/imagem em questoes como Q04, Q05 e Q10.
- O merge Document AI + fallback preservou os 14 registros primarios e recuperou layout/imagem sem duplicar questoes.
- `normalize_question_images` conseguiu gerar composicao/normalizacao de imagens para questoes antes bloqueadas.
- Teste de regressao novo cobre FUVEST 2026 com `{01}` e heranca de layout/imagens do fallback; o teste antigo da UNICAMP Q13/Q14 continua protegendo ordem, bbox e colunas.

## Arquivos principais

- CSV: `D:\PDF CSV\saida\ui_pdf\FUVEST_2026_FUVEST2026_FASE1_PROVA_V1_1783298175131_2f607bb5\questoes_para_banco.csv`
- Auditoria: `D:\PDF CSV\saida\ui_pdf\FUVEST_2026_FUVEST2026_FASE1_PROVA_V1_1783298175131_2f607bb5\audit.json`
- Revisao: `D:\PDF CSV\saida\ui_pdf\FUVEST_2026_FUVEST2026_FASE1_PROVA_V1_1783298175131_2f607bb5\revisao_pre_export\manifesto_revisao.json`
- ZIP de revisao: `D:\PDF CSV\saida\ui_pdf\FUVEST_2026_FUVEST2026_FASE1_PROVA_V1_1783298175131_2f607bb5\revisao_pre_export.zip`
