# Segredos e rotacao

Credenciais coladas em chat, notebook, commit, print ou arquivo compartilhado
devem ser tratadas como comprometidas. A acao correta e revogar/rotacionar e
usar novas credenciais somente em `.env` local ou no cofre de segredos do
ambiente de execucao.

## Variaveis esperadas

Gemini:

```text
GEMINI_API_KEY=
GEMINI_MODEL=gemini-3.5-flash
```

Cloudinary, opcao 1:

```text
CLOUDINARY_URL=cloudinary://API_KEY:API_SECRET@CLOUD_NAME
```

Cloudinary, opcao 2:

```text
CLOUDINARY_CLOUD_NAME=
CLOUDINARY_API_KEY=
CLOUDINARY_API_SECRET=
CLOUDINARY_FOLDER=provas-ai
```

## Checagem local

Para configurar sem editar `.env` manualmente:

```powershell
cd D:\PC\PDFS
.\scripts\configurar_segredos.ps1
```

Depois de preencher `D:\PC\PDFS\.env` com chaves novas:

```powershell
cd D:\PC\PDFS
.\.venv\Scripts\python -m provas_ai check-secrets
```

Para falhar quando algum provedor estiver ausente:

```powershell
.\.venv\Scripts\python -m provas_ai check-secrets --strict
```

O comando nunca imprime o valor das chaves.
