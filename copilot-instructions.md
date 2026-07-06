---
name: provas-ai-workspace
description: "Workspace instructions for Provas AI ('PDF para CSV') project. Defines project structure, development workflows, and best practices for Python pipeline, Express server, PDF operations, and integration testing."
contributors:
  - Copilot AI Agent
tags:
  - provas-ai
  - python
  - typescript
  - pdf
  - workflow
---

# Provas AI Workspace Instructions

> **Antes de começar uma tarefa**, leia também `.github/copilot-instructions.md` — tem o estado atual do plano de melhorias em andamento (o que já foi feito nas Fases 1-2 pelo Codex, e o que falta nas Fases 3-4), pra não duplicar trabalho nem reescrever algo já resolvido.

**Provas AI** ("PDF para CSV") is a full-stack application that transforms exam PDFs into structured CSV records with AI enrichment.

## Quick Start

### Setup (First Time)

```bash
# Python pipeline
cd D:\PDF CSV
python -m venv .venv
.\.venv\Scripts\pip install -e .

# Express server
cd project
npm install
npm run build

# Verify installation
.\.venv\Scripts\python -m provas_ai --help
npm run build
```

### Run Tests

```bash
# Smoke test (5 seconds)
cd .agents\skills\run-provas-ai
node driver.mjs quick

# Full pipeline test (5-10 minutes)
node driver.mjs full "saida/ui_pdf/UNICAMP_2026_F1_PROVA.pdf" --pages 1 --start 3 --timeout 900
```

### Start Development

```bash
# Terminal 1: Python pipeline (watch mode)
cd D:\PDF CSV
.\.venv\Scripts\python -m provas_ai extract --input provas_brutas\UNICAMP_2026_F1_PROVA.pdf --output-dir saida\dev --enrich-ai

# Terminal 2: Express server
cd project
PORT=5177 npm start
# → http://localhost:5177
```

## Project Structure

```
D:\PDF CSV/
├── src/provas_ai/              # Python extraction & enrichment pipeline
├── project/                    # Express/TypeScript web UI & API
├── .agents/skills/             # Reusable workflow skills
│   ├── run-provas-ai/          # Smoke & integration tests
│   ├── python-pipeline/        # Python module reference
│   ├── express-server/         # Express module reference
│   └── pdf-inventory/          # PDF management reference
├── .agents/agents/             # Specialized development agents
│   ├── python-dev/             # Python pipeline debugging
│   ├── express-dev/            # Express server development
│   ├── pdf-ops/                # PDF inventory operations
│   └── integration-test/       # E2E testing & validation
├── provas_brutas/              # Production PDFs (organized)
├── vestibulares-pdfs/          # Source PDFs (as-downloaded)
├── saida/                      # Extraction outputs (temporary)
├── .env                        # API keys & config (local only, don't commit)
└── .venv/                      # Python virtualenv
```

## Development Workflows

### 1. Python Pipeline Development

**Use agent**: `python-dev`

```bash
# Debug extraction issue
@python-dev: "Why does ENEM 2024 extract 0 questions?"

# Improve AI enrichment
@python-dev: "Suggest prompt improvements for Gemini to better classify difficulty"

# Fix CSV export
@python-dev: "CSV is missing BOM header — fix exporter.py"
```

### 2. Express Server Development

**Use agent**: `express-dev`

```bash
# Add new endpoint
@express-dev: "Add POST /api/jobs/:jobId/reprocess endpoint"

# Fix bug
@express-dev: "Job status not updating in real-time — debug polling"

# Integrate service
@express-dev: "Add URL signing for Cloudinary secure preview"
```

### 3. PDF Inventory & Batch Operations

**Use agent**: `pdf-ops`

```bash
# Organize new exams
@pdf-ops: "Set up FUVEST_2025 exams in provas_brutas/"

# Audit inventory
@pdf-ops: "Show me all PDFs not yet extracted"

# Batch extract
@pdf-ops: "Extract all ENEM 2024 PDFs (first 5 pages, no AI)"
```

### 4. Testing & Validation

**Use agent**: `integration-test`

