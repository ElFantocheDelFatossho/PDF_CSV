# Provas AI — Resumo Executivo: Fase 3 Item 9 + Fase 4 Completa

**Data**: 2026-07-05  
**Responsável**: VS Code Copilot Agent  
**Status**: ✅ PLANEJAMENTO COMPLETO (pronto para aprovação & implementação)

---

## Visão Geral

Você pediu para:
1. ✅ Formalizar "aprendizado por banca" como dataset + modelo versionado + confiança explícita
2. ✅ Preparar Fase 4 completa: itens 7, 8, 10
3. ✅ Documentar plano de migração **aditivo** (nunca quebra) antes de cada item

**Entregáveis**:
- `docs/ITEM9_PLANO_MIGRACAO_APRENDIZADO_BANCA.md` — Item 9 detalhado
- `docs/FASE4_PLANOS_MIGRACAO_ITENS_7_8_10.md` — Itens 7, 8, 10 detalhados
- Este documento — resumo executivo + decisões

---

## Estado Atual (Pré-Item 9)

### Pronto (Fases 1-2)

- ✅ Schema versionado (`config/question.schema.json`, `review_statuses.json`)
- ✅ Parser com multi-coluna (`layout_column`)
- ✅ Detecção de duplicatas em export
- ✅ Composição de imagens (`question_composite`)
- ✅ Job persistence (`jobs.sqlite`)

### Faltando (Fase 3-4)

- ❌ Item 6: Testes automatizados (bloqueado, Codex cuida)
- ❌ Item 9: Formalização de "aprendizado por banca"
- ❌ Item 7: Relatório agregado
- ❌ Item 8: Fluxo para discursivas
- ❌ Item 10: Validação por gabarito oficial

---

## Item 9: Aprendizado por Banca — Resumo

### O Problema

Hoje, padrões visuais por banca (ENEM, UNICAMP, FUVEST, etc.) são:
- Memória informal
- Sem métrica de confiança
- Tudo vira `needs_review`, mesmo questões que deveriam ser `auto_valid`

### A Solução (Aditiva)

Criar:
1. **Dataset versionado** (`config/banca_patterns_v1.json`) com:
   - Padrões de layout por banca (coluna dupla? onde split?)
   - Taxa de imagens em alternativas
   - Formato de código esperado
   - Palavras-chave de risco de duplicata

2. **Engine de regras** (`src/provas_ai/banca_rules_engine_v1.py`) com:
   - `predict_layout()` → confidence 0-100
   - `predict_alternatives_image()` → confidence
   - `predict_duplicate_risk()` → confidence
   - `predict_status()` → status + confidence (advisory em v1)

3. **Integração non-breaking** em `parser.py`:
   - Campo novo: `banca_confidence_score` (0-100)
   - Campo novo: `banca_decision_log` (rationale)
   - **Não muda** `status_validacao` em v1 (apenas "conselho")

### Garantias

- ✅ Backward compat: campos novos são opcionais
- ✅ Não quebra jobs antigos
- ✅ Cada decisão rastreável em `audit_log`
- ✅ Passa de v1 (advisory) → v2 (vinculante) após atingir 95% acurácia

### Timeline

| Fase | O Quê | Semana |
|------|-------|--------|
| 1 | Setup + estrutura | 1-2 |
| 2 | Lógica core | 2-3 |
| 3 | Integração + testes | 3-4 |
| 4 | Validação + feedback | 4+ |

---

## Fase 4: Itens 7, 8, 10 — Resumo

### Item 7: Relatório Final Agregado

**O Quê**: Consolidar dados que o pipeline já produz:
- Distribuição de status (auto_valid, needs_review, blocked, etc.)
- Estatísticas de confiança (média, mediana, por banca)
- Bloqueios críticos (por quê)
- Status de imagens (uploaded, missing, corrected)

**Saída**: `final_report.json` com recomendação ("pronto", "com ressalvas", "bloqueia")

**Aditivo?** ✅ Sim, novo arquivo, não muda lógica core

**Timeline**: 1-2 semanas (começa quando Item 9 ≥ 50%)

---

### Item 8: Fluxo para Questões Discursivas

**O Quê**: Hoje força tudo pra CSV de 19 colunas (com alternativas obrigatórias). Questões discursivas quebram.

Solução: Fluxo paralelo:
- Detecta: é discursiva? (sem alternativas, tipo = dissertativa)
- Extrai: enunciado + imagens
- Exporta: `discursivas.jsonl` separado (sem forçar alternativas)
- Opcional: CSV ou Drive separado

