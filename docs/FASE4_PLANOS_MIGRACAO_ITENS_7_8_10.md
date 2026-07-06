# Fase 4: Itens 7, 8, 10 — Planos de Migração Aditivos

**Data**: 2026-07-05  
**Responsável**: VS Code Copilot Agent  
**Status**: PLANEJAMENTO (aprovado antes de implementar)

---

## Resumo Executivo

Fase 4 tem 3 itens sequenciais que completam o pipeline:

| Item | Título | Tipo | Bloqueante | Período |
|------|--------|------|-----------|---------|
| **7** | Relatório Final Agregado | Agregação (não é cálculo novo) | Item 9 (parcial) | 1-2 semanas |
| **8** | Fluxo Separado para Discursivas | Enum + workflow | Item 7 (parcial) | 1-2 semanas |
| **10** | Importação de Gabarito Oficial | Validação (não substituição) | Item 8 (parcial) | 2-3 semanas |

**Fluxo de Desbloqueio**:
```
Item 9 (50% feito) ──→ Item 7 (start)
                        │
                        ├─→ Item 8 (ready)
                                │
                                ├─→ Item 10 (start)
```

---

## Item 7: Relatório Final Agregado

### Objetivo

Gerar relatório executivo agregando dados **que o pipeline já produz**:

- "X prontas para exportação"
- "Y bloqueadas (motivo: código dup, imagem faltante, etc.)"
- "Z imagens corrigidas em revisão manual"
- "W faltando gabarito"
- "Taxa de confiança média por banca"

Não é cálculo novo; é **agregação de metadados já existentes**.

### Problema Atual

- Dados vivem em `questions.jsonl`, `assets.jsonl`, job state (memória)
- Sem visão consolidada ao final
- Usuário não sabe: "Dos 47 extraídos, 30 estão prontos?" 

### Dados Utilizados (Já Existem)

```python
# Em cada question.QuestionRecord:
status_validacao          # Estado (auto_valid, needs_review, etc.)
banca_confidence_score    # Do item 9 (quando implementado)
banca_predicted_status    # Do item 9
review_status             # Do review.py

# Em cada asset:
local_path, url, role_hint  # Status de imagem

# No job state:
questions_total, questions_reviewed, questions_approved
assets_total, assets_uploaded, assets_failed
```

### Modelo de Saída (`saida/ui_pdf/<run>/final_report.json`)

```json
{
  "job_id": "...",
  "run_timestamp": "2026-07-05T...",
  "summary": {
    "total_questions_extracted": 47,
    "status_distribution": {
      "auto_valid": 10,
      "needs_review": 15,
      "bloqueio_revisao": 5,
      "codigo_duplicado": 3,
      "revisar_ia": 8,
      "revisar_imagem": 6,
      "aprovada_pre_export": 0,
      "approved_manual": 0
    },
    "confidence_stats": {
      "mean_banca_confidence": 0.88,
      "median": 0.91,
      "std_dev": 0.12,
      "by_banca": {
        "ENEM": 0.92,
        "UNICAMP": 0.85,
        "FUVEST": 0.89
      }
    }
  },
  "critical_issues": {
    "blocked_count": 5,
    "blocked_reasons": {
      "codigo_duplicado": 3,
      "imagem_sem_url_publica": 2
    },
    "requires_human_review": 15
  },
  "images": {
    "total_assets_extracted": 142,
    "uploaded_to_cloudinary": 120,
    "missing_urls": 22,
    "corrections_made_in_ui": 8
  },
  "readiness": {
    "ready_for_export": 10,
    "needs_review_before_export": 37,
    "recommendation": "PROCEED WITH CAUTION - 21% high confidence, 79% needs validation"
  }
}
```

### Plano de Implementação

#### Fase 1: Setup (1 semana)

- [ ] Criar `src/provas_ai/report_generator_v1.py` (não toca em cli.py)
- [ ] Definir schema em `config/report_schema_v1.json`
- [ ] Criar testes com fixtures

#### Fase 2: Agregação (1 semana)

- [ ] Implementar `ReportGenerator.aggregate_questions()` (status distribution)
- [ ] Implementar `ReportGenerator.confidence_stats()` (do banca_confidence_score do item 9)
- [ ] Implementar `ReportGenerator.critical_issues()` (bloqueios)
- [ ] Implementar `ReportGenerator.image_status()` (assets)

#### Fase 3: Exportação (2-3 dias)

- [ ] Integrar em `cli.py`: após job finalizar, chamar `ReportGenerator.generate()` → salva em `final_report.json`
- [ ] Validar com fixtures

#### Fase 4: Apresentação UI (1 semana)

- [ ] Frontend: modal de "relatório final" com gráficos (charts.js ou similar)
- [ ] Exportar relatório como PDF/HTML simples

### Garantias de Não-Quebra

- ✅ Novo arquivo, não toca em `parser.py`, `cli.py` core
- ✅ Campo novo no job: `final_report_path` (opcional)
- ✅ Backward compat: job antigos (sem `banca_confidence_score`) geram relatório com NaN em campos de confiança