```bash
# Health check
@integration-test: "Run smoke test to verify all integrations"

# E2E test
@integration-test: "Run full pipeline test with UNICAMP F1"

# Regression
@integration-test: "Validate CSV export matches DUDAFARAGE template"
```

## Key Concepts

### Job State Lifecycle

```
pending → running → review → approved → published
                       ↓
                    rejected → abandoned
                       ↓
                     failed (error during extraction)
```

- **pending**: Job queued, awaiting processing
- **running**: Document AI → Gemini enrichment → CSV generation
- **review**: Manual review of extracted questions & image crops
- **approved**: User confirms questions & crops → Cloudinary publish
- **published**: CSV exported to `CSV_LOCAL_EXPORT_DIR` + local storage
- **failed**: Error in pipeline (check logs)
- **rejected**: User discards job
- **abandoned**: Stale job (not approved within timeout)

### CSV Template

All exports must match the **DUDAFARAGE platform** template:

```
codigo_questao;banca;aplicacao;categoria;subcategoria;assunto;competencia;habilidade;dificuldade;enunciado;texto_complementar_html;resolucao_html;imagem_url;alternativa_a;alternativa_b;alternativa_c;alternativa_d;alternativa_e;alternativa_correta
```

- **19 columns**, `;` separator
- **UTF-8 with BOM**
- Validation in `csv_enrich.py` + `csvProcessor.ts`

### Exam Banks Supported

- **ENEM**: Exame Nacional do Ensino Médio (official INEP PDFs)
- **UNICAMP**: Universidade Estadual de Campinas
- **FUVEST**: Fundação Universitária para o Vestibular
- **UNESP**: Universidade Estadual Paulista
- **PUC-SP**: Pontifícia Universidade Católica (São Paulo)
- **Mackenzie**: Universidade Mackenzie
- **ITA**: Instituto Tecnológico da Aeronáutica
- **UERJ**: Universidade do Estado do Rio de Janeiro

### Environment Variables

**Local setup** (never commit `.env`):

```bash
# Document AI (Google Cloud)
DOCUMENT_AI_PROJECT_ID=...
DOCUMENT_AI_PROCESSOR_ID=...
GOOGLE_APPLICATION_CREDENTIALS=%APPDATA%\gcloud\application_default_credentials.json

# Gemini (AI enrichment)
GEMINI_API_KEY=...
GEMINI_REQUESTS_PER_MINUTE=4

# OpenAI (fallback)
OPENAI_API_KEY=...

# Cloudinary (image hosting)
CLOUDINARY_CLOUD_NAME=...
CLOUDINARY_API_KEY=...
CLOUDINARY_API_SECRET=...

# Taxonomies (validation)
TAXONOMY_DIR=D:\PC\ANALISE2\outputs\taxonomias_admin

# CSV export (after approval)
CSV_LOCAL_EXPORT_DIR=C:\Users\fatto\OneDrive\Desktop\csv cru

# Server
PORT=5177
```

## Best Practices

### 1. Always Test Locally First

```bash
# Smoke test (no API calls)
node driver.mjs quick

# Then full test with real PDF
node driver.mjs full <pdf> --pages 1 --start 3
```

### 2. PDF Naming Convention

```
<BANK>_<YEAR>_<PHASE>_<DESCRIPTION>.pdf

Examples:
✓ UNICAMP_2026_F1_PROVA.pdf
✓ ENEM_2023_DIA_1_CN.pdf
✓ FUVEST_2025_1a_FASE.pdf
✗ unicamp_2026.pdf (lowercase)
✗ UNICAMP 2026 PROVA.pdf (spaces)
✗ prova.pdf (no metadata)
```

### 3. Check Logs for Debugging

Server logs live in:
- Console output (real-time)
- `saida/ui_pdf/<run>/logs.jsonl` (structured logs from job)
- `server-5177.log` (Express server logs)
- `server-5177.err.log` (server errors)

Look for these fields in job logs:
- `source`: "system" | "python" | "documentai" | "gemini" | "openai" | "cloudinary"
- `level`: "info" | "warn" | "error"
- `message`: Descriptive log text

