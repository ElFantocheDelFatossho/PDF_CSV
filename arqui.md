# Provas AI (V1) — Documentação Completa da Arquitetura (Frontend → Backend → Motor Python)

> Documento único e exaustivo do projeto V1 (`D:\PDF CSV`), do clique do usuário no navegador até a linha final do CSV exportado. Objetivo: servir de contexto completo para colar no Google AI Studio. **A última seção contém a instrução de adaptação** — o que deve ser reconstruído usando só recursos nativos do AI Studio/Gemini.

---

## 1. O que o produto faz

Pega um PDF de prova (ENEM, vestibular, concurso) e devolve um **CSV pronto para importar numa plataforma educacional**, com cada questão estruturada em: código único, enunciado, texto de apoio, alternativas A-E, resposta correta, taxonomia (categoria/disciplina/assunto/competência/habilidade), dificuldade, resolução explicada e URLs de imagens associadas.

Existem **três formas de operar** o mesmo motor:
1. **Interface web** (navegador) — upload de PDF, acompanhamento em tempo real, revisão humana antes de publicar.
2. **CLI Python** direto (`provas-ai extract ...`) — uso em lote/scripts.
3. **GUI desktop Qt** (`provas-ai-gui` / `PDF para CSV.exe`) — uso local sem navegador.

Este documento foca nas camadas 1 e 3 do diagrama abaixo, que são as que a interface web usa.

---

## 2. Diagrama de camadas

```
┌───────────────────────────────────────────────────────────────────┐
│ CAMADA 1 — FRONTEND (project/public/)                             │
│ HTML + CSS + JS vanilla (sem framework, sem build step)           │
│ index.html · app.js (2421 linhas) · styles.css (1572 linhas)      │
└───────────────────────────┬─────────────────────────────────────────┘
                            │ fetch() — REST JSON / multipart/form-data
                            │ polling a cada 1000ms em /api/jobs/:id
┌───────────────────────────▼─────────────────────────────────────────┐
│ CAMADA 2 — SERVIDOR WEB (project/src/, Express 5 + TypeScript)     │
│ server.ts (1916 linhas) orquestra rotas, jobs, SQLite, subprocess  │
└───────────────────────────┬─────────────────────────────────────────┘
                            │ spawn de processo filho (python.exe -m provas_ai)
┌───────────────────────────▼─────────────────────────────────────────┐
│ CAMADA 3 — MOTOR PYTHON (src/provas_ai/, ~10.100 linhas, 26 arqs) │
│ PDF → parsing → IA (extração+enriquecimento) → validação → export │
└───────────────────────────┬─────────────────────────────────────────┘
                            │
        ┌───────────────────┼────────────────────┐
        ▼                   ▼                    ▼
   Google Gemini        OpenAI (fallback)   Google Document AI
   (extração+enrich)    (fallback)          (OCR nuvem, opcional)
        │                                          │
        ▼                                          ▼
   Cloudinary (upload de imagens)          Tesseract (OCR local, reforço)
```

---

## 3. FRONTEND — explicação completa

### 3.1 Arquivos

| Arquivo | Linhas | Papel |
|---|---|---|
| `project/public/index.html` | 498 | Shell HTML único (SPA) |
| `project/public/app.js` | 2.421 | Toda a lógica de interface |
| `project/public/styles.css` | 1.572 | Design system completo |
| `project/public/vendor/lucide/lucide.min.js` | — | Biblioteca de ícones SVG (local, 402KB, sem CDN) |
| `project/public/theme/`, `project/public/brand/` | — | Logo, paleta, imagens de marca |

**Sem framework** (não usa React/Vue/Angular), **sem bundler** (não usa Webpack/Vite/Rollup) — é tudo servido como está pelo Express (`express.static`).

### 3.2 Estado da aplicação (dentro de `app.js`)

Um único objeto global `state` guarda tudo:
```javascript
const state = {
  pdfFile: null,              // File nativo selecionado
  currentJobId: "",           // UUID do job em andamento
  currentJob: null,           // Objeto job completo (espelha o backend)
  currentCsv: "",             // Conteúdo do CSV já gerado
  currentCsvFilename: "questoes_para_banco.csv",
  pollTimer: 0,                // ID do setInterval de polling
  reviewVisible: true,
  cropEditor: null,            // Estado do editor de recorte de imagem
  questionChecks: {},          // Quais questões já foram marcadas "prontas"
  questionEditor: null,        // Estado do modal de edição de questão
  csvQuestions: [],            // Array de questões carregadas na tabela
  patternVisualExamples: [],   // Exemplos visuais de treino de banca
  taxonomyReal: null,          // Cache da taxonomia carregada da API
  // ... mais alguns campos de UI
};
```

No boot, **134 elementos DOM são cacheados** em um objeto `elements` (evita `querySelector` repetido a cada interação).

### 3.3 Layout da página (3 blocos)

