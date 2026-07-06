# Provas AI / PDF para CSV — instruções para o Copilot

Este repositório já tem um agente (Codex, app desktop) trabalhando num plano faseado de melhorias. Leia isto antes de qualquer tarefa para não duplicar trabalho nem quebrar o que já está pronto.

## O que é o projeto

Automação fullstack que transforma PDFs de provas em CSV pronto para importar no banco de questões da plataforma DUDAFARAGE, com revisão humana obrigatória antes de publicar imagens (Cloudinary) e salvar o CSV final.

Fluxo: upload de PDF → `project/src/server.ts` (`/api/pdf-jobs`) → `project/src/pdfExtractor.ts` chama o pipeline Python → `src/provas_ai/cli.py` → `parser.py` extrai questões/alternativas/imagens → estado `review` → `src/provas_ai/review.py` (bloqueios, composição de imagem) → aprovação manual → `/api/jobs/:id/publish` → Cloudinary + CSV final.

Detalhes de como rodar/testar: leia `.agents/skills/run-provas-ai/SKILL.md` (ou `.claude/skills/run-provas-ai/SKILL.md`, são iguais) antes de tentar subir o servidor ou rodar smoke test — já existe um driver pronto (`.claude/skills/run-provas-ai/driver.mjs`) que nunca publica de verdade.

## Divisão de trabalho (evitar dois agentes no mesmo arquivo)

- **Codex (app desktop)**: dono do item 6 (suíte de regressão automatizada). Não mexer em `cli.py`, `parser.py`, `review.py`, `server.ts`, `pdfExtractor.ts` nem em testes enquanto ele estiver ativo nisso.
- **VS Code/Copilot (você)**: dono do item 9 (aprendizado por banca → dataset + regra versionada com métrica de confiança) e da Fase 4 inteira (item 7 relatório final, item 8 fluxo discursivas, item 10 importação de gabarito). Comece pelo item 9.
- **Gemini/Colab**: reservado para a parte exploratória do item 9 — se for útil prototipar o classificador/regra de confiança por banca fora do pipeline antes de portar pro código de produção, usar o notebook do Colab para isso primeiro.

## Regra não-negociável: migração aditiva

Todo item deste plano é aditivo e versionado — nunca substitui o caminho antigo de uma vez. Antes de implementar qualquer item, descreva em texto: o que passa a escrever nos dois formatos, por quanto tempo convivem, e o critério de corte do caminho antigo. Isso vale mesmo que pareça mais rápido reescrever direto.

## Já está pronto (não refazer)

- **Fase 1**: `config/question.schema.json` e `config/review_statuses.json` viraram a fonte única versionada de estados (`schema_version`), incluindo `bloqueio_revisao` e `codigo_duplicado`. Jobs persistem em `saida/jobs.sqlite` via `project/src/jobStore.ts` (node:sqlite nativo, sem dependência nova). **Importante**: o runtime atual é **single-instance**; o `Map` em memória do servidor é a fonte viva dos jobs e o SQLite serve para hidratar reinícios locais, não para coordenar múltiplas instâncias.
- **Fase 2**: `parser.py` ganhou extração por bounding box + `layout_column` (resolve o bug histórico de duas colunas, caso de teste: Q13/Q14 da UNICAMP). `exporter.py` tem `mark_duplicate_question_codes()` — trava real na exportação, nunca deixa `codigo_questao` duplicado chegar no CSV. `app.js` tem o "modo conferência por página" com seletor de página e de questão-destino.
- **Feedback de cliente (C1/C2/C3)**: código duplicado vira `codigo_duplicado` crítico; `alternativas_imagem` no schema (alternativa que é gráfico, não texto); `review.py` tem `_compose_question_asset()` que funde múltiplos recortes de página em uma única imagem composta (`question_composite`) via `PIL.alpha_composite`, com rastreabilidade (`merged_into_question_composite`) nos assets originais.
- **Taxonomia real do admin**: a lista verificada de bancas e aplicações vem de `config/taxonomia_real/`, não de suposição. Bancas reais atuais: `ACAFE`, `Autoral`, `ENCCEJA`, `ENEM`, `FUVEST`, `Nivelamento`, `UERJ`, `UFJF-PISM`, `UFU`, `UNB_CEBRASPE_PAS`, `UNICAMP`, `VUNESP`. Não tratar `UNESP`, `PUC-SP`, `Mackenzie` ou `ITA` como bancas suportadas sem novo export do admin.

- **Fase 3 / Item 6**: suite automatizada criada com `pytest` no Python e `vitest` no Node, usando fixtures reais de `saida/ui_pdf/` e artefatos de regressao. A cobertura TS inclui `jobStore.ts`, criacao de job, edicao/aprovacao de questao, bloqueio por `codigo_duplicado`, timeout e cancelamento de subprocesso Python.
- **Fase 3 / Item 9 (seed v1)**: `config/banca_patterns_v1.json` e `src/provas_ai/banca_rules_engine_v1.py` existem como caminho **aditivo/advisory**, seedados com `UNICAMP`, `FUVEST` e `UERJ`, mantendo dual-read com `config/banca_patterns/*.json` via `banca_patterns.py`. Ainda **nao** integrados em `parser.py`/`exporter.py`.

## Ainda falta (é aqui que entra ajuda)

**Fase 3**
- Item 9 — o "aprendizado por banca" hoje é memória auxiliar (padrões visuais e ajustes de recorte salvos informalmente). Formalizar como dataset rotulado por banca + regra/modelo versionado, expondo uma métrica de confiança explícita.

**Fase 4**
- Item 7 — relatório final ("prontas", "bloqueadas", "imagens corrigidas", "faltando gabarito"): é agregação de dados que o pipeline já produz, não é cálculo novo.
- Item 8 — fluxo separado para questões discursivas (não forçar no CSV objetivo); o enum de status já deve prever esse tipo.
- Item 10 — importação de gabarito oficial (PDF/CSV): usar para **validar** o gabarito que a IA (Gemini/OpenAI) já preenche, nunca para substituir a revisão humana.

## Convenções

- Responda e documente em português.
- Stack: Node/Express + TypeScript (`project/`), pipeline Python (`src/provas_ai/`). Antes de refatorar backend/pipeline, rode `pnpm --dir project test` e `.\.venv\Scripts\python.exe -m pytest tests`.
- Antes de mexer em `parser.py`, `exporter.py`, `review.py`, `models.py`, `app.js` ou nos arquivos de `config/`, confira se o Codex (app desktop) não está com esses mesmos arquivos abertos/em edição — os dois agentes compartilham o mesmo repositório real em `D:\PDF CSV`.