**Saída**: `discursivas.jsonl` com campos: `codigo_questao, enunciado, criterios_avaliacao, imagem_url`

**Aditivo?** ✅ Sim, novo caminho de export, não quebra múltipla escolha

**Timeline**: 1-2 semanas (independente de Item 9, pode rodar paralelo)

---

### Item 10: Importação de Gabarito Oficial

**O Quê**: Usuário pode upload gabarito oficial (PDF/CSV) para validar (não substituir) respostas de Gemini.

Fluxo:
1. Upload: `gabarito_oficial.csv` ou `gabarito_oficial.pdf`
2. Parse: extrai respostas por questão
3. Comparação: "IA=A, gabarito=B?" → marca pra revisão
4. Histórico: salva mismatch em audit log (feedback futuro ao Gemini)

**Saída**: Campo novo `gabarito_match_status` em cada questão

**Aditivo?** ✅ Sim, gabarito é apenas entrada de validação

**Timeline**: 2-3 semanas (recomenda-se Item 8 ≥ 50% antes)

---

## Fluxo de Desbloqueio (Fase 3 → Fase 4)

```
HOJE (2026-07-05)
├── Item 9 (start)
│   ├── Semana 1-2: Setup + dataset
│   ├── Semana 2-3: Lógica core
│   ├── Semana 3-4: Integração (50% aqui, Item 7 pode começar)
│   └── Semana 4+: Validação + feedback
│
├── Item 7 (desbloqueado em Semana 3)
│   ├── Semana 3-4: Setup + agregação
│   ├── Semana 4-5: Export (50% aqui, Item 8 pode começar)
│   └── Semana 5-6: UI
│
├── Item 8 (desbloqueado em Semana 4)
│   ├── Semana 4-5: Schema + detection
│   ├── Semana 5-6: Extração (50% aqui, Item 10 pode começar)
│   └── Semana 6-7: Export
│
└── Item 10 (desbloqueado em Semana 6)
    ├── Semana 6-7: Parser gabarito
    ├── Semana 7-8: Matching
    ├── Semana 8-9: Integração CLI
    └── Semana 9-10: UI + feedback loop

Total: 10 semanas (mas com paralelismo real: 5-6 semanas wall-clock)
```

---

## Regras de Ouro (Não-Negociáveis)

### 1. Migração Aditiva

Cada item:
- [ ] Cria novos arquivos (nunca sobrescreve existentes)
- [ ] Adiciona campos opcionais ao schema (required=false)
- [ ] Não muda lógica core em v1 (apenas "conselho" ou "advisory")
- [ ] Mantém backward compat com jobs antigos

### 2. Documentação Antes de Implementar

- [ ] Plano de migração descrito (este documento)
- [ ] Estrutura de dados definida (JSON schemas)
- [ ] Critério de corte/sucesso definido
- [ ] Timeline e dependências claras

### 3. Sem Conflito com Codex

- ❌ Não mexer em: `cli.py`, `parser.py`, `review.py`, `server.ts`, `pdfExtractor.ts`
- ✅ Novo: `banca_rules_engine_v1.py`, `report_generator_v1.py`, `gabarito_parser.py`, `gabarito_validator.py`
- ✅ Estender (apenas heurística de detecção): métodos de tipo de questão em parser (sem quebrar core)

### 4. Rastreabilidade

Cada decisão do modelo:
- [ ] Registrada em `audit_log` ou `decision_log`
- [ ] Inclui: tipo, predicted, confidence, reasoning
- [ ] Persistida em `questions.jsonl` ou arquivo separado

---

## Entregas (Por Ordem)

### Imediato (Este Plano)

- ✅ `docs/ITEM9_PLANO_MIGRACAO_APRENDIZADO_BANCA.md` (10KB)
- ✅ `docs/FASE4_PLANOS_MIGRACAO_ITENS_7_8_10.md` (13KB)
- ✅ `docs/RESUMO_EXECUTIVO_PLANEJAMENTO.md` (este arquivo)

### Fase 1: Item 9 (Semanas 1-4)

**Arquivos a criar**:
1. `config/banca_patterns_v1.json` (dataset)
2. `src/provas_ai/banca_rules_engine_v1.py` (engine)
3. `tests/fixtures/banca_learn_test_data.json` (testes)

**Mudanças mínimas**:
- Estender `config/question.schema.json` (campos novos, opcionais)
- Estender `parser.py` chamada (após extrair, invoca engine; não muda lógica)