```
┌─────────────────────────────────────────────┐
│ TOPBAR: logo + título + pills de status      │
│ (Cloudinary / Document AI / Gemini / OpenAI) │
└─────────────────────────────────────────────┘
┌───────────────────────┬───────────────────────┐
│ PAINEL DE INTAKE       │ PAINEL DE OBSERVABIL. │
│ - dropzone de PDF      │ - grid de status de   │
│ - inputs de página     │   cada serviço        │
│   inicial/limite       │ - log de eventos      │
│ - botão "Gerar CSV"    │   (cronológico)       │
│ - passos do workflow   │                       │
│ - barra de progresso   │                       │
│ - métricas (3 colunas) │                       │
│ - preview do CSV       │                       │
│ [oculto até terminar]: │                       │
│  - painel de revisão   │                       │
│  - tabela de questões  │                       │
│  - revisão por página  │                       │
└───────────────────────┴───────────────────────┘
┌─────────────────────────────────────────────┐
│ MODAIS (overlay):                            │
│ 1. Editor de recorte de imagem (crop)        │
│ 2. Editor de questão (formulário completo)   │
│ 3. Treinador de padrão de banca               │
└─────────────────────────────────────────────┘
```

CSS grid: `grid-template-columns: minmax(520px, 1fr) minmax(380px, 0.64fr)`.

### 3.4 Upload de PDF — mecânica exata

1. `<input type="file" accept="application/pdf,.pdf">` dentro de um `<label class="dropzone">`.
2. `bindDropzone()` registra `dragover`/`dragleave`/`drop` para feedback visual (classe `.dragging`) e captura o arquivo solto.
3. Arquivo vira `state.pdfFile` (objeto `File` nativo do navegador).
4. Ao clicar "Gerar CSV":
   ```javascript
   const formData = new FormData();
   formData.append("pdf", state.pdfFile);
   if (startPageInput.value) formData.append("startPage", ...);
   if (limitPagesInput.value) formData.append("limitPages", ...);
   fetch("/api/pdf-jobs", { method: "POST", body: formData });
   ```
5. Servidor responde com `{ id, status: "queued" }`.
6. Cliente inicia `window.setInterval(pollJob, 1000)`.

### 3.5 Todas as rotas que o frontend consome

| Método | Rota | O que faz na UI |
|---|---|---|
| GET | `/api/status` | Preenche os 4 pills de status (Cloudinary/DocAI/Gemini/OpenAI) |
| POST | `/api/pdf-jobs` | Cria o job, inicia o processamento |
| GET | `/api/jobs/:id` | Poll de progresso — atualiza barra, logs, métricas |
| POST | `/api/jobs/:id/cancel` | Cancela job em andamento |
| GET | `/api/jobs/:id/review` | Carrega resumo de validação (quantas auto_valid, needs_review, etc.) |
| GET | `/api/jobs/:id/questions` | Carrega todas as questões pra tabela de revisão |
| GET | `/api/jobs/:id/questions/:code` | Carrega uma questão específica pro modal de edição |
| PATCH | `/api/jobs/:id/questions/:code` | Salva edição manual de uma questão |
| GET | `/api/jobs/:id/editor/:index` | Abre editor de recorte pra uma imagem |
| POST | `/api/jobs/:id/add-image` | Anexa nova imagem a uma questão |
| POST | `/api/jobs/:id/recrop` | Salva novas coordenadas de recorte |
| POST | `/api/jobs/:id/remove-image` | Remove imagem de uma questão |
| GET | `/api/jobs/:id/download` | Baixa o CSV final (fallback se não estiver em cache no cliente) |
| POST | `/api/jobs/:id/publish` | Publica: finaliza CSV + sobe imagens aprovadas |
| GET | `/api/jobs/:id/page-image/:page` | Imagem da página pra revisão visual |
| GET | `/api/jobs/:id/review-image/:index` | Imagem de um item específico de revisão |
| GET/POST | `/api/banca-patterns[...]` | CRUD do padrão aprendido por banca (+ upload de imagens de treino) |
| POST | `/api/vision/ocr` | Roda OCR via Google Vision sobre uma imagem |
| GET | `/api/review-statuses` | Catálogo de status possíveis (pra exibir badges) |

### 3.6 Jornada completa do usuário

```
1. SELECIONAR PDF → dropzone ou clique
2. GERAR → upload multipart, job criado, polling começa
3. PROCESSANDO → barra de progresso 0%→100%, logs aparecem em tempo real
   (o backend está rodando o motor Python: Document AI/parser/Gemini/Vision)
4. REVISÃO PRONTA (status "review") →
   - tabela com todas as questões carrega
   - usuário pode: marcar como pronta (checkbox), editar texto/alternativas,
     adicionar/recortar imagem, revisar página a página, treinar padrão de banca
5. REVISAR PADRÃO DE BANCA (opcional) →
   carrega/edita regras específicas daquela banca examinadora, salva exemplos visuais
6. PUBLICAR → finaliza CSV, sobe imagens aprovadas pro Cloudinary
7. BAIXAR CSV → download client-side (Blob + ObjectURL) com BOM UTF-8,
   ou fallback pra rota /download se não estiver em cache
```

