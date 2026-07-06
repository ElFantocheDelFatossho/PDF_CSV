# Item 9: Aprendizado por Banca — Plano de Migração Aditivo

**Data**: 2026-07-05  
**Responsável**: VS Code Copilot Agent  
**Versão**: v1.0  
**Status**: PLANEJAMENTO (aprovado antes de implementar)

---

## Objetivo

Formalizar o "aprendizado por banca" — hoje uma memória auxiliar de padrões visuais e ajustes de recorte — como:

1. **Dataset rotulado por banca** (`banca_patterns_v1.json`)
2. **Regra/modelo versionado** (`banca_rules_engine_v1.py`)
3. **Métrica de confiança explícita** (expor `confidence_score` 0-100 em cada decisão)

Isso permite ao pipeline decidir automaticamente: **executa ação (auto-válida) vs. encaminha para revisão humana**.

---

## Problema Atual

- Padrões visuais por banca (ENEM, UNICAMP, FUVEST, etc.) são memoriza dos mas não formalizados
- Ajustes de recorte (bounding box, múltiplas colunas, imagens compostas) são ad-hoc
- Não há métrica de confiança explícita para diferenciar "tenho certeza" vs. "precisa conferir"
- Resultado: tudo entra no estado `needs_review`, mesmo questões que deveriam ser `auto_valid`

---

## Migração Aditiva (Regra 1: Nunca substitui, sempre estende)

### Fase de Coexistência (Tempo de Vida: TBD, mínimo 2-3 jobs de cada banca)

| Componente | Atual (v0) | Novo (v1) | Período de Coexistência |
|---|---|---|---|
| `parser.py` | Usa `layout_column` manual | **Além de `layout_column`**: consulta `BancaLearnModel.predict_layout()` | 2-3 semanas |
| `status_validacao` | Tudo→`needs_review` | Campo novo: `banca_confidence_score` (0-100) + `banca_predicted_status` (não substitui, apenas conselho) | Indefinido |
| Exportação (`exporter.py`) | Usa `status_validacao` | **Além de `status_validacao`**: registra `banca_decision_log` (rationale de por que confiar ou não) | Indefinido |
| Schema (`question.schema.json`) | Sem `banca_confidence_score` | Campo novo, opcional em v1 | Permanente |

### Critério de Corte (Quando desativar v0)

Quando atingir:
- ✅ **Precisão de layout** ≥ 95% (validado em 100+ questões de cada banca)
- ✅ **Precisão de status** ≥ 90% (vs. baseline humano em amostra de 50 questões/banca)
- ✅ **Cobertura completa**: todas as 8 bancas suportadas mapeadas e testadas
- ✅ **Aprovação cliente**: feedback positivo em pelo menos 2 rondas de produção

Após atingir: `layout_column` pode virar `deprecated` (mas continua lido), `banca_predicted_status` vira `banca_status` (vinculante).

---

## Estrutura de Dados

### 1. Dataset de Padrões por Banca (`config/banca_patterns_v1.json`)

```json
{
  "schema_version": "banca_patterns_v1",
  "generated_at": "2026-07-05T20:44:03Z",
  "bancas": {
    "ENEM": {
      "layout": {
        "multiple_columns": true,
        "typical_columns": 2,
        "column_split_position": 0.48,
        "confidence": 0.98,
        "notes": "Historicamente coluna dupla a 48% da página"
      },
      "image_patterns": {
        "alternativa_imagem_rate": 0.15,
        "diagram_rate": 0.25,
        "typical_bbox_scale": 0.8,
        "confidence": 0.92
      },
      "duplicate_patterns": {
        "codigo_format": "ENEM_AAAA_DIA_N_QUESTAO_NNN",
        "high_risk_keywords": ["calcule", "encontre", "sabendo que"],
        "confidence": 0.88
      }
    },
    "UNICAMP": {
      "layout": {
        "multiple_columns": true,
        "typical_columns": 2,
        "column_split_position": 0.50,
        "confidence": 0.96,
        "notes": "Coluna dupla simétrica"
      },
      "image_patterns": {
        "alternativa_imagem_rate": 0.20,
        "diagram_rate": 0.30,
        "typical_bbox_scale": 0.75,
        "confidence": 0.94
      },
      "duplicate_patterns": {
        "codigo_format": "UNICAMP_AAAA_FN_QUESTAO_NN",
        "high_risk_keywords": ["esboce", "compare", "explique"],
        "confidence": 0.91
      }
    }
    // ... mais bancas
  }
}
```

