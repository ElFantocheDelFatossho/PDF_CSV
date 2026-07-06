# 🎬 ORDEM DE EXECUÇÃO — Item 9, Fase 1

**Data**: 2026-07-05  
**Versão**: 1.0  
**Status**: 🔒 LOCKED (Aguardando aprovação)

---

## 📌 AVISOS IMPORTANTES

- ⚠️ **ESTE DOCUMENTO SÓ ATIVA APÓS APROVAÇÃO**
- 🔐 **Não comece sem confirmar "SIM" no formulário de aprovação**
- 📞 **Se tiver dúvida, pergunte antes de implementar**

---

## ✅ PRÉ-REQUISITOS (Checklist)

Antes de começar Fase 1, confirme:

- [ ] Usuário aprovou no `FORMULARIO_APROVACAO_ITEM9_FASE4.md`
- [ ] Node.js 18+ instalado (`node --version`)
- [ ] Python 3.9+ instalado (`python --version`)
- [ ] Branch criada: `git checkout -b feature/item9-aprendizado-banca`
- [ ] `.env` populado com chaves API (OpenAI, Gemini, etc.)
- [ ] Último `git pull` de `main`
- [ ] Sem mudanças locais não-commitadas

**Comando para verificar**:
```bash
node --version   # v18.0.0+
python --version # 3.9+
git status       # clean
```

---

## 🎯 Fase 1: SETUP (Dias 1-3)

### Objetivo

Criar estrutura base + testes passando com stubs.

### Arquivos a Criar

```
1. config/banca_patterns_v1.json
2. src/provas_ai/banca_rules_engine_v1.py
3. tests/fixtures/banca_learn_test_data.json
4. (Modificar) config/question.schema.json  [adicionar campos opcionais]
5. (Criar) docs/ITEM9_FASE1_SETUP_SUMMARY.md  [log de progresso]
```

### Passo 1.1: Criar `config/banca_patterns_v1.json`

**Arquivo novo**. Estrutura imutável (versão 1):

```json
{
  "version": "1.0.0",
  "metadata": {
    "created_at": "2026-07-06T09:00:00Z",
    "bancas_covered": ["ENEM", "UNICAMP", "UFMG", "FUVEST", "ITA"],
    "frozen_at_items_generated": 0,
    "next_version_threshold_accuracy": 0.95
  },
  "banca_patterns": {
    "ENEM": {
      "layout_signatures": [
        {
          "id": "enem_multi_col",
          "description": "Multi-coluna com enunciado acima",
          "heuristics": {
            "num_columns": 2,
            "column_width_ratio": 0.45,
            "text_above_column": true
          },
          "confidence_baseline": 0.88
        }
      ],
      "duplicate_keywords": ["veja figura", "confira imagem", "ver anexo"],
      "status_patterns": {
        "multipla_escolha": {
          "indicators": ["a)", "b)", "c)", "d)", "e)"],
          "block_pattern": 4,
          "confidence_baseline": 0.92
        }
      }
    },
    "UNICAMP": {
      "layout_signatures": [
        {
          "id": "unicamp_single_col",
          "description": "Uma coluna, enunciado comprido",
          "heuristics": {
            "num_columns": 1,
            "text_length_chars": 500,
            "has_figure": true
          },
          "confidence_baseline": 0.85
        }
      ],
      "duplicate_keywords": ["continuação", "próxima página"],
      "status_patterns": {
        "dissertativa": {
          "indicators": ["responda", "escreva", "justifique"],
          "block_pattern": 1,
          "confidence_baseline": 0.89
        }
      }
    }
  }
}
```

**Checklist**:
- [ ] JSON válido (validar em jsonlint.com)
- [ ] 5 bancas mínimo (ENEM, UNICAMP, UFMG, FUVEST, ITA)
- [ ] version sempre "1.0.0" enquanto estiver em v1
- [ ] Salvo em `config/banca_patterns_v1.json`

---

