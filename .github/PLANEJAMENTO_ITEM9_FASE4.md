# Provas AI — Índice de Planejamento (Fase 3 Item 9 + Fase 4)

**Data**: 2026-07-05  
**Status**: ✅ PLANEJAMENTO COMPLETO (pronto para aprovação)

---

## 📄 Documentos de Referência

### Contexto Geral

- **`.github/copilot-instructions.md`** — Instruções iniciais (o que é, divisão de trabalho, regra aditiva)
- **`LEIA-ME.md`** — Setup rápido (servidor + pipeline)

### Planos de Migração (Novos)

1. **`docs/ITEM9_PLANO_MIGRACAO_APRENDIZADO_BANCA.md`** (10 KB)
   - O que é: formalizar padrões visuais por banca
   - Dataset: `config/banca_patterns_v1.json`
   - Engine: `src/provas_ai/banca_rules_engine_v1.py`
   - Confidence: 0-100 em cada decisão
   - Timeline: 4 semanas
   - **Status**: ✅ Documentado, pronto para Fase 1

2. **`docs/FASE4_PLANOS_MIGRACAO_ITENS_7_8_10.md`** (13 KB)
   - **Item 7**: Relatório final agregado (1-2 sem)
   - **Item 8**: Fluxo para discursivas (1-2 sem, paralelo)
   - **Item 10**: Importação de gabarito (2-3 sem)
   - **Status**: ✅ Documentado, desbloqueado após Item 9 ≥ 50%

3. **`docs/RESUMO_EXECUTIVO_PLANEJAMENTO.md`** (11 KB)
   - Visão 360° consolidada
   - Cronograma com paralelismo
   - Regras de ouro
   - Métricas de sucesso
   - Risco + mitigação

---

## 🎯 Item 9: Aprendizado por Banca

### Objetivo

Formalizar o "aprendizado informal por banca" como:
1. **Dataset rotulado** (`banca_patterns_v1.json`)
2. **Regra/modelo versionado** (`banca_rules_engine_v1.py`)
3. **Métrica de confiança explícita** (0-100)

### Estrutura (A Criar)

```
config/
  ├── banca_patterns_v1.json          ← Dataset por banca
  └── question.schema.json             ← Estender (campos novos, opcionais)

src/provas_ai/
  ├── banca_rules_engine_v1.py        ← Engine (predict_layout, predict_status, etc.)
  └── parser.py                        ← Estender APENAS (chamar engine, não quebra core)

tests/
  └── fixtures/
      └── banca_learn_test_data.json  ← Fixtures pra testes
```

### Migração Aditiva (v1 → v2)

| Fase | O Quê | Timeline |
|------|-------|----------|
| v1 (advisory) | Campos novos: `banca_confidence_score`, `banca_predicted_status`, `banca_decision_log` | Até 95% acurácia |
| v2 (vinculante) | Muda `status_validacao` automaticamente se confiança > 95% | Após aprovação cliente |

### Garantias

- ✅ Backward compat: jobs antigos funcionam sem mudança
- ✅ Não quebra parser.py core: apenas estende com engine call
- ✅ Rastreável: cada decisão auditada com reasoning + confidence

### Próximo Passo

Comece **Fase 1 (Setup)**:
1. Criar `config/banca_patterns_v1.json` (estrutura)
2. Criar `src/provas_ai/banca_rules_engine_v1.py` (shell)
3. Criar `tests/fixtures/banca_learn_test_data.json`

---

## 📊 Fase 4: Itens 7, 8, 10

### Timeline de Desbloqueio

```
Item 9: [SETUP] → [LOGIC] → [INTEGR] (50%) → [VALID]
                              ↓
Item 7: [SETUP] → [AGREGAT] → [EXPORT]
                              ↓
Item 8: [SCHEMA+DETECT] → [EXTRAÇÃO] → [EXPORT]
                              ↓
Item 10: [PARSE] → [MATCH] → [INTEGR]
```

### Item 7: Relatório Final

- **O quê**: Agregação de dados (não é cálculo novo)
- **Saída**: `final_report.json` com:
  - Distribuição de status
  - Estatísticas de confiança
  - Bloqueios críticos
  - Status de imagens
  - Recomendação final
- **Timeline**: 1-2 semanas (começa em Semana 3, quando Item 9 ≥ 50%)

