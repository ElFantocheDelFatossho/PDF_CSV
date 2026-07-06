# Layout visual e Cloudinary

O modo `--extract-layout-assets` recorta elementos nao textuais da pagina:

- imagens nativas do PDF: `page.get_images` + `page.get_image_rects`;
- diagramas, linhas, quadros e desenhos vetoriais: `page.get_drawings`;
- pagina inteira rasterizada quando `--rasterize-pages` ou `--extract-ai` estiver ativo.

Os ativos sao salvos em `assets/<pdf_slug>/`, enviados ao Cloudinary quando
`--upload-cloudinary` estiver ativo e associados ao CSV pela coluna `imagem_url`,
com multiplos links separados por ` | `.

Cada extracao gera:

- `questoes_para_banco.csv`: template de saida para a plataforma;
- `assets_manifest.csv`: auditoria tabular dos arquivos;
- `layout_manifest.json`: contrato JSON para retomar deteccao de layout.
- `revisao_pre_export/`: pasta de revisao antes do Cloudinary, com
  `imagens_por_questao/<codigo>/`, `manifesto_revisao.csv`,
  `manifesto_revisao.json`, `ai_reviewer_payload.jsonl` e `prompt_revisor.md`.

Comando base:

```powershell
.\.venv\Scripts\python -m provas_ai extract --input caminho\prova.pdf --output-dir saida\prova --extract-layout-assets --upload-cloudinary
```

Contrato do JSON: `config/layout_detection.schema.json`.

## Memoria de erros tratados

- Alternativa curta nao pode engolir a proxima questao. Exemplo tratado:
  `6,4 kWh. (www.gradadm.ifsc.usp.br. Adaptado.) Considerando que ...`.
  O parser deve manter apenas `6,4 kWh.` na alternativa e cortar a citacao
  seguida de novo comando (`Considere`, `Considerando`, `A partir`,
  `De acordo`, `Com base`, etc.).
- Texto comum com formula embutida continua sendo texto.
- Formula/equacao quimica simples, ions, subscritos, sobrescritos e setas de
  reacao devem virar ASCII funcional, nao imagem. Exemplo:
  `C2H5OH + H+ -> C2H4 + H2O + H+`.
- So tabela, grafico, diagrama, mapa, tirinha, foto, esquema ou figura real
  deve virar imagem. Formula matematica so vira imagem quando nao for
  representavel de forma legivel em texto comum.
- Imagem associada a texto-base compartilhado deve ser repassada apenas para
  a questao do intervalo que menciona figura/grafico/tabela, nunca para a
  questao anterior.
- Toda questao que depende de texto-base, cartum, anuncio ou trecho comum deve
  carregar esse texto novamente na propria linha exportada. O CSV repete o
  texto no `enunciado` alem de preservar `texto_complementar_html`, para evitar
  questoes "voando" quando a plataforma nao exibe o campo complementar.
- Antes de enviar/publicar, questoes com comandos como "The text discusses...",
  "The reading of the fourth paragraph...", "com base no texto" ou equivalentes
  nao podem passar como validas se `texto_complementar_html` estiver vazio.
  Isso e bloqueio de revisao, nao aviso.
- Questao em ingles, ou com texto/cartum/anuncio em ingles, deve ser
  classificada como `Linguagens / Ingles ou Espanhol / Ingles`, mesmo quando
  as alternativas e a resolucao estiverem em portugues. Exemplo ja visto:
  cartum com "All I'm saying is..." nao pode cair em Filosofia, Historia ou
  Literatura por causa do tema.
- Questao em espanhol, ou com texto/cartum/anuncio em espanhol, deve ser
  classificada como `Linguagens / Ingles ou Espanhol / Espanhol`, mesmo quando
  as alternativas e a resolucao estiverem em portugues.
- O fluxo premium e local-first: primeiro recorta e associa imagens localmente,
  depois gera revisao por codigo da questao, depois aprova/publica no
  Cloudinary. A IA revisora pode pedir novo corte antes do upload; nao se deve
  subir asset duvidoso para a nuvem.
- A revisao visual deve permitir edicao manual do bbox antes do Cloudinary:
  abrir a pagina inteira rasterizada, mover/redimensionar o retangulo por drag
  e salvar novo recorte local pelo bbox exato. Botoes de margem sao atalhos,
  nao substituem o editor completo.
- Limite sugerido pela plataforma: faixas de formula matematica realmente
  complexa devem mirar ate `1200x80`. Quimica simples nao entra nessa regra:
  deve ser texto ASCII. Diagramas, tabelas, mapas, tirinhas e fotos nao podem
  ser achatados nesse limite; usam limite visual maior e sao sinalizados para
  revisao se o crop parecer uma faixa de texto ou estiver fora de contexto.