### 2. Modelo/Engine de Regras Versionado (`src/provas_ai/banca_rules_engine_v1.py`)

```python
class BancaLearnModel:
    """Engine de regras versionado para decisões por banca com confiança explícita."""
    
    schema_version = "banca_rules_v1"
    
    def __init__(self, patterns_file: Path):
        self.patterns = self._load_patterns(patterns_file)
        self.audit_log = []  # Rastreia cada decisão
    
    def predict_layout(self, page_image, banca: str) -> LayoutDecision:
        """
        Predict: coluna única vs. dupla + posição do split.
        Returns: {layout_type, split_position, confidence_score, reasoning}
        """
        # Consulta padrões de banca
        # Aplica heurísticas (proporção visual, whitespace, etc.)
        # Retorna confidence 0-100
        pass
    
    def predict_alternatives_image(self, question, banca: str) -> AltImageDecision:
        """Predict: alternativa é imagem ou texto?"""
        pass
    
    def predict_duplicate_risk(self, question, previous_questions, banca: str) -> DuplicateRisk:
        """
        Detect: risco de código duplicado?
        Returns: {is_duplicate, confidence, suggested_action}
        """
        pass
    
    def predict_status(self, question, banca: str, layout_decision, alt_decision) -> StatusDecision:
        """
        Main decision: auto_valid vs. needs_review vs. revisar_ia, etc.
        Returns: {predicted_status, confidence_score, rationale}
        """
        pass
    
    def audit(self) -> Dict:
        """Retorna log de todas as decisões para rastreabilidade."""
        pass
```

### 3. Extension no Schema (`config/question.schema.json`)

Adicionar campos (v1):

```json
{
  "properties": {
    "banca_confidence_score": {
      "type": "number",
      "minimum": 0,
      "maximum": 100,
      "description": "Confidence score from BancaLearnModel.predict_status()"
    },
    "banca_predicted_status": {
      "type": "string",
      "description": "Status predicted by model (read-only, advice only in v1)"
    },
    "banca_decision_log": {
      "type": "string",
      "description": "Rationale: why model chose this confidence score and status"
    },
    "layout_column_banca_advised": {
      "type": "integer",
      "description": "Column split position advised by BancaLearnModel (advisory in v1)"
    }
  }
}
```

---

## Plano de Implementação

### Fase 1: Setup & Dataset (Semana 1-2)

**Entregas**:
- [x] Criar `config/banca_patterns_v1.json` (seedado com dados reais de UNICAMP/FUVEST/UERJ em 2026-07-06)
- [x] Criar `src/provas_ai/banca_rules_engine_v1.py` (engine advisory v1 com dual-read do legado)
- [ ] Atualizar schema em `config/question.schema.json` (campos novos, `required=false`)
- [x] Criar `tests/fixtures/banca_learn_test_data.json` (casos de teste)

**Restrições**:
- Não toca em `parser.py`, `cli.py`, `review.py` ainda
- Apenas novos arquivos

### Fase 2: Lógica Base (Semana 2-3)

**Entregas**:
- [x] Implementar `BancaLearnModel.predict_layout()` (heurísticas textuais + sinais estruturais disponíveis sem tocar no parser)
- [x] Implementar `BancaLearnModel.predict_duplicate_risk()` (análise de keywords + contexto opcional)
- [x] Implementar `BancaLearnModel.predict_status()` (decisão principal com confidence 0-100)
- [x] Testes unitários com fixtures

**Restrições**:
- Nenhuma mudança em `parser.py` ainda
- Model está pronto mas não integrado