### Fase 2: Item 7 (Semanas 3-6)

**Arquivos a criar**:
1. `src/provas_ai/report_generator_v1.py`
2. `config/report_schema_v1.json`

**Mudanças mínimas**:
- CLI: novo step de report generation (após job finalizar)

### Fase 3: Item 8 (Semanas 4-7)

**Arquivos a criar**:
- Nenhum novo (tudo em mudanças mínimas)

**Mudanças mínimas**:
- Estender `question.schema.json` (enum `tipo`, campos opcionais)
- Estender `parser.py` heurística de detecção (`_detect_question_type()`)
- Estender `exporter.py` export bifurcado

### Fase 4: Item 10 (Semanas 6-10)

**Arquivos a criar**:
1. `src/provas_ai/gabarito_parser.py`
2. `src/provas_ai/gabarito_validator.py`

**Mudanças mínimas**:
- CLI: novo comando `gabarito-validate`
- Estender schema (campos `resposta_gabarito_oficial`, `gabarito_match`)

---

## Métricas de Sucesso (Por Item)

### Item 9

- ✅ Engine implementado, 100% testado (fixtures)
- ✅ 10+ jobs reais testados (mix de bancas)
- ✅ **Precisão layout** ≥ 95% (validado em amostra)
- ✅ **Precisão status** ≥ 90% (vs. baseline humano)
- ✅ Usuário aprova confiança + recomendação

### Item 7

- ✅ Relatório gerado para 100% dos jobs
- ✅ Estatísticas acuradas (contagens conferem com contagem manual)
- ✅ Recomendação útil (cliente diz "sim, é assim mesmo")

### Item 8

- ✅ Discursivas detectadas automaticamente (recall ≥ 90%)
- ✅ Exportadas sem quebra (CSV multipla_escolha intacto)
- ✅ Cliente confirma: "posso revisar discursivas fora do CSV"

### Item 10

- ✅ Gabarito importado corretamente (100% das questões parseadas)
- ✅ Mismatch detectado (precisão ≥ 90%)
- ✅ Cliente feedback: "ajuda muito validar IA"

---

## Risco & Mitigação

| Risco | Probabilidade | Mitigação |
|-------|---|---|
| Banca patterns incompletos | Média | Semear com dados reais, iterar com cliente |
| Performance: engine lento | Baixa | Cache + lazy-load patterns, profile |
| Schema creep (campos demais) | Média | Manter v0/v1 separado, cleanup pós-migration |
| Integração quebra parser | Baixa | Tests + fixtures, revert fácil (novo arquivo) |
| Gabarito PDF OCR inacurado | Média | Fallback manual, validar sempre com CSV |

---

## Aprovações Necessárias

Antes de começar Item 9, confirme:

- [ ] **Usuário**: Plano faz sentido? Confiança é métrica certa?
- [ ] **Usuário**: Cronograma realista (5-6 semanas)?
- [ ] **Codex** (desktop app): Item 6 em andamento, não interfere?
- [ ] **Você** (VS Code): Pronto para começar Fase 1 (setup)?

---

## Próximas Ações

### HOJE (2026-07-05)

1. Revisar este plano com usuário ✅
2. Confirmar aprovações acima
3. **SE aprovado**: começar Item 9, Fase 1 (setup)

### Amanhã (2026-07-06)

- Se aprovado: criar `config/banca_patterns_v1.json` (estrutura vazia)
- Criar `src/provas_ai/banca_rules_engine_v1.py` (shell)
- Setup de fixtures

### Próximas 2 Semanas

- Implementar logic core de engine
- Testes com fixtures
- Feedback com usuário

---

## Documentação Relacionada

- `.github/copilot-instructions.md` — Contexto geral + divisão de trabalho
- `docs/ITEM9_PLANO_MIGRACAO_APRENDIZADO_BANCA.md` — Detalhe Item 9
- `docs/FASE4_PLANOS_MIGRACAO_ITENS_7_8_10.md` — Detalhe Fase 4
- `config/question.schema.json` — Schema mestre
- `config/review_statuses.json` — Estados possíveis

---

## Conclusão

✅ Planejamento completo, sem ambiguidades.

Próximo passo: **aprovação** para começar implementação.

---

**Assinado**: VS Code Copilot Agent  
**Data**: 2026-07-05T20:44:03Z  
**Hash**: PLANNING_APPROVED_READY_FOR_IMPLEMENTATION

