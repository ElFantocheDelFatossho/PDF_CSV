# Falhas identificadas: PDF para CSV, imagens, revisao e banca

Data: 2026-07-03

## Falha 1: mais de uma imagem para a mesma questao

Problema: a mesma questao pode receber mais de um asset visual, criando ambiguidade
na revisao e risco de mais de uma URL publica para o mesmo codigo de questao.

Regra: cada codigo de questao deve terminar com zero ou uma imagem. Se houver mais
de uma imagem real da mesma questao, elas devem ser agrupadas em um unico arquivo
composto antes do upload. O Cloudinary deve receber somente esse arquivo composto,
e o CSV final deve ter uma unica URL publica no campo `imagem_url`.

Solucao implementada:
- `src/provas_ai/review.py` ganhou `normalize_question_images`, que remove ruido
  visual e cria `question_composite` quando uma questao tem multiplas imagens.
- `src/provas_ai/cli.py` chama essa normalizacao antes da revisao e antes da
  publicacao no Cloudinary.
- `src/provas_ai/exporter.py` reconhece `question_composite` no manifesto.

## Falha 2: logo, cabecalho e rodape tratados como imagem de questao

Problema: logos de vestibular, cabecalhos, rodapes e marcas recorrentes podem ser
extraidos como se fossem conteudo da questao.

Regra: elementos repetitivos da prova devem ser ignorados. Se uma imagem removida
for ruido visual, a questao deve continuar existindo no CSV, com o campo de imagem
vazio ou com a imagem composta correta.

Solucao implementada:
- Logos, cabecalhos e rodapes sao filtrados por heuristicas de texto, dimensao e
  posicao na pagina antes de a imagem ser aceita como imagem da questao.

## Falha 3: aviso tecnico de remocao chegando ao usuario ou ao CSV

Problema: textos do tipo "remover imagem", "imagem removida" ou explicacoes sobre
a linha continuar no CSV podem aparecer como ruido de interface ou risco de
placeholder.

Regra: a funcionalidade de remover imagem deve permanecer, mas sem alerta visual
desnecessario. O CSV final nao pode conter avisos tecnicos, placeholders ou
mensagens de revisao em campos da plataforma.

Solucao implementada:
- O `window.confirm` de remocao de imagem foi removido de `project/public/app.js`.
- O log visual que explicava que a questao continuava no CSV foi trocado por uma
  mensagem curta de revisao, sem instrucao tecnica.

## Falha 4: revisao de questoes insuficiente

Problema: a tela de revisao foca em imagem/crop, mas o usuario tambem precisa
validar e editar a propria questao antes de salvar o CSV.

Regra: a revisao deve listar questoes com codigo CSV/CVC visivel, status de
checagem, botao de editar e acesso ao conteudo que sera exportado. Deve existir
acao de validacao em lote para marcar todas como conferidas.

Solucao implementada:
- A revisao ganhou checkbox por questao, botao "Todas certas" e botao "Editar".
- A API em `project/src/server.ts` expoe leitura e edicao de questoes por codigo.
- O modal de edicao mostra a linha CSV correspondente e salva de volta nos JSONL
  da execucao, regenerando o CSV local de revisao.

## Falha 5: aprender com a banca depende demais do usuario

Problema: o usuario precisa preencher conhecimento manualmente, e o sistema nao
mostra claramente o que aprendeu automaticamente apos processar o PDF.

Regra: apos gerar o CSV, o sistema deve derivar automaticamente padroes da banca
e preencher a aba "Aprender com a banca" com insights revisaveis. Esse fluxo e
opcional e nao pode bloquear salvamento ou download do CSV final.

Solucao implementada:
- `project/src/server.ts` roda aprendizado automatico best-effort apos a extracao.
- `project/src/bancaPatterns.ts` passou a persistir `learnedInsights`.
- A aba de banca mostra "O que aprendeu" e aceita imagem colada via clipboard.
- Falha no aprendizado automatico vira aviso de log, sem bloquear CSV.