### Passo 1.2: Criar `src/provas_ai/banca_rules_engine_v1.py`

**Arquivo novo**. Shell completo com assinaturas:

```python
"""
banca_rules_engine_v1.py

Formalizes bank-specific learning patterns as:
- Dataset (banca_patterns_v1.json)
- Versioned engine (this file)
- Explicit confidence scores (0-100)

MIGRATION PATTERN:
v1 (advisory): Fills fields but doesn't change status_validacao
v2 (binding): Changes status_validacao if confidence >= 95%

Non-breaking: Coexists with existing parser.py
"""

import json
from dataclasses import dataclass
from typing import Optional, List, Dict, Tuple
from pathlib import Path
import logging

logger = logging.getLogger(__name__)

# ============================================================================
# DATA STRUCTURES
# ============================================================================

@dataclass
class LayoutPrediction:
    """Result of layout detection for a question."""
    predicted_layout: str  # e.g., "multi_col", "single_col"
    confidence_score: int  # 0-100
    reasoning: str  # Why this layout?
    banca: str  # Which bank pattern matched?

@dataclass
class DuplicateRiskPrediction:
    """Result of duplicate risk detection."""
    has_duplicate_risk: bool  # Is this question probably continuing?
    risk_score: int  # 0-100 (higher = more likely duplicate)
    reasoning: str
    matched_keywords: List[str]  # Which keywords triggered?

@dataclass
class StatusPrediction:
    """Result of status recommendation."""
    predicted_status: str  # e.g., "revisao_manual", "pronto", etc.
    confidence_score: int  # 0-100
    reasoning: str
    decision_log: Dict  # Audit trail

# ============================================================================
# ENGINE
# ============================================================================

class BancaLearnModel:
    """
    Bank-learning engine: predicts layout, duplicates, status.
    v1.0: Advisory (doesn't change status_validacao)
    v2.0: Binding (changes status_validacao if conf >= 95%)
    """

    def __init__(self, patterns_path: str = "config/banca_patterns_v1.json"):
        """Load bank patterns from JSON."""
        self.patterns_path = Path(patterns_path)
        self.patterns = self._load_patterns()
        self.version = "1.0"
        logger.info(f"BancaLearnModel v{self.version} loaded from {patterns_path}")

    def _load_patterns(self) -> Dict:
        """Load and parse banca_patterns_v1.json."""
        if not self.patterns_path.exists():
            logger.warning(f"Patterns file not found: {self.patterns_path}")
            return {}
        
        with open(self.patterns_path, 'r', encoding='utf-8') as f:
            patterns = json.load(f)
        
        logger.info(f"Loaded patterns for {len(patterns.get('banca_patterns', {}))} banks")
        return patterns

    # ========================================================================
    # PUBLIC METHODS (3 main predictions)
    # ========================================================================

    def predict_layout(
        self, 
        question_text: str, 
        banca_hint: Optional[str] = None
    ) -> LayoutPrediction:
        """
        Predict layout (single-column vs. multi-column, etc.).
        
        Args:
            question_text: Full question text
            banca_hint: Known banca if available (e.g., "ENEM", "UNICAMP")
        
        Returns:
            LayoutPrediction with confidence 0-100
        """
        # TODO: Implement heuristics
        # Phase 2
        pass

    def predict_duplicate_risk(
        self,
        question_text: str,
        banca_hint: Optional[str] = None
    ) -> DuplicateRiskPrediction:
        """
        Predict if this question is a continuation (duplicate risk).
        
        Looks for:
        - Keywords like "continued", "see figure", "etc."
        - Structural signs (too short, missing context)
        - Banca-specific patterns
        
        Returns:
            DuplicateRiskPrediction with risk_score 0-100
        """
        # TODO: Implement keyword + heuristic matching
        # Phase 2
        pass

    def predict_status(
        self,
        question_data: Dict,
        layout_prediction: Optional[LayoutPrediction] = None,
        duplicate_prediction: Optional[DuplicateRiskPrediction] = None
    ) -> StatusPrediction:
        """
        Main decision engine: recommend status based on layout + duplicates + banca patterns.
        
        In v1.0 (advisory), this does NOT change status_validacao.
        It only fills banca_predicted_status + banca_confidence_score.
        
        Args:
            question_data: Full question dict (from parser)
            layout_prediction: Pre-computed layout (optional)
            duplicate_prediction: Pre-computed duplicates (optional)
        
        Returns:
            StatusPrediction with recommended status + confidence
        """
        # TODO: Implement decision tree
        # Phase 2-3
        pass

    # ========================================================================
    # INTERNAL METHODS
    # ========================================================================

    def _get_banca_patterns(self, banca: str) -> Dict:
        """Retrieve patterns for a specific bank."""
        if not banca:
            return {}
        
        return self.patterns.get("banca_patterns", {}).get(banca, {})

    def _score_confidence(
        self, 
        baseline: float,
        adjustments: List[Tuple[str, float]]
    ) -> int:
        """
        Calculate final confidence score 0-100.
        
        Args:
            baseline: Base confidence from pattern (0-1)
            adjustments: List of (reason, delta) to apply
        
        Returns:
            int confidence 0-100
        """
        score = baseline
        for reason, delta in adjustments:
            score += delta
        
        score = max(0.0, min(1.0, score))  # Clamp to 0-1
        return int(score * 100)

    def _log_decision(
        self,
        decision_type: str,
        inputs: Dict,
        prediction: str,
        confidence: int,
        reasoning: str
    ) -> Dict:
        """Create audit trail for this decision."""
        return {
            "decision_type": decision_type,
            "inputs_hash": hash(str(inputs)),
            "prediction": prediction,
            "confidence": confidence,
            "reasoning": reasoning,
            "model_version": self.version,
            "timestamp": str(Path("__file__").stat().st_mtime)  # TODO: proper timestamp
        }

    # ========================================================================
    # UTILITY
    # ========================================================================

    def __repr__(self) -> str:
        return f"BancaLearnModel(v{self.version}, patterns={len(self.patterns)})"


# ============================================================================
# ENTRYPOINT (for testing)
# ============================================================================

if __name__ == "__main__":
    model = BancaLearnModel("config/banca_patterns_v1.json")
    print(f"Loaded: {model}")
    print("Phase 1 (Setup) complete — ready for Phase 2 (Logic)")
```