### Bloqueante de Item 9?

**Parcial**: Item 9 gera `banca_confidence_score`, que Item 7 agrega. Mas Item 7 pode rodar sem Item 9 (apenas com NaN nos campos de confiança).

---

## Item 8: Fluxo Separado para Questões Discursivas

### Objetivo

Hoje: pipeline força tudo pro CSV objetivo (19 colunas DUDAFARAGE, com `alternativas` A-E).

Problema: questões discursivas (dissertativas, Q1, Q2...) **não têm alternativas**, quebram o schema.

Solução: criar fluxo paralelo que:

- Identifica questão como discursiva (`tipo: "dissertativa"` ou enum novo)
- Extrai (enunciado + imagens), mas **sem forçar alternativas**
- Salva em `discursivas.jsonl` separado
- Opcional: exporta para CSV diferente ou Drive separado

### Problema Atual

```python
# Hoje em question.schema.json:
"tipo": {"enum": ["multipla_escolha"]}  # Só múltipla escolha!

# Se tenta extrair discursiva com 0 alternativas:
# → Bate em validação obrigatória de alternativas
# → Job falha ou pula silenciosamente
```

### Mudanças Necessárias

#### 1. Schema (Aditivo)

```json
{
  "properties": {
    "tipo": {
      "enum": ["multipla_escolha", "dissertativa", "verdadeiro_falso", "resposta_curta"]
    },
    "alternativas": {
      "type": "object",
      "required": ["A", "B", "C", "D"],
      "// NOVO": "Obrigatória apenas se tipo != 'dissertativa'"
    },
    "texto_resposta_esperada": {
      "type": "string",
      "description": "Para dissertativas: orientações de resposta (se houver rubrica)"
    },
    "criterios_avaliacao": {
      "type": "array",
      "description": "Para dissertativas: critérios de correção"
    }
  }
}
```

#### 2. Parser (`parser.py` - mudar apenas heurística de detecção)

```python
# Novo método em Question detection:
def _detect_question_type(text, alternatives_found) -> str:
    """
    Heurística: múltipla escolha vs. dissertativa?
    - Se tem 4-5 alternativas rotuladas → multipla_escolha
    - Se não tem alternativas + text > 50 chars → dissertativa
    - Se tem V/F binário → verdadeiro_falso
    """
    pass
```

**Restrição**: Apenas estende detection, não quebra parser.py core.

#### 3. Exportação Bifurcada

```python
# Em exporter.py (novo caminho):
def export_multipla_choice(questions) -> CSV:
    # Mantém 19 colunas DUDAFARAGE, como hoje
    pass

def export_dissertativas(questions) -> CSV ou JSON:
    # Formato flexível (sem alternativas obrigatórias)
    # Colunas: codigo_questao, banca, pagina, enunciado, imagem_url, 
    #          criterios_avaliacao, texto_resposta_esperada
    pass
```

### Modelo de Saída

**Arquivo**: `saida/ui_pdf/<run>/discursivas.jsonl` (quando houver)

```jsonl
{
  "codigo_questao": "UNICAMP_2026_F2_Q1",
  "banca": "UNICAMP",
  "tipo": "dissertativa",
  "pagina": 3,
  "enunciado": "Explique...",
  "texto_resposta_esperada": "Modelo de resposta esperada",
  "criterios_avaliacao": ["Clareza", "Profundidade", "Fundamentação"],
  "imagem_url": ["https://..."],
  "status_validacao": "needs_review"
}
```

### Plano de Implementação

#### Fase 1: Schema + Detection (1 semana)

- [ ] Atualizar `config/question.schema.json` (novo enum `tipo`, campos opcionais)
- [ ] Implementar `_detect_question_type()` em parser (heurística)
- [ ] Testes com fixtures (discursivas conhecidas: UNICAMP F2, FUVEST)

#### Fase 2: Extração (1 semana)

- [ ] Estender `Question` dataclass: campo `criterios_avaliacao`, `tipo`
- [ ] Atualizar parser path: quando `tipo = dissertativa`, pula validação de alternativas obrigatórias

#### Fase 3: Exportação (1 semana)

- [ ] Implementar `export_dissertativas()` em `exporter.py`
- [ ] Bifucar em CLI: após extrair, quer exportar multipla_choice.csv + discursivas.json?

#### Fase 4: UI (1 semana)

- [ ] Frontend: modal de "discursivas extraídas" (N questões, botão de "revisar/exportar")

### Garantias de Não-Quebra

- ✅ Campo novo `tipo`, default `multipla_escolha` (backward compat)
- ✅ Schema permite alternativas opcionais (apenas se tipo == dissertativa)
- ✅ Job antigos (sem discursivas) continuam exportando CSV de 19 colunas
- ✅ Novo arquivo `discursivas.jsonl` só criado se houver discursivas

### Bloqueante?

**Não**: Item 8 é independente. Pode rodar paralelo ao Item 9.

---

## Item 10: Importação de Gabarito Oficial

### Objetivo

Permitir usuário upload de gabarito oficial (PDF ou CSV) para **validar** (não substituir) as respostas que Gemini/OpenAI já preencheu.

