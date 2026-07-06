# Arquitetura — Taxonomia Real (Duda Farage / Harpia)

Data: 2026-07-05. Fonte: arquivos de referência fornecidos pelo dono do projeto (extraídos manualmente do admin, sem uso de apikey/sessão — método seguro, substitui a ideia anterior de consultar Supabase ao vivo).

Arquivos salvos em `config/taxonomia_real/`:
- `bancas_taxonomias_admin.json` — fonte mais rica. `extractedAt: 2026-06-19T05:23:55Z`, `sourceUrl: https://dudafarage.harpia.digital/admin/questoes/nova`. Estrutura hierárquica categoria→subcategoria→assunto e competência→habilidade por categoria.
- `01_bancas_aplicacoes.csv`, `02_taxonomias_categoria_subcategoria_assunto.csv`, `03_competencias_habilidades.csv`, `04_lista_completa_bancas_taxonomias.md` — snapshot tabular de 2026-06-24, mais fácil de consumir em pandas/CLI.
- `05_exemplo_importacao_harpia_cp1252.csv` — exemplo de import, **com bug de encoding confirmado** (ver achado 3).
- `questoes_duda_exemplo.csv` — uma linha real de questão no formato alvo (bate com `project/template.csv`).

## Achados críticos

**1) A lista de bancas documentada no projeto está errada.** `copilot-instructions.md` lista "ENEM, UNICAMP, FUVEST, UNESP, PUC-SP, Mackenzie, ITA, UERJ" como bancas suportadas. A lista real do admin é outra: `ACAFE, Autoral, ENCCEJA, ENEM, FUVEST, Nivelamento, UERJ, UFJF-PISM, UFU, UNB_CEBRASPE_PAS, UNICAMP, VUNESP`. Nenhuma menção a UNESP/PUC-SP/Mackenzie/ITA nos dados reais. Isso precisa ser corrigido — a lista antiga parece ter sido assumida, não verificada.

**2) A taxonomia muda com o tempo — não é estática.** Comparando as três datas disponíveis: `bancas_taxonomias_admin.json` (19/06) e `04_lista_completa...md` (24/06) concordam que "Ciências Humanas" tem 4 subcategorias (Filosofia, Geografia, História, Sociologia); já `resumo_taxonomia.csv` (03/07, o mais recente) diz que são 5 subcategorias e 117 assuntos (contra 98 nas fontes de 06/2026). Ou a taxonomia cresceu nesse intervalo, ou o resumo tem um critério diferente de contagem — de qualquer forma, **qualquer validação precisa tratar isso como algo que expira**, nunca como constante hardcoded permanentemente.

**3) Bug de encoding real no arquivo de exemplo.** `05_exemplo_importacao_harpia_cp1252.csv` tem 49 ocorrências do caractere `?` (0x3F) substituindo acentos ("Ci?ncias", "Compet?ncia", "M?dia") e **zero bytes acima de 0x7F** — ou seja, não é de fato CP1252 (que suporta todos os acentos do português em 1 byte, ex. `ê=0xEA`, `ç=0xE7`); é ASCII puro com perda de dado já consumada (mojibake). Comparando com `competencias_habilidades.csv` (mais antigo, esse sim genuinamente Latin-1/CP1252 válido, sem perda), fica claro que o script que gerou o arquivo "05" tem um bug de conversão (provavelmente um `.encode(..., errors='replace')` ou decode incorreto antes de reencodar). **Isso não deve ser copiado como modelo.** O `exporter.py` atual já grava UTF-8 com BOM corretamente (confirmado por leitura direta) — é o caminho certo; falta apenas um teste de regressão que garanta que nenhum `?` de substituição apareça num CSV exportado a partir de texto acentuado real.

**4) Competência/habilidade é por categoria, não global.** Cada categoria (Ciências da Natureza, Ciências Humanas, Linguagens, Matemática) tem seu próprio conjunto de "Competência 1..N" com habilidades H1..H30 numeradas dentro daquele grupo — não é uma sequência global. Validar habilidade exige checar o par (categoria, competência, habilidade) junto, não só o formato "H\d+".

## Arquitetura proposta (aditiva, sem quebrar nada)

1. **Módulo de validação de taxonomia real**, além do `TAXONOMY_DIR` já existente (`src/provas_ai/taxonomy.py`), sem substituí-lo:
   - Carrega `config/taxonomia_real/bancas_taxonomias_admin.json` como fonte primária; se ausente, cai para os CSVs 01-03.
   - Expõe: bancas+aplicações válidas, cadeia categoria→subcategoria→assunto válida, cadeia categoria→competência→habilidade válida.
   - Espelho em TypeScript (mesmo padrão usado em `project/src/reviewStatus.ts` para status) pra `server.ts`/`app.js` lerem a mesma fonte.
2. **Rollout em duas fases** (regra do projeto): fase 1 só sinaliza divergência (nova observação, ex. `taxonomia_fora_da_lista_real`) sem bloquear; fase 2 vira bloqueio depois de confiança validada — critério de corte: 0 falsos positivos em 50 questões revisadas manualmente.
3. **Processo de resync**: como a taxonomia muda (achado 2), o dono do projeto reexporta periodicamente da tela `/admin/questoes/nova` (mesmo método manual e seguro já usado, nunca via apikey) e substitui os arquivos em `config/taxonomia_real/`. A validação sempre usa o arquivo mais recente por data interna (`extractedAt`) ou por mtime.
4. **UI/UX**: a tela de revisão (`app.js`) passa a oferecer categoria/subcategoria/assunto/competência/habilidade/banca como listas restritas (dropdown/autocomplete) vindas dessa mesma fonte, em vez de texto livre — evita erro de digitação antes de exportar o CSV.
5. **Segurança de encoding**: manter `utf-8-sig` no `exporter.py` (já correto); adicionar teste de regressão que falha se `?` de substituição aparecer em qualquer campo de um CSV gerado a partir de enunciado/alternativa com acento.

## Divisão de trabalho

- **Codex** (pesado): módulo de validação (Python + espelho TS), integração aditiva no fluxo de export/review, teste de regressão de encoding, correção da lista de bancas em `copilot-instructions.md`.
- **Copilot** (próprio escopo + agentes/skills/memória): dropdowns reais em `app.js`, skill `.agents/skills/sync-taxonomia-real/SKILL.md` documentando o ritual de resync manual, atualizar `.agents/AUDIT_BACKLOG_MEMORY.md` com os achados 1-4 acima.
- **Claude (coordenador)**: revisão cruzada de tudo antes de considerar fechado.