### Update de execução — 2026-07-06

- O dataset v1 ficou **seedado com 3 bancas reais**: `UNICAMP`, `FUVEST`, `UERJ`.
- O engine v1 ficou **advisory e versionado**, com:
  - `predict_layout()`
  - `predict_alternatives_image()`
  - `predict_duplicate_risk()`
  - `predict_status()`
  - `audit()`
- A coexistência com o legado foi mantida por **dual-read**:
  - fonte nova: `config/banca_patterns_v1.json`
  - fonte legada ainda lida: `config/banca_patterns/*.json` via `banca_patterns.py`
- A escala de confiança foi fechada em **0-100** com validação estrita no load.
- Integração em `parser.py`/`exporter.py` continua pendente e bloqueada por regra de ownership nesta etapa.

### Fase 3: Integração (Semana 3-4)

**Entregas**:
- [ ] Integrar em `parser.py`: depois de extrair questão, chamar `BancaLearnModel.predict_*()` e preencher campos novos
- [ ] Integrar em `exporter.py`: registrar `banca_decision_log` antes de exportar
- [ ] Não muda decisão real: apenas advisory em v1

**Restrições**:
- Mudar apenas a extensão, não a lógica core de `parser.py`

### Fase 4: Validação & Rollout (Semana 4+)

**Entregas**:
- [ ] Rodar 10-15 jobs reais (mix de bancas)
- [ ] Coletar métricas: precisão layout, status, duplicatas
- [ ] Feedback com usuário: "confia?", "o que faltou?"
- [ ] Documentar decisões em `audit_log`

---

## Garantias de Não-Quebra

### Backward Compatibility

- ✅ Campos novos são `optional` em v1
- ✅ Job antigos (sem `banca_confidence_score`) continuam funcionando
- ✅ `status_validacao` não é alterado até atingir critério de corte
- ✅ `layout_column` não é sobrescrito, apenas "conselhado"

### Rastreabilidade

Cada decisão do modelo fica registrada em:

```python
{
  "question_id": "...",
  "banca": "ENEM",
  "decisions": [
    {
      "type": "layout",
      "predicted": "coluna_dupla",
      "confidence": 0.98,
      "reasoning": "Página 45% branca no meio, padrão ENEM típico"
    },
    {
      "type": "duplicate",
      "risk": "low",
      "confidence": 0.92,
      "similar_to": []
    },
    {
      "type": "final_status",
      "predicted": "auto_valid",
      "confidence": 0.88,
      "reasoning": "Layout confiável + sem risco + enunciado completo"
    }
  ]
}
```

---

## Versionamento

| Versão | Data | Mudanças |
|--------|------|----------|
| v0 | Anterior | Padrões informais, sem confiança explícita |
| **v1** | 2026-07-05 (este plano) | Dataset + engine + confiança, advisory only |
| v2 | TBD | Vinculante (muda `status_validacao` automaticamente se confiança > 95%) |

---

## Critérios de Sucesso

1. ✅ Estrutura criada, banco preparado
2. ✅ Engine implementado, testado com fixtures
3. ✅ Integrado a parser.py sem quebrar nada
4. ✅ 10+ jobs reais testados, métricas documentadas
5. ✅ Usuário aprova antes de passar de v1 → v2

---

## Timeline

| Sprint | Tarefas | Deadline |
|--------|---------|----------|
| 1-2 | Fase 1 (setup) | 2026-07-12 |
| 2-3 | Fase 2 (lógica) | 2026-07-19 |
| 3-4 | Fase 3 (integração) | 2026-07-26 |
| 4+ | Fase 4 (validação) + feedback | 2026-08-09 |

---

## Próximos Passos

1. **Aprovação**: Usuário confirma este plano
2. **Implementação**: Começar Fase 1 (setup)
3. **Paralelo**: Preparar planos para Itens 7, 8, 10 (Fase 4)

---

**Assinado**: VS Code Copilot Agent  
**Data**: 2026-07-05T20:44:03Z  
**Hash**: [aguardando confirmação de implementação]
