# Contrato CSV da plataforma

## Dialeto

- Encoding de saida: `utf-8-sig`.
- Delimitador: ponto e virgula (`;`).
- Quebra de linha: padrao CSV do Python.
- Campos HTML: `texto_complementar_html` e `resolucao_html`.

## Colunas

```text
codigo_questao
banca
aplicacao
categoria
subcategoria
assunto
competencia
habilidade
dificuldade
enunciado
texto_complementar_html
resolucao_html
imagem_url
alternativa_a
alternativa_b
alternativa_c
alternativa_d
alternativa_e
alternativa_correta
```

## Regras aplicadas pelo MVP

- O arquivo principal para upload e `questoes_para_banco.csv`.
- `questions.csv` e mantido como alias tecnico do mesmo conteudo.
- Quando a etapa de IA esta ativada, `questoes_para_banco.csv` e sobrescrito
  pela versao completa; `questoes_para_banco_bruto.csv` preserva a extracao
  antes da IA.
- `codigo_questao`: gerado como `BANCA-APLICACAO-QNNN` quando possivel.
- `banca` e `aplicacao`: inferidas do caminho/nome do PDF e conferidas contra
  `bancas_aplicacoes.csv`.
- `categoria`, `subcategoria`, `assunto`, `competencia`, `habilidade` e
  `dificuldade`: ficam vazias no parser deterministico; devem ser preenchidas
  por curadoria ou fallback assistido.
- `enunciado`: texto de comando da questao.
- `texto_complementar_html`: texto-base convertido para paragrafos HTML simples.
- `imagem_url`: caminho local do ativo ou URL Cloudinary; multiplos ativos sao
  separados por ` | `.
- `alternativa_correta`: vazia ate integrar gabarito.

Na etapa `enrich`, Gemini preenche `categoria`, `subcategoria`, `assunto`,
`competencia`, `habilidade`, `dificuldade`, `resolucao_html` e
`alternativa_correta`, usando as taxonomias administrativas como lista fechada.

## Validacao

O arquivo `audit.json` separa dois tipos de qualidade:

- completude estrutural: enunciado e alternativas obrigatorias;
- aderencia administrativa: banca/aplicacao, taxonomia e competencia/habilidade.
