# Falha: visualizacao de questao recebendo HTML no lugar de JSON

Data: 2026-07-03

## Problema

Ao clicar em "Editar" uma questao, a interface exibiu `Unexpected token '<'`.
Isso acontece quando o frontend espera JSON de uma rota `/api`, mas recebe a
pagina HTML do app. Na pratica, o usuario ve um erro tecnico e nao consegue
abrir a questao para revisar.

## Regra

Rotas `/api` nunca devem cair no fallback de HTML. Se a rota nao existir, o
servidor deve responder JSON com mensagem clara. O frontend tambem deve validar
o tipo de resposta antes de chamar `response.json()`.

## Solucao implementada

- O fallback do Express agora retorna JSON 404 para caminhos `/api`.
- A interface usa `readJsonResponse` para trocar erro tecnico por mensagem clara.
- A revisao ganhou uma "Planilha CSV" com linhas da questao, botao de editar e
  checkbox "Pronta".
- A marcacao de questao revisada/pronta para exportacao passou a ser persistida
  em `status_validacao` nos arquivos JSONL da execucao.

## Falha recorrente: frontend novo com servidor antigo

Mesmo apos compilar, um servidor antigo pode continuar aberto em `localhost:5177`
servindo os arquivos estaticos novos, mas com `dist/server.js` antigo em memoria.
Sintoma: a tela mostra a planilha nova, mas marcar/editar questao chama `/api` e
recebe HTML. Sempre reinicie a porta usada pelo usuario apos alterar rotas de API.

## Falha: planilha dizia "sem imagem" enquanto o cartao tinha imagem

Antes da publicacao no Cloudinary, o campo final `imagem_url` do CSV pode estar
vazio, mesmo que a questao ja tenha imagem de revisao. A planilha de revisao nao
pode depender apenas da URL publica final para indicar imagem. Ela deve consultar
os `reviewItems` da execucao e exibir a miniatura local/de revisao quando existir.

## Reforco preventivo: leitura segura em todas as chamadas principais

Depois de corrigir editar/marcar questao, ainda havia chamadas antigas no
frontend usando `response.json()` diretamente. Qualquer uma delas poderia voltar
a mostrar erro tecnico se recebesse HTML de um servidor antigo ou rota errada.
A tela deve usar um leitor unico que valida `Content-Type` e converte a falha em
mensagem clara para o usuario.

## Falha: botao Baixar CSV bloqueado durante revisao

O CSV ja existe quando o job entra em `review`, mas a interface deixava
`Baixar CSV` bloqueado ate o salvamento/publicacao final. Quando havia pendencia
critica, o usuario tambem nao conseguia salvar o CSV cru, ficando sem acesso ao
arquivo gerado. O download deve ficar disponivel assim que houver CSV em memoria,
mesmo que o CSV cru local/Cloudinary ainda estejam pendentes.
