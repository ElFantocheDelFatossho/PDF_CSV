# Plano MVP

## Objetivo

Viabilizar um pipeline reprodutivel para converter provas oficiais em PDF em
registros estruturados, com CSV importavel, ativos visuais rastreaveis e pontos
claros de revisao humana.

## Ordem de execucao

1. Seguranca: rotacionar credenciais ja expostas e manter segredos fora do repo.
2. Inventario: consolidar `provas_brutas` com metadados minimos.
3. Extracao deterministica: PyMuPDF para texto, blocos, palavras e imagens.
4. Validacao: marcar itens completos como `auto_valid` e ambiguidade como
   `needs_review`.
5. CSV: exportar no contrato fixo do template real em `D:\DUDA\template.csv`.
6. Fallback multimodal: usar Gemini somente para paginas ou itens com falha,
   imagem relevante ou layout irregular.
7. Curadoria: revisar taxonomia e amostra de itens antes da importacao.

## Criterios de aceite do piloto

- Pelo menos 150 questoes extraidas em corpus controlado.
- Pelo menos 98% dos registros passando no schema.
- Pelo menos 95% com enunciado e alternativas completas.
- Pelo menos 99% das linhas aceitas pelo importador da plataforma.
- Itens com imagem sempre possuem `imagem_url` local ou URL Cloudinary.

## Arquivos administrativos integrados

- `D:\DUDA\template.csv`: colunas reais de importacao.
- `D:\PC\ANALISE2\outputs\taxonomias_admin\taxonomia_assuntos.csv`:
  categoria, subcategoria e assunto.
- `D:\PC\ANALISE2\outputs\taxonomias_admin\competencias_habilidades.csv`:
  categoria, competencia e habilidade.
- `D:\PC\ANALISE2\outputs\taxonomias_admin\bancas_aplicacoes.csv`:
  pares de banca e aplicacao aceitos.
- `D:\PC\ANALISE2\outputs\taxonomias_admin\bancas_taxonomias_admin.json`:
  snapshot administrativo para conferencia humana.

## Governanca de imagem

No modo padrao, o pipeline salva ativos em `assets/` dentro do diretorio de
saida. Com Cloudinary configurado, o mesmo ativo local e enviado para uma pasta
remota com `public_id` deterministico. O manifesto preserva caminho local,
URL final, pagina, origem e hash do arquivo.