### 4. Validate CSV Before Commit

Always verify export CSVs:

```bash
# Check header (should be 19 columns)
head -1 questoes_para_banco.csv | tr ';' '\n' | wc -l

# Check encoding (should have UTF-8 BOM)
file questoes_para_banco.csv

# Validate against template
python -c "
import csv
with open('questoes_para_banco.csv', encoding='utf-8-sig') as f:
    reader = csv.DictReader(f, delimiter=';')
    if len(reader.fieldnames) == 19:
        print('✓ CSV valid')
    else:
        print(f'✗ CSV has {len(reader.fieldnames)} columns, expected 19')
"
```

### 5. Document AI Rate Limits

- **1 page/request** (API limitation)
- **3-5 seconds per page** (typical latency)
- **Costly**: Only extract what you need (`--limit-pages N`)

### 6. Gemini Quota

- **4 requests/minute** (GEMINI_REQUESTS_PER_MINUTE)
- Each page's enrichment = 1-2 requests
- Full test on 3-page PDF = ~5-10 minutes
- **Never reduce timeout below 600 seconds**

## Troubleshooting

### "Node command not found"

Node.js 24+ is required but not installed. [Install Node.js](https://nodejs.org/).

```bash
node --version  # Should be v24+
```

### "Pipeline extracts 0 questions"

Check:
1. Is PDF multiple-choice? (Use `--require-multiple-choice`)
2. Does PDF have valid pages? (Try `--pages 1 --start 3`)
3. Is Document AI processor configured? (Check `.env`)
4. Check detailed logs: `node driver.mjs full ... --timeout 900`

### "CSV header doesn't match template"

Verify:
1. All 19 columns present
2. Separator is `;` (semicolon), not `,`
3. UTF-8 encoding with BOM

```bash
# Quick check
python -c "
import csv
with open('questoes_para_banco.csv', encoding='utf-8-sig') as f:
    cols = csv.DictReader(f, delimiter=';').fieldnames
    print(f'Columns: {len(cols)}')
    for col in cols: print(f'  - {col}')
"
```

### "Cloudinary upload fails"

Check:
1. Credentials in `.env` are correct
2. Image dimensions are reasonable (< 5MB)
3. Network connectivity to Cloudinary API

## Useful Commands

### Quick Checks

```bash
# Test .env configuration
python -c "import os; print(os.getenv('GEMINI_API_KEY', 'NOT SET'))"

# List all PDFs in provas_brutas
dir provas_brutas *.pdf

# Count extracted questions
find saida -name "questions.jsonl" -exec wc -l {} +

# Check server port availability
netstat -ano | findstr :5177
```

### Batch Operations

```bash
# Extract first page of all PDFs
for %f in (provas_brutas\*.pdf) do (
  .\.venv\Scripts\python -m provas_ai extract --input "%f" --output-dir saida\batch --limit-pages 1
)

# Merge all CSVs
copy /b saida\*\questoes_para_banco.csv saida\merged.csv

# Validate all extractions
.\.venv\Scripts\python -m provas_ai audit --input saida\*\questions.jsonl
```

## Related Documentation

- **Skills**: See `.agents/skills/*/SKILL.md`
- **Agents**: See `.agents/agents/*/AGENT.md`
- **Python CLI**: `.\.venv\Scripts\python -m provas_ai --help`
- **API Docs**: Embedded in `project/src/server.ts`
- **Template**: `project/template.csv` (export format)
- **Design Docs**: `docs/` directory

## Contributing

1. Create a feature branch
2. Make changes in feature/bug branch
3. Run smoke test (`driver.mjs quick`)
4. Run full test if modifying core logic
5. Create pull request with test results
6. Never merge to main without review

## Getting Help

- **Python errors**: Use `@python-dev` agent
- **Server/API issues**: Use `@express-dev` agent
- **PDF organization**: Use `@pdf-ops` agent
- **Testing/validation**: Use `@integration-test` agent
- **System/env issues**: Refer to this file or check `.env.example`

---

**Last Updated**: 2026-07-05
**Version**: 1.0.0
**Maintainer**: Copilot AI Agent