### 3.7 Modais em detalhe

- **Editor de recorte (crop)**: canvas com handles de redimensionamento arrastáveis, permite recortar região de uma imagem extraída ou desenhar novo recorte a partir da página rasterizada.
- **Editor de questão**: formulário completo — enunciado, texto complementar, 5 alternativas, resposta correta, taxonomia, dificuldade — tudo editável manualmente antes de publicar.
- **Treinador de padrão de banca**: interface pra ensinar o sistema como aquela banca formata questões (marcadores de número/alternativa, regras de imagem), com upload de exemplos visuais.

### 3.8 Estrutura de dados que o frontend recebe (objeto Job)

```typescript
{
  id: string,                 // UUID
  status: "queued"|"running"|"review"|"publishing"|"completed"|"failed",
  progress: number,            // 0-100
  filename: string,
  logs: [{ id, at, source, level, message, detail? }],
  result?: {
    csvPreview: string, csv: string, csvReady: boolean, runDir: string,
    reviewSummary: {...}, reviewItems: [{ codigo_questao, enunciado,
      alternativas, resposta_correta, imagem_cloudinary, review_status, issues }],
    audit: {...}
  },
  error?: string
}
```

### 3.9 Design system (CSS)

- Tema escuro: `--bg:#0b1117`, `--panel:#0f2e2d`, `--accent:#16c6b3` (teal), `--gold:#d4af37`, `--rose:#ef5c6c` (erro).
- Fonte: Inter, tamanho base 0.92rem.
- Estados via classe: `.ready`, `.error`, `.active`, `.done`, `.dragging`, `.disabled`.

---

## 4. SERVIDOR WEB (Express + TypeScript) — explicação completa

### 4.1 Arquivos

| Arquivo | Papel |
|---|---|
| `server.ts` (1.916 linhas) | Servidor principal — todas as rotas REST, middleware, static serving |
| `pdfExtractor.ts` | Aciona o motor Python (spawn de subprocesso) e interpreta o resultado |
| `csvProcessor.ts` | Manipulação de CSV do lado Node (leitura/escrita auxiliar) |
| `documentAiClient.ts` | Cliente HTTP pro Google Document AI |
| `geminiPdfExtractor.ts` | Chamada direta ao Gemini a partir do Node (caminho alternativo/redundante ao Python) |
| `vision.ts` | Cliente Google Vision API (OCR sob demanda) |
| `cloudinaryConfig.ts` | Configuração do SDK Cloudinary |
| `cloudinaryPdfAssets.ts` | Upload/gestão de imagens extraídas |
| `bancaPatterns.ts` | Leitura/escrita dos padrões de banca (espelha `banca_patterns.py` do lado Python) |
| `jobStore.ts` | Persistência de jobs — grava e lê de `saida/jobs.sqlite` |
| `reviewStatus.ts` | Lógica de status de validação (badges, contagens) |
| `taxonomyReal.ts` | Carrega taxonomia (categorias/competências) pro frontend |
| `env.ts` | Carregamento centralizado de variáveis de ambiente (`dotenv`) |

### 4.2 Ciclo de vida de um job (máquina de estados)

```
queued → running → review → publishing → completed
                       ↘ (se cancelado ou erro) → failed
```

- **queued**: job criado, aguardando o processo Python iniciar.
- **running**: subprocesso Python ativo, logs sendo capturados e anexados ao job (stdout/stderr → `job.logs`).
- **review**: extração terminou, aguardando aprovação humana (frontend mostra tabela de questões).
- **publishing**: usuário clicou "publicar" — servidor finaliza CSV e sobe imagens aprovadas.
- **completed**: CSV pronto para download.
- **failed**: erro em qualquer etapa, com `error` e `errorStatus` preenchidos.

### 4.3 Como o servidor aciona o Python

`pdfExtractor.ts` faz **spawn de processo filho** chamando o Python (`PYTHON_CMD`, normalmente `.venv\Scripts\python.exe`) executando o módulo `provas_ai` com os argumentos equivalentes ao CLI (`extract --input <pdf> --output-dir <dir> ...`). stdout/stderr são capturados linha a linha e viram entradas de log no job (visíveis em tempo real no frontend via polling).

### 4.4 Persistência

- **`saida/jobs.sqlite`** (SQLite, ~4.3MB no momento da auditoria) — guarda todos os jobs (histórico, status, resultado serializado).
- Sem outro banco relacional — todo o resto é arquivo (JSONL, CSV, JSON).

### 4.5 Arquivos estáticos servidos

```typescript
app.use(express.static(publicDir));                    // / → public/*
app.use("/vendor/lucide", express.static(lucideDir));   // ícones (node_modules)
app.use("/brand", express.static(brandDir));            // assets de marca
// fallback SPA: qualquer rota não-API → index.html
```