**Checklist**:
- [ ] Imports corretos
- [ ] 3 métodos públicos com TODO
- [ ] Dataclasses usadas (não dict raw)
- [ ] Docstrings completas
- [ ] Roda sem erro: `python -c "from provas_ai.banca_rules_engine_v1 import BancaLearnModel"`

---

### Passo 1.3: Criar `tests/fixtures/banca_learn_test_data.json`

**Arquivo novo**. Dados de teste com respostas esperadas:

```json
{
  "test_cases": [
    {
      "id": "enem_mc_001",
      "banca": "ENEM",
      "description": "Multi-choice ENEM question",
      "question_text": "Em qual das seguintes opções encontra-se...\n\na) Opção A\nb) Opção B\nc) Opção C\nd) Opção D\ne) Opção E",
      "expected_layout": "multi_col",
      "expected_layout_confidence_min": 85,
      "expected_duplicate_risk": false,
      "expected_duplicate_risk_score_max": 30,
      "expected_status": "pronto",
      "expected_status_confidence_min": 80
    },
    {
      "id": "unicamp_essay_001",
      "banca": "UNICAMP",
      "description": "Essay question UNICAMP",
      "question_text": "Explique os fatores que levaram à Revolução Francesa. Justifique sua resposta com exemplos históricos.",
      "expected_layout": "single_col",
      "expected_layout_confidence_min": 82,
      "expected_duplicate_risk": false,
      "expected_duplicate_risk_score_max": 20,
      "expected_status": "dissertativa",
      "expected_status_confidence_min": 85
    },
    {
      "id": "enem_cont_001",
      "banca": "ENEM",
      "description": "Question continuation (duplicate risk)",
      "question_text": "...continuação da questão anterior...",
      "expected_layout": "unknown",
      "expected_layout_confidence_min": 40,
      "expected_duplicate_risk": true,
      "expected_duplicate_risk_score_min": 75,
      "expected_status": "revisar_duplicata",
      "expected_status_confidence_min": 80
    }
  ]
}
```

