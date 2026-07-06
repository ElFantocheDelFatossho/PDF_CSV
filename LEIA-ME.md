# Provas AI / "PDF para CSV" — cópia fullstack

Cópia completa do projeto de `D:\PC\PDFS` (2026-07-03), com **todas as variáveis
de ambiente** (`project/.env`, `.env` da raiz). Foram excluídos apenas os
diretórios reconstruíveis ou de dados: `node_modules`, `.venv`, `saida`,
`provas_brutas`, `vestibulares-pdfs`, `.git`.

> Os arquivos `.env` contêm chaves de API — mantenha esta pasta fora de
> diretórios sincronizados com a nuvem (OneDrive/Drive) e fora de repositórios git.

## Como reinstalar do zero

### 1. Servidor Node (interface web)

```
cd project
npm install
npm run build
set PORT=5177 && npm start
```

Abre em http://localhost:5177 (sem `PORT`, usa 3000).

### 2. Pipeline Python (provas_ai)

```
cd <raiz desta pasta>
python -m venv .venv
.venv\Scripts\pip install -e .
.venv\Scripts\python.exe -m provas_ai --help
```

### 3. Dependências externas

- **Taxonomias**: o servidor aponta por padrão para
  `D:\PC\ANALISE2\outputs\taxonomias_admin` (mude com a env `TAXONOMY_DIR`).
- **Credenciais Google (Document AI/Drive)**: token ADC do gcloud em
  `%APPDATA%\gcloud\application_default_credentials.json`. Para o Drive
  funcionar, o login precisa incluir o escopo do Drive (botão "Autorizar
  Drive" na UI faz isso).
- **Exportação local do CSV aprovado**: env `CSV_LOCAL_EXPORT_DIR`
  (configurada para `C:\Users\fatto\OneDrive\Desktop\csv cru`) — cada
  publicação aprovada copia o `questoes_para_banco.csv` final para
  `<pasta>\<BANCA>\<arquivo>.csv`, para upload manual no Drive.

## Fluxo de trabalho (regra do projeto)

Upload do PDF → extração (Document AI + Gemini/OpenAI) → **estado de revisão**
(conferir as questões e ajustar o corte das imagens por arraste) → aprovação
manual → publicação (Cloudinary) + exportação local + tentativa de Drive.
**Nada sobe ao Cloudinary/Drive sem aprovação manual.**

## Diagnóstico

Skill de smoke test em `.claude/skills/run-provas-ai/`:

```
cd .claude/skills/run-provas-ai
node driver.mjs quick                 # status das integrações em ~5 s
node driver.mjs full <pdf> --pages 1 --start 3   # ponta-a-ponta até a revisão
```