### 4.6 Build e execução

- `npm run dev` → `ts-node src/server.ts` (desenvolvimento, sem build).
- `npm run build` → `tsc` (compila `src/*.ts` → `dist/*.js`, sem bundler, 1 arquivo por 1 arquivo).
- `npm start` → `node dist/server.js` (produção).
- `npm test` → `tsc && vitest run`.
- Candidato a deploy serverless: `project/vercel.json` (`buildCommand: pnpm run build`).

---

## 5. MOTOR PYTHON (`src/provas_ai/`) — explicação completa

### 5.1 Pontos de entrada (CLI)

```bash
provas-ai extract --input PDF --output-dir DIR [--extract-ai] [--enrich-ai]
provas-ai enrich --input JSONL --output-dir DIR
provas-ai inventory --root PDF_DIR --output CSV
provas-ai audit --input JSONL --output JSON
provas-ai publish-review --output-dir DIR
provas-ai check-secrets
provas-ai-gui        # GUI desktop Qt6
```
Também acessível como `python -m provas_ai <comando>`.

### 5.2 Todos os módulos, um por um

| Arquivo | O que faz, em detalhe |
|---|---|
| `cli.py` (1.769 linhas) | Orquestrador central. Cada comando (`extract`, `enrich`, `inventory`, `audit`, `publish-review`) é uma função `cmd_*` que encadeia: abrir PDF → parsear → (opcional) IA → validar → exportar. Contém toda a lógica de filtragem/merge de questões. |
| `models.py` | Define `QuestionRecord` (a questão em si, ~20 campos) e `AssetRecord` (uma imagem/diagrama extraído), ambos `@dataclass`. |
| `parser.py` | O coração da extração de texto. Abre o PDF com PyMuPDF (`open_pdf_document`), escaneia páginas (`scan_pdf_pages`), detecta números de questão e alternativas via regex (`QUESTION_RE`, `ALT_RE`), monta os `QuestionRecord`. Tem **dois caminhos de parsing concorrentes**: um por ordem de layout (colunas) e outro por ordem de texto puro — o sistema escolhe o que produz mais questões válidas. |
| `document_ai.py` | Envia o PDF pro Google Document AI (OCR em nuvem) via REST, autenticando com ADC ou `gcloud` CLI. Se falhar ou não estiver configurado, cai silenciosamente pro parser PyMuPDF. |
| `ai_extract.py` | Extração via **visão computacional**: rasteriza páginas em imagem, manda pro Gemini/OpenAI com um schema JSON estrito (`AI_EXTRACT_SCHEMA`), recebe de volta `numero_original`, `enunciado`, `alternativas`, `tem_imagem`. |
| `ai_enrich.py` (600+ linhas) | Pega questões já extraídas e enriquece via IA: `categoria`, `subcategoria`, `assunto`, `competencia`, `habilidade`, `dificuldade`, `alternativa_correta`, `resolucao_html`. Usa few-shot prompting, rate limiter thread-safe (`_SlidingWindowRateLimiter`), aplica overrides manuais por hash da questão. |
| `openai_provider.py` | Cliente OpenAI — `generate_json_from_text`, `generate_json_from_image` (base64), com fallback se `json_schema` não for suportado pelo modelo. |
| `gemini_fallback.py` | Utilitário standalone pra chamar Gemini diretamente (uso manual/debug, não integrado ao fluxo principal do CLI). |
| `assets.py` (400+ linhas) | Extrai imagens nativas e vetoriais do PDF (`page.get_images()`, `page.get_drawings()`), rasteriza páginas quando necessário, faz upload pro Cloudinary (`maybe_upload_cloudinary`). Tem heurísticas pra detectar fórmulas matemáticas/químicas (pra não tratar como "precisa de imagem"). |
| `exporter.py` (500+ linhas) | Gera o CSV final (`write_platform_csv`, 19 colunas) e o JSONL (`write_questions_jsonl`). Faz reparo de encoding (mojibake), tradução de símbolos matemáticos/gregos pra ASCII, marca códigos duplicados. |
| `csv_enrich.py` | Pega um CSV já existente e roda o enriquecimento de IA por cima (útil pra reprocessar sem re-extrair do PDF). |
| `review.py` (200+ linhas) | Gera o manifesto HTML de revisão pré-export, composita múltiplas imagens numa questão, publica assets aprovados no passo final. |
| `audit.py` | Gera relatório JSON de qualidade: completude, taxa de imagens associadas, inconsistências de taxonomia. |
| `banca_patterns.py` / `banca_rules_engine_v1.py` | Aprendizado (semi-manual) de padrões por banca examinadora — como cada banca formata número de questão, alternativas, quantas imagens costuma ter. Carrega de `config/banca_patterns/*.json`. |
| `taxonomy.py` (500+ linhas) | Catálogo de categorias/disciplinas/competências/habilidades — carrega de `config/taxonomia_real/*.csv` ou de um JSON administrativo mais novo. Infere banca/aplicação a partir do nome do arquivo/caminho. |
| `utils.py`, `codes.py`, `statuses.py`, `inventory.py`, `secrets_check.py` | Utilitários: leitura de CSV multi-encoding, hash SHA1, geração de código de questão, enum de status de validação, inventário de PDFs, checagem de credenciais configuradas. |
| `gui.py` / `qt_gui.py` | GUI desktop alternativa (PySide6/Qt6) — mesmo motor, interface local sem navegador. |

