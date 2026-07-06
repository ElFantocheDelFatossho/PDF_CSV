# ✅ FORMULÁRIO DE APROVAÇÃO — Item 9 + Fase 4

**Data**: 2026-07-05  
**Preparado por**: VS Code Copilot  
**Versão**: 1.0  

---

## 📋 PLANOS REVISOR (Antes de Aprovar)

### Documentos Entregues (3 arquivos)

- [ ] Li `docs/ITEM9_PLANO_MIGRACAO_APRENDIZADO_BANCA.md` (10 KB)
- [ ] Li `docs/FASE4_PLANOS_MIGRACAO_ITENS_7_8_10.md` (13 KB)
- [ ] Li `docs/RESUMO_EXECUTIVO_PLANEJAMENTO.md` (11 KB)
- [ ] Li `.github/PLANEJAMENTO_ITEM9_FASE4.md` (este arquivo acima)

### Entendi Estrutura

- [ ] Item 9 = Dataset + Engine + Confidence Score
- [ ] v1 é advisory (não quebra nada), v2 é vinculante (após 95% acurácia)
- [ ] Timeline: 4-6 semanas com paralelismo
- [ ] Nenhuma mudança em `cli.py`, `parser.py` core, `review.py`, `server.ts`, `pdfExtractor.ts`

### Entendi Bloqueio

- [ ] Item 7 começa em Semana 3 (quando Item 9 ≥ 50%)
- [ ] Item 8 roda paralelo (não bloqueado)
- [ ] Item 10 começa em Semana 6 (quando Item 8 ≥ 50%)

---

## ✔️ DECISÕES CRÍTICAS

### Decisão 1: Começar Item 9?

**Opções:**
- [ ] **SIM** — Começar amanhã com Fase 1 (Setup)
- [ ] **SIM, mas depois** — Deixa agendado pra próxima semana
- [ ] **NÃO** — Refazer plano (explicar abaixo)

**Se NÃO, explique:**  
_[espaço para observação]_

---

### Decisão 2: Cronograma Realista?

**Proposta**: 5-6 semanas total (vs. 10 sequencial)

- [ ] Sim, realista
- [ ] Reduzir — pode fazer em 3-4 semanas
- [ ] Estender — precisa 8+ semanas
- [ ] Não sei — pedir mais informação

**Se tem dúvida:**  
_[espaço para observação]_

---

### Decisão 3: Regra "v1 = Advisory"?

**Proposta**: v1 preenche campos novos mas NÃO muda `status_validacao` até atingir 95% acurácia.

- [ ] Aprovo — mantém segurança
- [ ] Não aprovo — quero decisão automática já
- [ ] Ajustar — mudar benchmark de 95% para _____

**Explicação se ajustar:**  
_[espaço para observação]_

---

### Decisão 4: Conflito com Codex?

**Proposta**: Item 6 (testes) é responsabilidade do Codex. VS Code não toca em:
- `cli.py`, `parser.py` core
- `review.py`
- `server.ts`, `pdfExtractor.ts`

- [ ] Confirmado, sem conflito
- [ ] Codex pode mexer também em: ________
- [ ] Codex **não** pode mexer em: ________

---

## 📊 MÉTRICAS DE SUCESSO (Pós-Implementação)

Estes são alvos para **validar** Item 9 após Fase 4 (não para aprovação hoje):

| Métrica | Target | Status |
|---------|--------|--------|
| Acurácia de layout | ≥ 92% | TBD |
| Acurácia de status | ≥ 90% | TBD |
| Precisão duplicata | ≥ 95% | TBD |
| Cobertura banca | ≥ 5 bancas | TBD |
| False positive duplicata | ≤ 5% | TBD |

---

## 🎯 AUTORIZAÇÃO FINAL

### Aprovação

Eu, **_________________** [nome], nesta data **___/___/2026**:

- [ ] **APROVO** o plano de Item 9 + Fase 4 conforme documentado
- [ ] **APROVO COM AJUSTES** (listar abaixo)
- [ ] **REJEITO** (explicar abaixo)

**Assinatura (digital OK)**: _________________

**Data/Hora**: ___/___/2026 às __:__h

---

### Ajustes (Se Aprovado com Restrições)

Listar todas as mudanças solicitadas:

```
1. _________________________________________________________________
2. _________________________________________________________________
3. _________________________________________________________________
```

---

### Razão de Rejeição (Se Não Aprovado)

Explicar por quê:

```
_________________________________________________________________
_________________________________________________________________
_________________________________________________________________
```

---

## 📞 PRÓXIMA AÇÃO

### Se Aprovado ✅

VS Code Copilot começa **amanhã (2026-07-06)** com:

1. Criar `config/banca_patterns_v1.json`
2. Criar `src/provas_ai/banca_rules_engine_v1.py`
3. Criar `tests/fixtures/banca_learn_test_data.json`

### Se Ajustes ⚠️

VS Code Copilot incorpora mudanças e reenvia pra aprovação em 24h.

### Se Rejeição ❌

Discutir pontos de conflito e refazer plano (1-2 dias).

---

## 📎 Attachments

Anexar aqui screenshots/prints de:
- [ ] Estado atual do projeto
- [ ] Exemplos de questões por banca
- [ ] Resultados de testes anteriores (se houver)

---

**Documento enviado em**: 2026-07-05T20:46:00Z  
**ID**: APR-2026-07-05-ITEM9-FASE4-V1.0  
**Status**: ⏳ AGUARDANDO APROVAÇÃO