Fluxo:
1. Usuário upload: `gabarito_oficial.pdf` ou `gabarito_oficial.csv`
2. Parser: extrai respostas (A/B/C/D/E por questão)
3. Comparação: "IA disse A, gabarito diz B" → `status_validacao: revisar_ia`
4. Revisão humana: conferir qual está certo

**Não quebra nada**: gabarito é apenas outro input para validação.

### Problema Atual

- Usuário não sabe se "resposta_correta" que Gemini preencheu está correta
- Sem benchmark real, é confiança cega
- Sem forma sistemática de feedback ao Gemini

### Dados Utilizados

```python
# Já existe em QuestionRecord:
resposta_correta: str  # Preenchido por Gemini/OpenAI

# Novo:
resposta_gabarito_oficial: str    # Do arquivo importado
gabarito_match_status: str         # "match" | "mismatch" | "unknown"
gabarito_confidence: float         # Quantos % de match com gabarito
```

### Modelo de Entrada (`imports_plataforma/gabarito_*.{pdf,csv}`)

#### CSV Format

```csv
codigo_questao,banca,aplicacao,resposta_correta
ENEM_2024_DIA1_Q1,ENEM,ENEM_2024_DIA_1,B
ENEM_2024_DIA1_Q2,ENEM,ENEM_2024_DIA_1,C
UNICAMP_2026_F1_Q1,UNICAMP,UNICAMP_2026_F1,D
```

#### PDF Format (OCR + parser)

```
Gabarito ENEM 2024
Dia 1 - Ciências Naturais

Q1: B
Q2: C
Q3: A
...
```

### Modelo de Saída

**Em cada `QuestionRecord`**:

```python
resposta_correta: str                 # Original (de Gemini)
resposta_gabarito_oficial: str        # Importado
gabarito_match: bool                  # True se match
gabarito_match_log: str               # "IA=A, gabarito=B, MISMATCH"
status_validacao: str                 # Se mismatch: revisar_ia
```

### Plano de Implementação

#### Fase 1: Parser Gabarito (1 semana)

- [ ] Criar `src/provas_ai/gabarito_parser.py`
  - `parse_csv(file) → Dict[codigo_questao, resposta]`
  - `parse_pdf(file) → Dict[codigo_questao, resposta]` (OCR + regex)
- [ ] Testes com fixtures (ENEM, UNICAMP real)

#### Fase 2: Matching & Validação (1 semana)

- [ ] Criar `src/provas_ai/gabarito_validator.py`
  - `match_responses(extracted_questions, gabarito_dict) → ValidationReport`
  - Calcula: taxa de match, mismatches, incertezas
- [ ] Estender schema: campos novos `resposta_gabarito_oficial`, `gabarito_match_log`
- [ ] Atualizar `status_validacao`: se mismatch → `revisar_ia`

#### Fase 3: Integração CLI (1 semana)

- [ ] Novo comando: `provas_ai gabarito-validate --input questions.jsonl --gabarito gabarito_oficial.csv`
- [ ] Novo step em pipeline: após exportar questions.jsonl, oferecer validação com gabarito (opcional)

#### Fase 4: UI & Feedback (1-2 semanas)

- [ ] Frontend: upload de gabarito, visualizar mismatches
- [ ] Relatório de acurácia: "IA acertou 92% vs. gabarito oficial"
- [ ] Feedback loop: salvar mismatches em `audit/gemini_feedback.jsonl` para treinamento futuro

### Garantias de Não-Quebra

- ✅ Campos novos são opcionais
- ✅ Job sem gabarito importado funciona normalmente
- ✅ Gabarito é apenas entrada, não substitui revisão humana
- ✅ Histórico de mismatches fica auditável em `audit_log`

### Bloqueante?

**Sim, parcialmente**: Recomenda-se Item 8 estar 50% pronto (para saber que tipo de questão se valida). Mas pode rodar paralelo.

---

## Timeline Consolidado (Fase 4)

```
Semana 1-2: Item 7 Start (relatório)
  └─ Item 7 50%: Item 8 pode começar
     Semana 2-3: Item 8 Start (discursivas)
        └─ Item 8 50%: Item 10 pode começar
           Semana 3-5: Item 10 Start (gabarito)

Total: 5-6 semanas (paralelo)
```

---

## Checklist de Aprovação

Antes de começar Fase 4, confirmar:

- [ ] Item 9 (aprendizado por banca) está 50%+ implementado
- [ ] `banca_confidence_score` está sendo preenchido
- [ ] Job está salvando em `saida/jobs.sqlite` (Fase 1)
- [ ] Parser extrai multi-coluna corretamente (Fase 2)

---

## Próximos Passos

1. **Aprovação**: Usuário confirma estes planos (Item 7, 8, 10)
2. **Sequência**: Item 9 (80% completo antes de Item 7), depois paralelo 7→8→10
3. **Feedback**: Cliente valida relatório + fluxo discursivas antes de gabarito

---

**Assinado**: VS Code Copilot Agent  
**Data**: 2026-07-05T20:44:03Z
