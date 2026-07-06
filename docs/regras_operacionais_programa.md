# Regras operacionais do PDF para CSV

Estas regras existem para evitar envio de CSV ou imagens erradas.

1. O pipeline local Python com `.venv` e obrigatorio fora da Vercel. Nao fazer fallback automatico para Gemini direto quando o Python local falhar.
2. Antes de qualquer envio final, gerar `revisao_pre_export` e bloquear `bloqueio_revisao` / pendencias criticas.
3. Imagem sem dono seguro deve ficar bloqueada ou em revisao manual. Nao associar asset a questao por chute.
4. O editor de corte deve salvar bbox local antes de publicar imagem ou CSV.
5. Ao aprovar, o programa publica o CSV final e envia uma copia para o Google Drive.
6. No Drive, criar ou reutilizar uma subpasta com o nome da banca dentro da pasta raiz configurada e colocar o CSV ali.
7. Se a credencial Google local nao tiver escopo do Drive, mostrar erro claro e oferecer autorizacao antes de aprovar.
8. Prova discursiva/subitem sem alternativas A-D nao deve entrar no CSV de banco objetivo; deve ficar rejeitada ou exigir fluxo discursivo separado.