### Item 8: Fluxo Discursivas

- **O quê**: Detectar e processar questões sem alternativas
- **Saída**: `discursivas.jsonl` (não força no CSV de 19 colunas)
- **Timeline**: 1-2 semanas (paralelo a Item 9)
- **Não-bloqueante**: rodar paralelo, não depende de Item 9

### Item 10: Importação Gabarito

- **O quê**: Validar (não substituir) respostas de IA com gabarito oficial
- **Entrada**: PDF/CSV com respostas
- **Saída**: `resposta_gabarito_oficial`, `gabarito_match`
- **Timeline**: 2-3 semanas (começa em Semana 6, após Item 8 ≥ 50%)

---

## ✅ Regras de Ouro (Não-Negociáveis)

### 1. Aditivo, Nunca Substitui

- Novo arquivo OU campo opcional (required=false)
- Jobs antigos funcionam sem mudança
- Em v1, decisões do modelo são "conselho" (não vinculante)

### 2. Documentado Antes de Implementar

- Plano de migração descrito
- Estrutura de dados clara (JSON schemas)
- Critério de sucesso definido
- Timeline e dependências mapeadas

### 3. Rastreável

Cada decisão do modelo com:
- `confidence_score` (0-100)
- `reasoning` (por que confiar ou não)
- `audit_log` (persistido)

### 4. Sem Conflito com Codex

- ❌ NÃO TOCA: `cli.py`, `parser.py` core, `review.py`, `server.ts`, `pdfExtractor.ts`
- ✅ NOVO: `banca_rules_engine_v1.py`, `report_generator_v1.py`, `gabarito_*.py`
- ✅ ESTENDER: apenas heurística em `parser.py` (não quebra core)

---

## 📋 Checklist de Aprovação

Antes de começar Item 9:

- [ ] Usuário aprova plano?
- [ ] Cronograma 5-6 semanas é realista?
- [ ] Regra de "aditivo sempre" (v1=advisory) é OK?
- [ ] Codex confirmou que não interfere (Item 6 é testes)?

---

## 🚀 Próximos Passos

### HOJE (2026-07-05)

1. Revisar 3 documentos de plano
2. Confirmar aprovações acima
3. **SE aprovado**: começar amanhã com Item 9, Fase 1

### AMANHÃ (2026-07-06)

Se aprovado:
- [ ] Criar `config/banca_patterns_v1.json` (estrutura vazia, seedada com ENEM/UNICAMP)
- [ ] Criar `src/provas_ai/banca_rules_engine_v1.py` (shell completo)
- [ ] Setup `tests/fixtures/banca_learn_test_data.json`

### Semanas 1-2

- Implementar `BancaLearnModel.predict_layout()`
- Implementar `BancaLearnModel.predict_status()`
- Testes com fixtures

### Semanas 2-3

- Integração em `parser.py` (após extrair, chamar engine)
- Validação com jobs reais

### Semanas 3-4

- Coletar métricas (precisão, confiança)
- Feedback com cliente
- Preparar para v2 (se atingir 95% acurácia)

---

## 📞 FAQ

**P: Por que v1 é advisory (não vinculante)?**  
R: Reduz risco. Se model erra em 10% dos casos, deixar advisory permite usuário revisar. Depois de validar ≥ 95%, passa para v2 (vinculante).

**P: Item 9 bloqueia Items 7, 8, 10?**  
R: Item 9 bloqueia Item 7 (parcialmente). Items 8 e 10 podem rodar paralelo. Item 7 começa quando Item 9 ≥ 50%.

**P: E se Codex mexer em cli.py enquanto trabalho?**  
R: Evita! Ambos usam mesmo repositório em `D:\PDF CSV`. Confira antes de editar. Item 6 (testes) é **dele**, não mude.

**P: Gabarito oficial quebra revisão humana?**  
R: Não. É apenas **validação**: se IA disse "A" mas gabarito diz "B", marca para revisão. Humano decide sempre.

---

## Documentação Relacionada

- `.github/copilot-instructions.md` — Contexto + divisão de trabalho
- `config/question.schema.json` — Schema mestre (versão v1)
- `config/review_statuses.json` — Estados possíveis

---

**Conclusão**: Planejamento 100% documentado, sem ambiguidades. Pronto para aprovação + implementação.

Data: 2026-07-05T20:46:00Z