### 5.3 Pipeline completo, passo a passo

```
PDF de entrada
 │
 ├─ 1. ABERTURA — PyMuPDF abre o arquivo; erros de corrupção/senha
 │     levantam PdfUnprocessableError
 │
 ├─ 2. EXTRAÇÃO DE ASSETS — imagens nativas, desenhos vetoriais,
 │     rasterização de página inteira quando necessário;
 │     upload opcional pro Cloudinary
 │
 ├─ 3. EXTRAÇÃO DE QUESTÕES — três caminhos possíveis, escolhidos
 │     por configuração/disponibilidade:
 │
 │     (A) Google Document AI + parser de texto marcado
 │         → HTTP pro Document AI → texto marcado → parser
 │
 │     (B) Parser PyMuPDF puro (padrão/fallback)
 │         → regex de número de questão + alternativas
 │         → dois sub-caminhos: layout-order vs text-order,
 │           escolhido pelo que tiver maior taxa de validade
 │
 │     (C) Visão computacional (Gemini/OpenAI), se --extract-ai
 │         → rasteriza página → manda imagem + prompt →
 │           recebe JSON estruturado
 │
 ├─ 4. VALIDAÇÃO/FILTRAGEM — mantém só múltipla escolha A-D/E;
 │     rejeita discursivas; marca ambíguas para revisão
 │
 ├─ 5. ENRIQUECIMENTO IA (opcional, --enrich-ai) —
 │     taxonomia + resposta correta + resolução explicada,
 │     com fallback de provedor (Gemini ↔ OpenAI) e rate limiting
 │
 ├─ 6. ASSOCIAÇÃO DE IMAGENS — casa cada asset com a questão certa
 │     por bounding box (posição na página)
 │
 └─ 7. EXPORT —
       questions.jsonl / questions_enriched.jsonl
       questoes_para_banco.csv (19 colunas, ; delimitado, UTF-8-sig)
       assets_manifest.csv
       audit.json
       review/index.html (manifesto de revisão)
```

### 5.4 Regras de parsing (regex) em detalhe

- **`QUESTION_RE`**: detecta marcadores de início de questão (ex. "Questão 113", "01.", etc., variando por banca).
- **`ALT_RE`**: detecta alternativas — tem **dois grupos de captura**: um baseado em delimitador (`A)`, `A.`, `A-`) e outro baseado em espaçamento (`A   texto`). O segundo grupo é ambíguo porque pode confundir com rótulos de eixo de gráfico/figura (ex. um "A" solto ao lado de uma imagem) — por isso o sistema exige um comprimento mínimo de valor pra aceitar esse tipo de match como alternativa real.
- **Dois caminhos de chunking**: `_layout_question_chunks()` (usa blocos de texto com coluna/posição do PyMuPDF, ordenados por `(coluna, y, x)` — essencial pra PDFs de duas colunas) e `split_question_chunks_with_pages()` (concatena todo o texto da página em ordem linear e aplica regex). O sistema decide qual caminho usar avaliando qual produz mais questões estruturalmente válidas.

### 5.5 Prompt de extração (Gemini/OpenAI) — o que ele pede

- Identificar questões de múltipla escolha numa imagem de página.
- Extrair: número original, enunciado, texto complementar (contexto compartilhado), 5 alternativas, flag `tem_imagem`.
- Regras explícitas no prompt: não assumir formato ENEM (funcionar pra qualquer banca), tratar layout de duas colunas sem misturar questões adjacentes, transcrever equações químicas/matemáticas simples em ASCII em vez de marcar como "precisa de imagem", só marcar `tem_imagem=true` pra gráficos/diagramas/fotos genuinamente visuais.

### 5.6 Prompt de enriquecimento — o que ele pede

- Classificar a questão (categoria/subcategoria/assunto/competência/habilidade/dificuldade).
- Determinar a alternativa correta.
- Escrever uma resolução em HTML simples.
- Retornar `confianca` (0-1).
- Inclui exemplo few-shot fixo no prompt (`_FEW_SHOT_EXAMPLE`) pra guiar o formato de saída.
- Overrides manuais (`config/answer_overrides.json`, chave = hash SHA1 do texto de origem) sobrescrevem a resposta da IA quando um humano já corrigiu aquela questão antes.

### 5.7 Fallback de provedor de IA

