# Provas AI

MVP operacional para transformar PDFs de provas em registros estruturados.
Ele preserva a coleta existente (`baixar_pdfs_vestibulares.py` e
`organizar_provas_brutas.py`) e acrescenta uma camada de extracao, validacao,
ativos visuais e CSV.

## Instalacao

```powershell
cd D:\PC\PDFS
python -m venv .venv
.\.venv\Scripts\python -m pip install -U pip
.\.venv\Scripts\python -m pip install -e .
```

Cloudinary e Gemini sao opcionais:

```powershell
.\.venv\Scripts\python -m pip install -e ".[cloud]"
.\.venv\Scripts\python -m pip install -e ".[gemini]"
```

Copie `.env.example` para `.env` somente na maquina local. Nao commite `.env`.
Se alguma chave ja foi colada em chat/notebook, rotacione antes de usar. Veja
[docs/segredos.md](D:/PC/PDFS/docs/segredos.md).

## Contrato real de importacao

O exportador segue o template em `D:\DUDA\template.csv`, com separador `;` e
estas colunas:

```text
codigo_questao;banca;aplicacao;categoria;subcategoria;assunto;competencia;habilidade;dificuldade;enunciado;texto_complementar_html;resolucao_html;imagem_url;alternativa_a;alternativa_b;alternativa_c;alternativa_d;alternativa_e;alternativa_correta
```

As validacoes administrativas usam, por padrao, os CSVs em:

```text
D:\PC\ANALISE2\outputs\taxonomias_admin
```

Esse diretorio deve conter `taxonomia_assuntos.csv`,
`competencias_habilidades.csv` e `bancas_aplicacoes.csv`.

## Comandos principais

Abrir a interface grafica no Windows:

```powershell
cd D:\PC\PDFS
.\scripts\abrir_interface.ps1
```

Tambem existe `scripts\abrir_interface.bat` para abrir por duplo clique.

Inventariar os PDFs organizados:

```powershell
.\.venv\Scripts\python -m provas_ai inventory --root provas_brutas --output saida\inventory.csv
```

Extrair um piloto de poucas paginas:

```powershell
.\.venv\Scripts\python -m provas_ai extract --input provas_brutas\UNICAMP_2026_F1_PROVA.pdf --output-dir saida\piloto --limit-pages 5
```

Extrair e completar o CSV com Gemini:

```powershell
.\.venv\Scripts\python -m provas_ai extract --input provas_brutas\UNICAMP_2026_F1_PROVA.pdf --output-dir saida\piloto --limit-pages 5 --require-multiple-choice --enrich-ai
```

Completar com IA uma extracao ja existente:

```powershell
.\.venv\Scripts\python -m provas_ai enrich --input saida\piloto\questions.jsonl --output-dir saida\piloto
```

Usando um PDF direto do acervo ENEM:

```powershell
.\.venv\Scripts\python -m provas_ai extract --input "vestibulares-pdfs\01_oficiais\ENEM_INEP\2023\2023_Dia_2_P1_CN_Caderno_11_Laranja_NVDA.pdf" --output-dir saida\piloto_enem_2023_cn --limit-pages 6
```

Gerar PNG de pagina como fallback visual:

```powershell
.\.venv\Scripts\python -m provas_ai extract --input provas_brutas\UNICAMP_2026_F1_PROVA.pdf --output-dir saida\piloto-img --limit-pages 3 --rasterize-pages
```

Recortar imagens, diagramas e regioes nao textuais, com manifesto de layout:

```powershell
.\.venv\Scripts\python -m provas_ai extract --input provas_brutas\UNICAMP_2026_F1_PROVA.pdf --output-dir saida\piloto-layout --limit-pages 3 --extract-layout-assets --upload-cloudinary
```

Auditar o JSONL extraido:

```powershell
.\.venv\Scripts\python -m provas_ai audit --input saida\piloto\questions.jsonl --output saida\piloto\audit.json
```

Conferir credenciais sem imprimir segredo:

```powershell
.\.venv\Scripts\python -m provas_ai check-secrets
```

Controle local de ritmo do Gemini:

```powershell
GEMINI_MODEL=gemini-3.1-flash-lite
GEMINI_WORKERS=1
GEMINI_REQUESTS_PER_MINUTE=4
GEMINI_TIMEOUT_SECONDS=90
GEMINI_RETRY_DELAYS_SECONDS=20,45,90
AI_ENRICH_PROVIDERS=openai,gemini
OPENAI_MODEL=gpt-5.4-nano
OPENAI_WORKERS=1
OPENAI_REQUESTS_PER_MINUTE=60
OPENAI_TIMEOUT_SECONDS=90
```

Os limites reais variam por tier do projeto no AI Studio; por isso o pipeline
aplica uma espera conservadora entre chamadas e retry progressivo para 429/503.
Nesta conta, uma chamada de teste da OpenAI retornou headers de `500 RPM` e
`200000 TPM` para `gpt-5.4-nano`. Usamos `60 RPM` localmente por folga, porque
o prompt com taxonomias pode bater antes no limite de tokens. Com 4 RPM no
Gemini, use 1 worker. O worker OpenAI entra primeiro por custo, e o Gemini
assume lotes quando a OpenAI falhar ou saturar.

Configurar credenciais sem editar `.env` manualmente:

```powershell
.\scripts\configurar_segredos.ps1
```

## Saidas

- `questions.jsonl`: registro completo por questao.
- `questions_platform.jsonl`: questoes aceitas para o template de multipla escolha.
- `questions_rejeitadas.jsonl`: questoes discursivas ou fora do template A-D/A-E.
- `questions.csv`: versao achatada para importacao.
- `questoes_para_banco.csv`: arquivo principal para upload. Se `--enrich-ai`
  estiver ligado, sai com taxonomia, competencia, dificuldade, resolucao e
  alternativa correta preenchidas pela IA.
- `questoes_para_banco_bruto.csv`: versao antes da etapa de IA.
- `questoes_para_banco_completo.csv`: copia explicita da versao enriquecida.
- `assets_manifest.csv`: imagens nativas e paginas rasterizadas.
- `layout_manifest.json`: JSON com regras de deteccao, bbox, tipo, URL e
  `public_id` dos ativos visuais.
- `audit.json`: metricas de validade, completude e revisao.

## Limites assumidos no MVP

- Escopo inicial: questoes de multipla escolha.
- Parser principal: PyMuPDF + heuristicas de marcadores de questao e alternativas.
- Imagens: associacao por pagina no MVP; crop por questao fica para a segunda onda.
- Taxonomia: campos vazios ou assistidos, sempre com revisao humana.
- Gemini: adaptador opcional para fallback multimodal, acionado fora do fluxo
  deterministico padrao.

## Resultados de validacao local

- Inventario em `provas_brutas`: 667 PDFs.
- Piloto ENEM 2023 CN NVDA, 6 paginas: 4 questoes, 4 `auto_valid`,
  0 alertas de banca/aplicacao.
- Piloto UNICAMP 2026 F1, 6 paginas com rasterizacao: 15 questoes,
  14 `auto_valid`; o alerta administrativo e esperado porque a taxonomia
  anexada lista UNICAMP ate 2024.