**Checklist**:
- [ ] Mínimo 3 casos de teste (multi-choice, essay, continuation)
- [ ] expected_* fields definidos
- [ ] JSON válido

---

### Passo 1.4: Estender `config/question.schema.json`

**Modificação existente**. Adicione ao root:

```json
{
  "banca_confidence_score": {
    "type": "integer",
    "minimum": 0,
    "maximum": 100,
    "description": "v1: Confidence of banca-learning prediction (0-100). v2: Triggers auto-validation if >=95%.",
    "required": false,
    "default": null
  },
  "banca_predicted_status": {
    "type": "string",
    "enum": ["pronto", "revisao_manual", "dissertativa", "revisar_duplicata", null],
    "description": "v1: Recommended status from banca engine. v2: Used if confidence >=95%.",
    "required": false,
    "default": null
  },
  "banca_decision_log": {
    "type": "object",
    "description": "Audit trail: why did the model recommend this?",
    "properties": {
      "decision_type": {"type": "string"},
      "prediction": {"type": "string"},
      "confidence": {"type": "integer"},
      "reasoning": {"type": "string"},
      "model_version": {"type": "string"}
    },
    "required": false,
    "default": null
  }
}
```

**Checklist**:
- [ ] required: false (não quebra jobs antigos)
- [ ] Valores nulos como defaults
- [ ] Adicionado ao root do schema

---

### Passo 1.5: Criar Log de Progresso

**Arquivo novo**: `docs/ITEM9_FASE1_SETUP_SUMMARY.md`

Será preenchido ao fim de cada passo.

---

## 🧪 Fase 1: VALIDAÇÃO (Dia 4)

### Testes Básicos

```bash
# 1. Validar JSON
python -c "import json; json.load(open('config/banca_patterns_v1.json'))"

# 2. Importar engine
python -c "from provas_ai.banca_rules_engine_v1 import BancaLearnModel; m = BancaLearnModel()"

# 3. Rodar teste dummy
python -m pytest tests/test_banca_engine_v1.py -v

# 4. Schema válido
python -c "import json; json.load(open('config/question.schema.json'))"
```

### Expected Output

```
✅ JSON válido (patterns)
✅ BancaLearnModel importa
✅ Fixtures carregam
✅ Schema estendido, backward-compatible
```

---

## ✅ Fim de Fase 1: Entrada para Fase 2

Quando Fase 1 terminar:

1. **Branch**: `feature/item9-aprendizado-banca` com 4 commits:
   - "Create banca_patterns_v1.json"
   - "Create banca_rules_engine_v1.py (shell)"
   - "Create banca_learn_test_data.json"
   - "Extend question.schema.json with v1 fields"

2. **Tests**: Todos verdes (pytest)

3. **Size**: ~15 KB novo código

4. **Ready for**: Fase 2 (Implementar lógica em predict_layout, predict_status, etc.)

---

## 🎯 Fase 2: LÓGICA (Dias 5-10)

**Não comece até Fase 1 estar 100% verde.**

Será documento separado: `ITEM9_FASE2_LOGIC_SPEC.md`

---

## 📞 Suporte Durante Execução

Se ficar preso:

1. Revisar checklist acima
2. Pesquisar em `docs/ITEM9_PLANO_MIGRACAO_APRENDIZADO_BANCA.md`
3. Perguntar

---

**Documento Oficial: 2026-07-05T20:46:00Z**  
**Versão**: 1.0  
**Status**: 🔒 LOCKED (Ativa após aprovação)