```
Ordem configurável via AI_ENRICH_PROVIDERS (ex.: "openai,gemini")
 1. Tenta o primeiro provedor da lista
 2. Se der erro 429/500/503 → marca provedor "saturado" temporariamente
 3. Cai pro próximo da lista
 4. Retry progressivo em cada tentativa: 20s → 45s → 90s
 5. Rate limiter de janela deslizante (_SlidingWindowRateLimiter) evita
    estourar o limite de requisições por minuto de cada provedor
```

### 5.8 Formato exato do CSV de saída

```
codigo_questao;banca;aplicacao;categoria;subcategoria;assunto;competencia;
habilidade;dificuldade;enunciado;texto_complementar_html;resolucao_html;
imagem_url;alternativa_a;alternativa_b;alternativa_c;alternativa_d;
alternativa_e;alternativa_correta
```
Delimitador `;`, encoding UTF-8 com BOM (compatibilidade com Excel). `imagem_url` pode conter múltiplas URLs separadas por `;`.

### 5.9 Formato exato do JSONL (`QuestionRecord`)

```python
codigo_questao: str
banca: str
aplicacao: str
arquivo_origem: str
pagina: int
numero_original: str
enunciado: str
alternativas: dict[str, str]           # {"A": "...", "B": "..."}
texto_complementar: str
tem_imagem: bool
resposta_correta: str
resolucao_html: str
imagem_url: list[str]
alternativas_imagem: dict[str, str]    # imagens específicas por alternativa
tipo: str = "multipla_escolha"
hash_origem: str                       # SHA1 do texto extraído
status_validacao: str                  # auto_valid | needs_review | bloqueio_revisao | invalid | codigo_duplicado
taxonomia_area: str
taxonomia_disciplina: str
taxonomia_assunto: str
competencia: str
habilidade: str
dificuldade: str
tags: str
observacoes: str                       # notas automáticas de por que foi rejeitada/marcada
bbox: list[float]                      # [x0,y0,x1,y1] em coordenadas do PDF
page_width: float
page_height: float
layout_column: int
```

### 5.10 Tratamento de erros

- `PdfUnprocessableError` — PDF corrompido, vazio ou protegido por senha.
- `DocumentAiUnavailable` — configuração ausente ou falha de autenticação → cai pro PyMuPDF sem interromper o pipeline.
- Reparo de encoding em cascata: `utf-8-sig → utf-8 → cp1252 → latin-1` (corrige mojibake tipo "Ã£" no lugar de "ã").
- Observações automáticas anexadas por questão: `"rejeitada_csv: nao e multipla escolha A-D"`, `"duplicata_ambigua_revisar: numero N tambem detectado em outra pagina"`, `"imagem da pagina bloqueada: sem correspondencia segura"`.

---

## 6. Configuração e dados de referência (`config/`)

| Arquivo/Pasta | Conteúdo detalhado |
|---|---|
| `csv_columns.json` | Define a ordem exata das 19 colunas do CSV final |
| `banca_patterns/enem.json`, `fuvest.json`, `unicamp.json`, `uerj.json`, `ufjf_pism.json` | Um arquivo por banca: como ela marca número de questão, como marca alternativa, regras de imagem/layout, exemplos de referência (inclusive imagens em `banca_patterns/assets/`) |
| `taxonomia_real/01_bancas_aplicacoes.csv` | Lista de bancas × aplicações (ex. "ENEM" × "2020 PV D2") |
| `taxonomia_real/02_taxonomias_categoria_subcategoria_assunto.csv` | Árvore de disciplina → assunto |
| `taxonomia_real/03_competencias_habilidades.csv` | Competências e habilidades (nomenclatura tipo ENEM) |
| `taxonomia_real/bancas_taxonomias_admin.json` | Export JSON consolidado de tudo acima (usado como fonte mais nova) |
| `answer_overrides.json` | Correções manuais de resposta, indexadas por `hash_origem` |
| `review_statuses.json` | Descrição textual de cada status de validação possível |
| `question.schema.json` | JSON Schema pra validar um `QuestionRecord` |
| `layout_detection.schema.json` | JSON Schema pras regras de detecção de layout (usado no manifesto) |

---

## 7. Variáveis de ambiente — o que cada uma controla

| Variável | Pra que serve |
|---|---|
| `AI_PROVIDER` | Provedor padrão de IA (`gemini` ou `openai`) pra extração via visão |
| `AI_ENRICH_PROVIDERS` | Ordem de fallback pro enriquecimento (ex. `openai,gemini`) |
| `GEMINI_API_KEY` | Credencial da API Gemini |
| `GEMINI_MODEL` | Qual modelo Gemini usar (ex. flash-lite) |
| `GEMINI_WORKERS` | Quantas threads processam em paralelo |
| `GEMINI_REQUESTS_PER_MINUTE` | Teto de requisições/min pro rate limiter |
| `GEMINI_TIMEOUT_SECONDS` | Timeout de cada chamada |
| `GEMINI_RETRY_DELAYS_SECONDS` | Lista de delays de retry progressivo (ex. `20,45,90`) |
| `OPENAI_API_KEY` | Credencial da API OpenAI |
| `OPENAI_MODEL` | Modelo OpenAI usado como fallback |
| `OPENAI_WORKERS` / `OPENAI_REQUESTS_PER_MINUTE` / `OPENAI_TIMEOUT_SECONDS` | Equivalentes ao Gemini, pro OpenAI |
| `CLOUDINARY_CLOUD_NAME` / `CLOUDINARY_API_KEY` / `CLOUDINARY_API_SECRET` | Credenciais de upload de imagem |
| `CLOUDINARY_FOLDER` | Pasta destino no Cloudinary |
| `TESSDATA_PREFIX` | Caminho dos dados de idioma do Tesseract (OCR local) |
| `TESSERACT_CMD` | Caminho do executável do Tesseract |
| `DOCUMENTAI_PROJECT_ID` / `DOCUMENTAI_LOCATION` / `DOCUMENTAI_PROCESSOR_ID` | Configuração do processador Google Document AI |
| `GOOGLE_SERVICE_ACCOUNT_JSON` / `GOOGLE_APPLICATION_CREDENTIALS_JSON` | Credenciais de conta de serviço Google |
| `PYTHON_CMD` | Caminho do interpretador Python usado pelo servidor Node pra chamar o motor |
| `PROVAS_AI_OUTPUT_DIR` | Diretório raiz de saída (`saida/`) |
| `TAXONOMY_DIR` | Caminho externo de onde a taxonomia administrativa é importada |
| `CSV_LOCAL_EXPORT_DIR` | Pasta local de export adicional do CSV |

> Valores reais ficam em `.env` / `project/.env` (não incluídos aqui por segurança).

---

## 8. Persistência — todo arquivo gerado, o que é e onde fica

| O quê | Formato | Caminho |
|---|---|---|
| Estado de jobs do servidor web | SQLite | `saida/jobs.sqlite` |
| Questões cruas extraídas | JSONL | `<output_dir>/questions.jsonl` |
| Questões após enriquecimento IA | JSONL | `<output_dir>/questions_enriched.jsonl` |
| Questões publicadas (após revisão humana) | JSONL | `<output_dir>/questions_published.jsonl` |
| CSV pronto pra importar na plataforma | CSV `;` UTF-8-sig | `<output_dir>/questoes_para_banco.csv` |
| CSV antes do enriquecimento IA | CSV | `<output_dir>/questoes_para_banco_bruto.csv` |
| Inventário de imagens/diagramas extraídos | CSV | `<output_dir>/assets_manifest.csv` |
| Regras de layout detectadas (pra overlay visual) | JSON | `<output_dir>/layout_manifest.json` |
| Relatório de qualidade/completude | JSON | `<output_dir>/audit.json` |
| Manifesto de revisão humana | HTML + JSON | `<output_dir>/review/` |
| Imagens extraídas localmente | PNG/JPG | `<output_dir>/assets/` (+ espelho no Cloudinary) |

---

## 9. Scripts de automação (`scripts/`)

| Script | Função |
|---|---|
| `abrir_interface.ps1` / `.bat` | Abre a GUI desktop Qt |
| `configurar_segredos.ps1` | Setup interativo de credenciais (preenche `.env`) |
| `start_app_instance.ps1` / `stop_app_instance.ps1` | Sobe/derruba uma instância nomeada do servidor web |
| `start_main_5177.bat` / `stop_main_5177.bat` | Liga/desliga o servidor principal na porta 5177 |
| `start_v2_5178.bat` / `stop_v2_5178.bat` | Idem, pro projeto V2 paralelo, porta 5178 |
| `list_app_instances.ps1` | Lista instâncias rodando |
| `copy_fullstack_to_v2.ps1` | Sincroniza o código pro projeto V2 |

Scripts na raiz: `baixar_pdfs_vestibulares.py` (scraper de PDFs oficiais de vestibulares), `organizar_provas_brutas.py` (organiza arquivos baixados por banca/ano).

---

## 10. Testes

- **Python**: pytest (`pyproject.toml[dev]`).
- **TypeScript**: Vitest, 8 arquivos em `project/tests/` — `csvProcessor.test.ts`, `jobStore.test.ts`, `jobStore.persistence.test.ts`, `pdfExtractor.fixtures.test.ts`, `server.jobs.test.ts`, `server.status.test.ts`, `taxonomyReal.test.ts`. Execução sequencial (`fileParallelism: false`), timeout de 30s.
- **Smoke test manual**: `.agents/skills/run-provas-ai/driver.mjs` — `node driver.mjs quick` (checagem de status em 5s) ou `node driver.mjs full <pdf> --pages N --start N` (pipeline completo end-to-end).

---

## 11. Fluxo de dados end-to-end (frontend → backend → motor → volta pro frontend)

```
[Navegador] Usuário arrasta PDF na dropzone
     │ FormData multipart
     ▼
[Express] POST /api/pdf-jobs → multer valida (é PDF? ≤300MB?) →
          gera UUID → jobStore.ts grava job "queued" no SQLite →
          pdfExtractor.ts faz spawn do processo Python em background
     │ resposta imediata: { id, status: "queued" }
     ▼
[Navegador] Recebe id, começa setInterval(poll, 1000ms)
     │
     ▼
[Python — subprocesso] provas_ai.cli extract:
     abre PDF (PyMuPDF) → extrai assets → parseia questões
     (Document AI / regex PyMuPDF / visão IA) → valida →
     [opcional] enriquece via Gemini/OpenAI → associa imagens →
     escreve questions.jsonl, assets_manifest.csv, audit.json
     │ stdout/stderr linha a linha
     ▼
[Express] captura cada linha de log → anexa em job.logs →
          atualiza job.progress → quando termina, status="review",
          carrega resultado (CSV preview, reviewItems) no job
     │
     ▼
[Navegador] próximo poll recebe status "review" →
          revela painel de revisão → GET /api/jobs/:id/questions →
          renderiza tabela → usuário edita/aprova/recorta imagens →
          (cada edição = PATCH/POST específico, síncrono)
     │
     ▼
[Navegador] usuário clica "Publicar" → POST /api/jobs/:id/publish
     ▼
[Express] finaliza CSV, sobe imagens aprovadas pro Cloudinary,
          status="completed"
     │
     ▼
[Navegador] botão "Baixar CSV" habilitado → download client-side
          (Blob + BOM UTF-8) ou GET /api/jobs/:id/download
```

---

## 12. Limitações conhecidas

- Sem containerização — depende de ambiente Windows nativo (Tesseract instalado, gcloud CLI opcional no PATH).
- Git local sem histórico no momento desta auditoria.
- Três caminhos de extração concorrentes (Document AI / PyMuPDF / Visão IA) aumentam robustez mas também a superfície de bugs — historicamente já causou contaminação de dados entre questões adjacentes em PDFs de duas colunas (corrigido num projeto V2 paralelo que não faz parte deste documento).
- Rate limiting de IA é conservador por padrão — pipelines com `--enrich-ai` ligado podem ser lentos.
- Existe um projeto **V2** (`D:\PDF CSV v2`) reimplementando o parser Python com foco em correção de bugs de layout de duas colunas — fora do escopo deste documento, que cobre só a V1.

---

## 13. INSTRUÇÃO FINAL — Adapte isto para usar só recursos do Google AI Studio

**A partir de agora, ignore tudo que não seja nativo do Gemini/AI Studio.** Reconstrua a arquitetura descrita acima seguindo estas trocas obrigatórias:

| Componente do V1 (acima) | Troque por (só AI Studio/Gemini) |
|---|---|
| OpenAI (fallback de IA) | Remover — usar só Gemini, um único provedor |
| Google Document AI (OCR nuvem) | Remover — Gemini já lê PDF nativamente (texto + imagem + layout) via File API |
| Tesseract (OCR local) | Remover — mesma razão acima |
| Cloudinary (hospedagem de imagem) | Remover — usar a própria File API do Gemini / arquivos servidos pelo app gerado no Build |
| Servidor Express/TypeScript + SQLite + frontend vanilla custom | Remover — usar o **Google AI Studio Build** pra gerar e hospedar a aplicação inteira |
| 3 caminhos de extração concorrentes | Substituir por **1 único caminho**: PDF → Gemini multimodal (`response_schema`) |
| Enriquecimento via prompt separado | Manter o conceito, mas como segunda chamada Gemini com `response_schema`, sem provedor alternativo |
| Geração de CSV em Python (`exporter.py`) | Substituir pelo **code execution tool** do Gemini (sandbox Python embutido no AI Studio) |
| Rate limiter manual multi-provedor | Remover — só existe uma quota (Gemini) pra gerenciar, direto na configuração do modelo |
| Padrões de banca em JSON incrementalmente aprendidos | Virar exemplos few-shot dentro do próprio prompt de extração (texto estático, sem sistema de aprendizado separado) |

**Mantenha** (são conceitos, não dependem de serviço externo): a estrutura de 19 colunas do CSV, o schema do `QuestionRecord`, a máquina de estados de job (queued→running→review→publishing→completed), a jornada de usuário (upload→progresso→revisão→publicar→baixar), e os prompts de extração/enriquecimento (adaptando a linguagem para não mencionar OpenAI/Document AI/Cloudinary/Tesseract).

**Entregável esperado**: um app dentro do Google AI Studio Build que replica a mesma experiência de usuário (upload de PDF, acompanhamento de progresso, tabela de revisão de questões, edição manual, download de CSV) usando exclusivamente chamadas Gemini (extração + enriquecimento estruturados) e o code execution tool para montar o CSV final — sem nenhuma chamada a serviço externo ao ecossistema Gemini/AI Studio.
