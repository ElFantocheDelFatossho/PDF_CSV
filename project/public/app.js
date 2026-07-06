const state = {
  pdfFile: null,
  currentJobId: "",
  currentJob: null,
  currentCsv: "",
  currentCsvFilename: "questoes_para_banco.csv",
  pollTimer: 0,
  reviewVisible: true,
  cropEditor: null,
  questionChecks: {},
  questionEditor: null,
  csvQuestions: [],
  csvSheetLoadedFor: "",
  pageReviewPage: "",
  patternVisualExamples: [],
  taxonomyReal: null,
  taxonomyRealPromise: null,
};

const elements = {
  cloudinaryStatus: document.querySelector("#cloudinaryStatus"),
  documentAiStatus: document.querySelector("#documentAiStatus"),
  googleStatus: document.querySelector("#googleStatus"),
  openaiStatus: document.querySelector("#openaiStatus"),
  pdfInput: document.querySelector("#pdfInput"),
  pdfDropzone: document.querySelector("#pdfDropzone"),
  pdfFileLabel: document.querySelector("#pdfFileLabel"),
  startPageInput: document.querySelector("#startPageInput"),
  limitPagesInput: document.querySelector("#limitPagesInput"),
  generateBtn: document.querySelector("#generateBtn"),
  reviewBtn: document.querySelector("#reviewBtn"),
  patternBtn: document.querySelector("#patternBtn"),
  publishBtn: document.querySelector("#publishBtn"),
  downloadBtn: document.querySelector("#downloadBtn"),
  workflowHint: document.querySelector("#workflowHint"),
  workflowSteps: Array.from(document.querySelectorAll("[data-workflow-step]")),
  questionsMetric: document.querySelector("#questionsMetric"),
  assetsMetric: document.querySelector("#assetsMetric"),
  uploadsMetric: document.querySelector("#uploadsMetric"),
  csvPreview: document.querySelector("#csvPreview"),
  csvState: document.querySelector("#csvState"),
  reviewPanel: document.querySelector("#reviewPanel"),
  reviewSummary: document.querySelector("#reviewSummary"),
  reviewGrid: document.querySelector("#reviewGrid"),
  reviewState: document.querySelector("#reviewState"),
  reviewCheckAllBtn: document.querySelector("#reviewCheckAllBtn"),
  csvSheetPanel: document.querySelector("#csvSheetPanel"),
  csvSheetState: document.querySelector("#csvSheetState"),
  csvSheet: document.querySelector("#csvSheet"),
  pageReviewPanel: document.querySelector("#pageReviewPanel"),
  pageReviewSelect: document.querySelector("#pageReviewSelect"),
  pageReviewTargetSelect: document.querySelector("#pageReviewTargetSelect"),
  pageReviewAddImageBtn: document.querySelector("#pageReviewAddImageBtn"),
  pageReviewState: document.querySelector("#pageReviewState"),
  pageReviewStage: document.querySelector("#pageReviewStage"),
  pageReviewImage: document.querySelector("#pageReviewImage"),
  pageReviewOverlay: document.querySelector("#pageReviewOverlay"),
  pageReviewList: document.querySelector("#pageReviewList"),
  stateLabel: document.querySelector("#stateLabel"),
  progressLabel: document.querySelector("#progressLabel"),
  phaseLabel: document.querySelector("#phaseLabel"),
  progressFill: document.querySelector("#progressFill"),
  eventLog: document.querySelector("#eventLog"),
  activitySubtitle: document.querySelector("#activitySubtitle"),
  runId: document.querySelector("#runId"),
  pythonState: document.querySelector("#pythonState"),
  cloudinaryState: document.querySelector("#cloudinaryState"),
  documentAiState: document.querySelector("#documentAiState"),
  googleState: document.querySelector("#googleState"),
  openaiState: document.querySelector("#openaiState"),
  cropModal: document.querySelector("#cropModal"),
  cropTitle: document.querySelector("#cropTitle"),
  cropCloseBtn: document.querySelector("#cropCloseBtn"),
  cropCancelBtn: document.querySelector("#cropCancelBtn"),
  cropSaveBtn: document.querySelector("#cropSaveBtn"),
  cropRemoveImageBtn: document.querySelector("#cropRemoveImageBtn"),
  cropLearnInput: document.querySelector("#cropLearnInput"),
  cropGrowBtn: document.querySelector("#cropGrowBtn"),
  cropShrinkBtn: document.querySelector("#cropShrinkBtn"),
  cropResetBtn: document.querySelector("#cropResetBtn"),
  cropSubtitle: document.querySelector("#cropSubtitle"),
  cropMeta: document.querySelector("#cropMeta"),
  cropStage: document.querySelector("#cropStage"),
  cropPageImage: document.querySelector("#cropPageImage"),
  cropBox: document.querySelector("#cropBox"),
  questionModal: document.querySelector("#questionModal"),
  questionCloseBtn: document.querySelector("#questionCloseBtn"),
  questionCancelBtn: document.querySelector("#questionCancelBtn"),
  questionSaveBtn: document.querySelector("#questionSaveBtn"),
  questionAddImageBtn: document.querySelector("#questionAddImageBtn"),
  questionSubtitle: document.querySelector("#questionSubtitle"),
  questionCsvLine: document.querySelector("#questionCsvLine"),
  questionEnunciado: document.querySelector("#questionEnunciado"),
  questionTextoComplementar: document.querySelector("#questionTextoComplementar"),
  questionResolucao: document.querySelector("#questionResolucao"),
  questionAltA: document.querySelector("#questionAltA"),
  questionAltB: document.querySelector("#questionAltB"),
  questionAltC: document.querySelector("#questionAltC"),
  questionAltD: document.querySelector("#questionAltD"),
  questionAltE: document.querySelector("#questionAltE"),
  questionResposta: document.querySelector("#questionResposta"),
  questionDificuldade: document.querySelector("#questionDificuldade"),
  questionTaxonomyHint: document.querySelector("#questionTaxonomyHint"),
  questionCategoria: document.querySelector("#questionCategoria"),
  questionSubcategoria: document.querySelector("#questionSubcategoria"),
  questionAssunto: document.querySelector("#questionAssunto"),
  questionCompetencia: document.querySelector("#questionCompetencia"),
  questionHabilidade: document.querySelector("#questionHabilidade"),
  patternModal: document.querySelector("#patternModal"),
  patternCloseBtn: document.querySelector("#patternCloseBtn"),
  patternCancelBtn: document.querySelector("#patternCancelBtn"),
  patternLoadBtn: document.querySelector("#patternLoadBtn"),
  patternSaveJobBtn: document.querySelector("#patternSaveJobBtn"),
  patternSaveBtn: document.querySelector("#patternSaveBtn"),
  patternBancaInput: document.querySelector("#patternBancaInput"),
  patternAliasesInput: document.querySelector("#patternAliasesInput"),
  patternSubtitle: document.querySelector("#patternSubtitle"),
  patternMeta: document.querySelector("#patternMeta"),
  patternQuestionMarkers: document.querySelector("#patternQuestionMarkers"),
  patternAlternativeMarkers: document.querySelector("#patternAlternativeMarkers"),
  patternTextBaseRules: document.querySelector("#patternTextBaseRules"),
  patternStatementRules: document.querySelector("#patternStatementRules"),
  patternImageRules: document.querySelector("#patternImageRules"),
  patternLayoutRules: document.querySelector("#patternLayoutRules"),
  patternExamples: document.querySelector("#patternExamples"),
  patternInsights: document.querySelector("#patternInsights"),
  patternVisualCount: document.querySelector("#patternVisualCount"),
  patternImageRole: document.querySelector("#patternImageRole"),
  patternImageLabel: document.querySelector("#patternImageLabel"),
  patternImageNotes: document.querySelector("#patternImageNotes"),
  patternImageInput: document.querySelector("#patternImageInput"),
  patternImageAddBtn: document.querySelector("#patternImageAddBtn"),
  patternVisualList: document.querySelector("#patternVisualList"),
};

function createIcons() {
  if (window.lucide) {
    window.lucide.createIcons();
  }
}

function setStatus(element, ready, label) {
  element.classList.toggle("ready", ready);
  element.classList.toggle("error", !ready);
  element.lastChild.textContent = label;
}

function setState(label) {
  elements.stateLabel.textContent = label;
  elements.csvState.textContent = label;
  elements.phaseLabel.textContent = label;
}

function csvPreviewPlaceholder(job) {
  if (!job) {
    return "Selecione um PDF e clique em Gerar CSV. A interface vai liberar a conferencia e a revisao no momento certo.";
  }
  if (job.status === "running" || job.status === "pending") {
    return "Processando o PDF. A previa do CSV e as acoes de revisao aparecem depois que a extracao terminar.";
  }
  if (job.status === "review") {
    return "Extracao concluida. Agora confira as questoes, revise a banca se precisar e salve o CSV.";
  }
  if (job.status === "completed") {
    return "CSV pronto. Voce pode baixar o arquivo ou revisar novamente antes de uma nova exportacao.";
  }
  if (job.status === "failed") {
    return "A execucao falhou. Consulte o registro ao lado para ver a causa e tente novamente.";
  }
  return "Aguardando processamento.";
}

function setWorkflowStage(stage, hint) {
  const order = ["selected", "running", "review", "pattern", "publish"];
  const activeIndex = order.indexOf(stage);
  elements.workflowSteps.forEach((step) => {
    const stepName = step.getAttribute("data-workflow-step") || "";
    const index = order.indexOf(stepName);
    step.classList.toggle("active", index === activeIndex);
    step.classList.toggle("done", activeIndex >= 0 && index >= 0 && index < activeIndex);
  });
  if (elements.workflowHint) {
    elements.workflowHint.textContent = hint;
  }
}

function setActionVisibility(job) {
  const hasFile = Boolean(state.pdfFile);
  const status = String(job?.status || "");
  const csvReady = Boolean(job?.result?.csvReady || job?.result?.csvPreview || job?.result?.csv);
  const reviewReady = status === "review" || status === "completed" || status === "publishing";
  elements.generateBtn.hidden = false;
  elements.reviewBtn.hidden = !reviewReady;
  elements.patternBtn.hidden = !reviewReady;
  elements.publishBtn.hidden = !reviewReady;
  elements.downloadBtn.hidden = !(reviewReady || csvReady);
  elements.generateBtn.disabled = !hasFile || status === "running" || status === "publishing" || status === "pending";
}

function setProgress(value) {
  const progress = Math.max(0, Math.min(100, Number(value) || 0));
  elements.progressLabel.textContent = `${progress}%`;
  elements.progressFill.style.width = `${progress}%`;
}

function formatTime(value) {
  return new Intl.DateTimeFormat("pt-BR", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).format(new Date(value));
}

function sourceIcon(source) {
  return {
    system: "cpu",
    python: "terminal",
    cloudinary: "cloud",
    documentai: "scan-text",
    google: "badge-check",
    openai: "brain-circuit",
  }[source] || "circle";
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

async function readJsonResponse(response, fallbackMessage) {
  const contentType = response.headers.get("content-type") || "";
  if (!contentType.includes("application/json")) {
    const body = await response.text().catch(() => "");
    const htmlResponse = /^\s*</.test(body);
    throw new Error(
      htmlResponse
        ? `${fallbackMessage} O servidor respondeu a pagina do app no lugar da API. Reinicie o servidor para carregar a versao nova.`
        : body.trim() || fallbackMessage,
    );
  }
  const payload = await response.json();
  if (!response.ok) {
    throw new Error(payload.message || payload.error || fallbackMessage);
  }
  return payload;
}

function splitPatternLines(value) {
  return String(value || "")
    .split(/\r?\n/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function joinPatternLines(value) {
  return Array.isArray(value) ? value.join("\n") : "";
}

function emptySelectLabel(label) {
  return `Selecione ${label}`;
}

function uniqueOptions(values) {
  return [...new Set((values || []).map((item) => String(item || "").trim()).filter(Boolean))];
}

function ensureOption(values, current) {
  const options = uniqueOptions(values);
  const normalizedCurrent = String(current || "").trim();
  if (normalizedCurrent && !options.includes(normalizedCurrent)) {
    options.unshift(normalizedCurrent);
  }
  return options;
}

function setSelectOptions(select, values, currentValue = "", placeholder = "Selecione") {
  if (!select) {
    return;
  }
  const options = ensureOption(values, currentValue);
  select.innerHTML = [`<option value="">${escapeHtml(placeholder)}</option>`]
    .concat(options.map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`))
    .join("");
  select.value = String(currentValue || "").trim();
}

function normalizeTaxonomyRealSource(payload) {
  const source = payload?.data || payload?.source || payload;
  if (!source || typeof source !== "object") {
    return null;
  }
  const bancas = Array.isArray(source.bancas) ? source.bancas : [];
  const taxonomia = Array.isArray(source.taxonomia) ? source.taxonomia : [];
  const competenciasPorCategoria = Array.isArray(source.competenciasPorCategoria) ? source.competenciasPorCategoria : [];
  if (!bancas.length && !taxonomia.length && !competenciasPorCategoria.length) {
    return null;
  }
  return {
    extractedAt: String(source.extractedAt || ""),
    bancas,
    taxonomia,
    competenciasPorCategoria,
  };
}

async function tryLoadTaxonomyRealEndpoint(url) {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  const payload = await response.json();
  const normalized = normalizeTaxonomyRealSource(payload);
  if (!normalized) {
    throw new Error("payload invalido");
  }
  return normalized;
}

async function loadTaxonomyReal() {
  if (state.taxonomyReal && !state.taxonomyReal.unavailable) {
    return state.taxonomyReal;
  }
  if (state.taxonomyRealPromise) {
    return state.taxonomyRealPromise;
  }
  const endpoints = ["/api/taxonomia-real", "/api/taxonomia-real/source", "/api/review-taxonomy"];
  state.taxonomyRealPromise = (async () => {
    for (const endpoint of endpoints) {
      try {
        const loaded = await tryLoadTaxonomyRealEndpoint(endpoint);
        state.taxonomyReal = loaded;
        state.taxonomyRealPromise = null;
        return loaded;
      } catch {
        // tenta o proximo endpoint
      }
    }
    state.taxonomyReal = {
      extractedAt: "",
      bancas: [],
      taxonomia: [],
      competenciasPorCategoria: [],
      unavailable: true,
    };
    state.taxonomyRealPromise = null;
    return state.taxonomyReal;
  })();
  return state.taxonomyRealPromise;
}

function taxonomyBankOptions() {
  return uniqueOptions((state.taxonomyReal?.bancas || []).map((item) => item?.banca));
}

function taxonomyCategories() {
  return uniqueOptions((state.taxonomyReal?.taxonomia || []).map((item) => item?.categoria));
}

function taxonomyCategoryEntry(category) {
  return (state.taxonomyReal?.taxonomia || []).find((item) => String(item?.categoria || "").trim() === String(category || "").trim());
}

function taxonomyCompetenciasEntry(category) {
  return (state.taxonomyReal?.competenciasPorCategoria || []).find(
    (item) => String(item?.categoria || "").trim() === String(category || "").trim(),
  );
}

function taxonomySubcategories(category) {
  return uniqueOptions((taxonomyCategoryEntry(category)?.subcategorias || []).map((item) => item?.subcategoria));
}

function taxonomySubjects(category, subcategory) {
  const entry = taxonomyCategoryEntry(category);
  const sub = (entry?.subcategorias || []).find(
    (item) => String(item?.subcategoria || "").trim() === String(subcategory || "").trim(),
  );
  return uniqueOptions(sub?.assuntos || []);
}

function taxonomyCompetencias(category) {
  return uniqueOptions((taxonomyCompetenciasEntry(category)?.competencias || []).map((item) => item?.competencia));
}

function taxonomyHabilidades(category, competencia) {
  const entry = taxonomyCompetenciasEntry(category);
  const comp = (entry?.competencias || []).find(
    (item) => String(item?.competencia || "").trim() === String(competencia || "").trim(),
  );
  return uniqueOptions(comp?.habilidades || []);
}

function updateQuestionTaxonomyHint(message, isError = false) {
  if (!elements.questionTaxonomyHint) {
    return;
  }
  elements.questionTaxonomyHint.textContent = message;
  elements.questionTaxonomyHint.classList.toggle("error", isError);
}

function syncPatternBancaOptions(preferredValue = "") {
  const currentValue = preferredValue || elements.patternBancaInput.value || "";
  const options = taxonomyBankOptions();
  setSelectOptions(elements.patternBancaInput, options, currentValue, "Selecione a banca");
}

function setQuestionTaxonomyDisabled(disabled) {
  for (const element of [
    elements.questionCategoria,
    elements.questionSubcategoria,
    elements.questionAssunto,
    elements.questionCompetencia,
    elements.questionHabilidade,
  ]) {
    if (element) {
      element.disabled = disabled;
    }
  }
}

function syncQuestionTaxonomyOptions(values = {}) {
  const categoria = String(values.categoria ?? elements.questionCategoria.value ?? "").trim();
  const subcategoria = String(values.subcategoria ?? elements.questionSubcategoria.value ?? "").trim();
  const assunto = String(values.assunto ?? elements.questionAssunto.value ?? "").trim();
  const competencia = String(values.competencia ?? elements.questionCompetencia.value ?? "").trim();
  const habilidade = String(values.habilidade ?? elements.questionHabilidade.value ?? "").trim();

  setSelectOptions(elements.questionCategoria, taxonomyCategories(), categoria, emptySelectLabel("a categoria"));
  setSelectOptions(elements.questionSubcategoria, taxonomySubcategories(categoria), subcategoria, emptySelectLabel("a subcategoria"));
  setSelectOptions(elements.questionAssunto, taxonomySubjects(categoria, subcategoria), assunto, emptySelectLabel("o assunto"));
  setSelectOptions(elements.questionCompetencia, taxonomyCompetencias(categoria), competencia, emptySelectLabel("a competencia"));
  setSelectOptions(elements.questionHabilidade, taxonomyHabilidades(categoria, competencia), habilidade, emptySelectLabel("a habilidade"));
}

async function prepareQuestionTaxonomyEditor(question) {
  const categoria = question?.taxonomia_area || question?.categoria || "";
  const subcategoria = question?.taxonomia_disciplina || question?.subcategoria || "";
  const assunto = question?.taxonomia_assunto || question?.assunto || "";
  const competencia = question?.competencia || "";
  const habilidade = question?.habilidade || "";
  const source = await loadTaxonomyReal();
  syncPatternBancaOptions(currentJobBanca());
  if (source?.unavailable) {
    updateQuestionTaxonomyHint(
      "Taxonomia real indisponivel nesta versao do servidor. Os selects mostram o valor atual e serao liberados quando o endpoint do espelho estiver ativo.",
      true,
    );
    setQuestionTaxonomyDisabled(true);
    setSelectOptions(elements.questionCategoria, [categoria], categoria, emptySelectLabel("a categoria"));
    setSelectOptions(elements.questionSubcategoria, [subcategoria], subcategoria, emptySelectLabel("a subcategoria"));
    setSelectOptions(elements.questionAssunto, [assunto], assunto, emptySelectLabel("o assunto"));
    setSelectOptions(elements.questionCompetencia, [competencia], competencia, emptySelectLabel("a competencia"));
    setSelectOptions(elements.questionHabilidade, [habilidade], habilidade, emptySelectLabel("a habilidade"));
    return;
  }
  updateQuestionTaxonomyHint(
    source.extractedAt
      ? `Taxonomia real carregada. Fonte oficial extraida em ${formatTime(source.extractedAt)}.`
      : "Taxonomia real carregada da fonte oficial.",
  );
  setQuestionTaxonomyDisabled(false);
  syncQuestionTaxonomyOptions({ categoria, subcategoria, assunto, competencia, habilidade });
}

function splitAliasList(value) {
  return String(value || "")
    .split(/[,;\r?\n]+/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function roleLabel(role) {
  return {
    numero_questao: "Numero",
    texto_complementar: "Texto complementar",
    imagem_cloudinary: "Imagem Cloudinary",
    enunciado: "Enunciado",
    alternativas: "Alternativas",
    separador: "Separador",
    ignorar: "Ignorar",
  }[role] || role || "Exemplo";
}

function renderPatternVisualExamples() {
  const items = Array.isArray(state.patternVisualExamples) ? state.patternVisualExamples : [];
  elements.patternVisualCount.textContent = String(items.length);
  elements.patternVisualList.innerHTML = items.length
    ? items
        .map(
          (item) => `
            <article class="pattern-visual-card">
              <img src="${escapeHtml(item.url || "")}" alt="">
              <div>
                <strong>${escapeHtml(item.label || "Exemplo visual")}</strong>
                <span>${escapeHtml(roleLabel(item.role))}</span>
                <p>${escapeHtml(item.notes || "")}</p>
              </div>
            </article>
          `,
        )
        .join("")
    : `<div class="pattern-visual-empty">Nenhum exemplo visual salvo</div>`;
}

function guessBancaFromName(name) {
  const upper = String(name || "").toUpperCase();
  if (upper.includes("FUVEST")) {
    return "FUVEST";
  }
  if (upper.includes("ENEM")) {
    return "ENEM";
  }
  if (upper.includes("ACAFE")) {
    return "ACAFE";
  }
  return "";
}

function fallbackBancaFromName(name) {
  const guessed = guessBancaFromName(name);
  if (guessed) {
    return guessed;
  }
  const firstToken = String(name || "")
    .replace(/\.[^.]+$/, "")
    .split(/[_\s-]+/)
    .map((item) => item.trim())
    .find(Boolean);
  return firstToken ? firstToken.toUpperCase() : "";
}

function currentJobBanca() {
  const result = state.currentJob?.result || {};
  const items = Array.isArray(result.reviewItems) ? result.reviewItems : [];
  const itemBanca = items
    .map((entry) => String(entry.banca || "").trim())
    .find((value) => value && !/^(SEM_BANCA|BANCA|NOVA_BANCA)$/i.test(value));
  return (
    itemBanca ||
    fallbackBancaFromName(state.currentJob?.filename || state.pdfFile?.name || "") ||
    elements.patternBancaInput.value.trim()
  );
}

function patternFormData() {
  return {
    banca: elements.patternBancaInput.value.trim(),
    aliases: splitAliasList(elements.patternAliasesInput.value),
    status: "treinado_manual",
    questionMarkers: splitPatternLines(elements.patternQuestionMarkers.value),
    alternativeMarkers: splitPatternLines(elements.patternAlternativeMarkers.value),
    textBaseRules: splitPatternLines(elements.patternTextBaseRules.value),
    statementRules: splitPatternLines(elements.patternStatementRules.value),
    imageRules: splitPatternLines(elements.patternImageRules.value),
    layoutRules: splitPatternLines(elements.patternLayoutRules.value),
    examples: splitPatternLines(elements.patternExamples.value),
    learnedInsights: splitPatternLines(elements.patternInsights.value),
    visualExamples: state.patternVisualExamples,
  };
}

function fillPatternForm(pattern) {
  syncPatternBancaOptions(pattern?.banca || elements.patternBancaInput.value || "");
  elements.patternAliasesInput.value = Array.isArray(pattern?.aliases) ? pattern.aliases.join(", ") : "";
  elements.patternQuestionMarkers.value = joinPatternLines(pattern?.questionMarkers);
  elements.patternAlternativeMarkers.value = joinPatternLines(pattern?.alternativeMarkers);
  elements.patternTextBaseRules.value = joinPatternLines(pattern?.textBaseRules);
  elements.patternStatementRules.value = joinPatternLines(pattern?.statementRules);
  elements.patternImageRules.value = joinPatternLines(pattern?.imageRules);
  elements.patternLayoutRules.value = joinPatternLines(pattern?.layoutRules);
  elements.patternExamples.value = joinPatternLines(pattern?.examples);
  elements.patternInsights.value = joinPatternLines(pattern?.learnedInsights);
  state.patternVisualExamples = Array.isArray(pattern?.visualExamples) ? pattern.visualExamples : [];
  renderPatternVisualExamples();
  elements.patternSubtitle.textContent = pattern?.banca ? `${pattern.banca} carregada` : "Novo padrao";
  elements.patternMeta.textContent = pattern?.updatedAt ? `Atualizado em ${formatTime(pattern.updatedAt)}` : "Uma regra por linha.";
}

async function loadBancaPattern() {
  const banca = elements.patternBancaInput.value.trim();
  if (!banca) {
    elements.patternSubtitle.textContent = "Informe a banca";
    return;
  }
  elements.patternLoadBtn.disabled = true;
  try {
    const response = await fetch(`/api/banca-patterns/${encodeURIComponent(banca)}`);
    if (response.status === 404) {
      fillPatternForm({ banca });
      return;
    }
    const payload = await readJsonResponse(response, "Falha ao relembrar padrao.");
    fillPatternForm(payload);
  } finally {
    elements.patternLoadBtn.disabled = false;
  }
}

function openPatternModal() {
  if (!state.currentJob?.result || !["review", "completed"].includes(state.currentJob?.status || "")) {
    setState("Finalize a extracao antes de revisar a banca");
    return;
  }
  const guessed = currentJobBanca() || "NOVA_BANCA";
  syncPatternBancaOptions(guessed);
  elements.patternModal.hidden = false;
  loadTaxonomyReal()
    .then(() => syncPatternBancaOptions(guessed))
    .catch(() => syncPatternBancaOptions(guessed));
  loadBancaPattern().catch((error) => {
    elements.patternSubtitle.textContent = error.message;
  });
  createIcons();
}

function closePatternModal() {
  elements.patternModal.hidden = true;
}

async function saveBancaPattern() {
  const data = patternFormData();
  if (!data.banca) {
    elements.patternSubtitle.textContent = "Informe a banca";
    return;
  }
  elements.patternSaveBtn.disabled = true;
  try {
    const response = await fetch("/api/banca-patterns", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
    const payload = await readJsonResponse(response, "Falha ao salvar padrao.");
    fillPatternForm(payload);
    setState("Padrao salvo");
  } finally {
    elements.patternSaveBtn.disabled = false;
  }
}

async function saveCurrentJobBancaMemory() {
  if (!state.currentJobId) {
    elements.patternSubtitle.textContent = "Suba e processe um PDF antes de salvar a memoria.";
    return;
  }
  const data = patternFormData();
  data.banca = data.banca || currentJobBanca() || "NOVA_BANCA";
  elements.patternBancaInput.value = data.banca;
  elements.patternSaveJobBtn.disabled = true;
  elements.patternSaveBtn.disabled = true;
  try {
    const response = await fetch(`/api/jobs/${state.currentJobId}/banca-memory`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        banca: data.banca,
        pattern: data,
      }),
    });
    const payload = await readJsonResponse(response, "Falha ao salvar memoria da banca.");
    fillPatternForm(payload.pattern);
    elements.patternSubtitle.textContent = `Memoria salva para ${payload.pattern?.banca || data.banca}`;
    elements.patternMeta.textContent = `${payload.addedImages || 0} imagem(ns) deste PDF anexada(s).`;
    setState("Memoria da banca salva");
    pollJob().catch(() => {});
  } finally {
    elements.patternSaveJobBtn.disabled = false;
    elements.patternSaveBtn.disabled = false;
  }
}

async function uploadPatternImage(file, fallbackLabel = "") {
  const banca = elements.patternBancaInput.value.trim();
  if (!banca) {
    elements.patternSubtitle.textContent = "Informe a banca";
    return;
  }
  if (!file) {
    elements.patternSubtitle.textContent = "Escolha uma imagem";
    return;
  }

  elements.patternImageAddBtn.disabled = true;
  try {
    const form = new FormData();
    form.append("image", file);
    form.append("role", elements.patternImageRole.value);
    form.append("label", elements.patternImageLabel.value.trim() || fallbackLabel || file.name);
    form.append("notes", elements.patternImageNotes.value.trim());

    const response = await fetch(`/api/banca-patterns/${encodeURIComponent(banca)}/images`, {
      method: "POST",
      body: form,
    });
    const payload = await readJsonResponse(response, "Falha ao adicionar imagem.");
    fillPatternForm(payload);
    elements.patternImageInput.value = "";
    elements.patternImageLabel.value = "";
    elements.patternImageNotes.value = "";
    elements.patternSubtitle.textContent = "Exemplo visual salvo";
  } finally {
    elements.patternImageAddBtn.disabled = false;
  }
}

async function addPatternImage() {
  await uploadPatternImage(elements.patternImageInput.files?.[0]);
}

function handlePatternPaste(event) {
  if (elements.patternModal.hidden) {
    return;
  }
  const items = Array.from(event.clipboardData?.items || []);
  const imageItem = items.find((item) => item.type.startsWith("image/"));
  const file = imageItem?.getAsFile();
  if (!file) {
    return;
  }
  event.preventDefault();
  uploadPatternImage(file, "Imagem colada").catch((error) => {
    elements.patternSubtitle.textContent = error.message;
  });
}

function renderLogs(logs) {
  elements.eventLog.innerHTML = logs
    .slice()
    .reverse()
    .map(
      (log) => `
        <li class="log-item ${log.level}" data-source="${log.source}">
          <div class="log-head">
            <span><i data-lucide="${sourceIcon(log.source)}"></i>${log.source}</span>
            <time>${formatTime(log.at)}</time>
          </div>
          <strong>${log.message}</strong>
          ${log.detail ? `<p>${log.detail}</p>` : ""}
        </li>
      `,
    )
    .join("");
  createIcons();
}

function setApiStates(job) {
  const logs = job.logs || [];
  const pythonSeen = logs.some((log) => log.source === "python");
  const cloudLog = logs.findLast?.((log) => log.source === "cloudinary") || [...logs].reverse().find((log) => log.source === "cloudinary");
  const documentAiLog =
    logs.findLast?.((log) => log.source === "documentai") || [...logs].reverse().find((log) => log.source === "documentai");
  const googleLog = logs.findLast?.((log) => log.source === "google") || [...logs].reverse().find((log) => log.source === "google");
  const openaiLog = logs.findLast?.((log) => log.source === "openai") || [...logs].reverse().find((log) => log.source === "openai");

  elements.pythonState.textContent = pythonSeen ? job.status : "idle";
  elements.cloudinaryState.textContent = cloudLog ? cloudLog.level : "check";
  elements.documentAiState.textContent = documentAiLog ? documentAiLog.level : "check";
  elements.googleState.textContent = googleLog ? googleLog.level : "check";
  elements.openaiState.textContent = openaiLog ? openaiLog.level : "check";
}

function updateMetrics(job) {
  const result = job.result || {};
  const audit = result.audit || {};
  const layout = result.layoutSummary || {};
  const association = result.assetAssociation?.summary || audit.image_association || {};
  elements.questionsMetric.textContent = audit.total_questions || 0;
  const assignedAssets = association.assigned_assets || 0;
  const totalAssets = association.public_assets || layout.total_assets || 0;
  elements.assetsMetric.textContent = totalAssets ? `${assignedAssets}/${totalAssets}` : "0";
  elements.uploadsMetric.textContent = result.localExport?.path ? "salvo" : result.localExport?.error ? "erro" : "pendente";
  elements.csvPreview.textContent = result.csvPreview || csvPreviewPlaceholder(job);
  state.currentCsv = result.csv || "";
  state.currentCsvFilename = result.filename || "questoes_para_banco.csv";
}

function criticalReviewCount(job) {
  const result = job?.result || {};
  const summary = result.reviewSummary || {};
  const explicit = Number(summary.critical_issues || 0);
  if (Number.isFinite(explicit) && explicit > 0) {
    return explicit;
  }
  const items = Array.isArray(result.reviewItems) ? result.reviewItems : [];
  return items.filter((item) => {
    const status = String(item.review_status || "");
    const issues = String(item.issues || "");
    return status === "bloqueio_revisao" || /texto_base_ausente|enunciado_vazio|alternativas_obrigatorias|questao_fora_template|status_validacao_desconhecido/i.test(issues);
  }).length;
}

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value));
}

function cropImageSize() {
  return {
    width: elements.cropPageImage.clientWidth || 1,
    height: elements.cropPageImage.clientHeight || 1,
  };
}

function bboxToBox(bbox, editor) {
  const size = cropImageSize();
  const pageWidth = Number(editor.pageWidth) || 1;
  const pageHeight = Number(editor.pageHeight) || 1;
  const x0 = clamp((Number(bbox[0]) / pageWidth) * size.width, 0, size.width);
  const y0 = clamp((Number(bbox[1]) / pageHeight) * size.height, 0, size.height);
  const x1 = clamp((Number(bbox[2]) / pageWidth) * size.width, 0, size.width);
  const y1 = clamp((Number(bbox[3]) / pageHeight) * size.height, 0, size.height);
  return {
    left: Math.min(x0, x1),
    top: Math.min(y0, y1),
    width: Math.max(28, Math.abs(x1 - x0)),
    height: Math.max(28, Math.abs(y1 - y0)),
  };
}

function boxToBbox(box, editor) {
  const size = cropImageSize();
  const pageWidth = Number(editor.pageWidth) || 1;
  const pageHeight = Number(editor.pageHeight) || 1;
  return [
    (box.left / size.width) * pageWidth,
    (box.top / size.height) * pageHeight,
    ((box.left + box.width) / size.width) * pageWidth,
    ((box.top + box.height) / size.height) * pageHeight,
  ].map((value) => Math.round(value * 100) / 100);
}

function normalizeBox(box) {
  const size = cropImageSize();
  const minSize = 28;
  let left = Number(box.left) || 0;
  let top = Number(box.top) || 0;
  let width = Math.max(minSize, Number(box.width) || minSize);
  let height = Math.max(minSize, Number(box.height) || minSize);

  if (width > size.width) {
    width = size.width;
  }
  if (height > size.height) {
    height = size.height;
  }
  left = clamp(left, 0, Math.max(0, size.width - width));
  top = clamp(top, 0, Math.max(0, size.height - height));
  return { left, top, width, height };
}

function setCropBox(box) {
  if (!state.cropEditor) {
    return;
  }
  const normalized = normalizeBox(box);
  state.cropEditor.box = normalized;
  elements.cropBox.style.left = `${normalized.left}px`;
  elements.cropBox.style.top = `${normalized.top}px`;
  elements.cropBox.style.width = `${normalized.width}px`;
  elements.cropBox.style.height = `${normalized.height}px`;
  updateCropMeta();
}

function updateCropMeta() {
  const editor = state.cropEditor;
  if (!editor?.box) {
    elements.cropMeta.textContent = "Sem corte selecionado";
    return;
  }
  const bbox = boxToBbox(editor.box, editor);
  const width = Math.round(bbox[2] - bbox[0]);
  const height = Math.round(bbox[3] - bbox[1]);
  elements.cropMeta.textContent = `bbox ${bbox.map((value) => value.toFixed(1)).join(", ")} | ${width} x ${height} pt`;
}

function closeCropEditor() {
  elements.cropModal.hidden = true;
  elements.cropPageImage.removeAttribute("src");
  state.cropEditor = null;
}

function setCropSaveLabel(label) {
  elements.cropSaveBtn.innerHTML = `<i data-lucide="save"></i>${escapeHtml(label)}`;
}

function configureCropModal({ title, subtitle, canRemove, showLearning, saveLabel }) {
  elements.cropTitle.textContent = title;
  elements.cropSubtitle.textContent = subtitle;
  elements.cropRemoveImageBtn.hidden = !canRemove;
  elements.cropRemoveImageBtn.disabled = !canRemove;
  const learnToggle = elements.cropLearnInput.closest(".learn-toggle");
  if (learnToggle) {
    learnToggle.hidden = !showLearning;
  }
  elements.cropLearnInput.checked = true;
  setCropSaveLabel(saveLabel);
}

async function openCropEditor(index) {
  if (!state.currentJobId) {
    return;
  }
  const response = await fetch(`/api/jobs/${state.currentJobId}/editor/${index}`);
  const data = await readJsonResponse(response, "Nao foi possivel abrir o editor de corte.");
  state.cropEditor = {
    mode: "edit-crop",
    ...data,
    originalBbox: [...data.bbox],
    box: null,
  };
  configureCropModal({
    title: "Editar corte",
    subtitle: `${data.codigoQuestao || data.assetId} | pagina ${data.page}`,
    canRemove: Boolean(data.assetId),
    showLearning: true,
    saveLabel: "Salvar novo corte",
  });
  elements.cropModal.hidden = false;
  elements.cropPageImage.onload = () => {
    setCropBox(bboxToBox(data.bbox, state.cropEditor));
  };
  elements.cropPageImage.src = `${data.pageImageUrl}?v=${Date.now()}`;
  createIcons();
}

async function openAddImageEditor(code, page = "") {
  if (!state.currentJobId || !code) {
    return;
  }
  if (!elements.questionModal.hidden) {
    closeQuestionEditor();
  }
  const params = page ? `?page=${encodeURIComponent(page)}` : "";
  const response = await fetch(`/api/jobs/${state.currentJobId}/add-image-editor/${encodeURIComponent(code)}${params}`);
  const data = await readJsonResponse(response, "Nao foi possivel abrir a pagina da questao.");
  state.cropEditor = {
    mode: "add-image",
    ...data,
    originalBbox: [...data.bbox],
    box: null,
  };
  configureCropModal({
    title: "Adicionar imagem",
    subtitle: `${data.codigoQuestao || code} | pagina ${data.page}`,
    canRemove: false,
    showLearning: false,
    saveLabel: "Adicionar imagem",
  });
  elements.cropModal.hidden = false;
  elements.cropPageImage.onload = () => {
    setCropBox(bboxToBox(data.bbox, state.cropEditor));
  };
  elements.cropPageImage.src = `${data.pageImageUrl}?v=${Date.now()}`;
  createIcons();
}

function resizeCropBox(handle, dx, dy) {
  const editor = state.cropEditor;
  if (!editor?.dragStart) {
    return;
  }
  const size = cropImageSize();
  const start = editor.dragStart.box;
  const minSize = 28;
  let left = start.left;
  let top = start.top;
  let right = start.left + start.width;
  let bottom = start.top + start.height;

  if (handle.includes("w")) {
    left += dx;
  }
  if (handle.includes("e")) {
    right += dx;
  }
  if (handle.includes("n")) {
    top += dy;
  }
  if (handle.includes("s")) {
    bottom += dy;
  }

  left = clamp(left, 0, size.width - minSize);
  top = clamp(top, 0, size.height - minSize);
  right = clamp(right, minSize, size.width);
  bottom = clamp(bottom, minSize, size.height);

  if (right - left < minSize) {
    if (handle.includes("w")) {
      left = right - minSize;
    } else {
      right = left + minSize;
    }
  }
  if (bottom - top < minSize) {
    if (handle.includes("n")) {
      top = bottom - minSize;
    } else {
      bottom = top + minSize;
    }
  }

  setCropBox({ left, top, width: right - left, height: bottom - top });
}

function moveCropBox(dx, dy) {
  const editor = state.cropEditor;
  if (!editor?.dragStart) {
    return;
  }
  const start = editor.dragStart.box;
  setCropBox({
    ...start,
    left: start.left + dx,
    top: start.top + dy,
  });
}

function cropPointerPoint(event) {
  const rect = elements.cropPageImage.getBoundingClientRect();
  return {
    x: clamp(event.clientX - rect.left, 0, rect.width),
    y: clamp(event.clientY - rect.top, 0, rect.height),
  };
}

function startCropDrag(event) {
  const editor = state.cropEditor;
  if (!editor?.box) {
    return;
  }
  event.preventDefault();
  const handle = event.target?.dataset?.handle || "move";
  state.cropEditor.dragStart = {
    pointerId: event.pointerId,
    mode: handle,
    x: event.clientX,
    y: event.clientY,
    box: { ...editor.box },
  };
  elements.cropBox.setPointerCapture?.(event.pointerId);
}

function startCropDraw(event) {
  const editor = state.cropEditor;
  if (!editor || event.target === elements.cropBox || elements.cropBox.contains(event.target)) {
    return;
  }
  event.preventDefault();
  const point = cropPointerPoint(event);
  const box = { left: point.x, top: point.y, width: 28, height: 28 };
  setCropBox(box);
  state.cropEditor.dragStart = {
    pointerId: event.pointerId,
    mode: "draw",
    x: event.clientX,
    y: event.clientY,
    origin: point,
    box,
  };
  elements.cropStage.setPointerCapture?.(event.pointerId);
}

function onCropPointerMove(event) {
  const editor = state.cropEditor;
  if (!editor?.dragStart) {
    return;
  }
  const dx = event.clientX - editor.dragStart.x;
  const dy = event.clientY - editor.dragStart.y;
  if (editor.dragStart.mode === "draw") {
    const origin = editor.dragStart.origin || { x: editor.dragStart.box.left, y: editor.dragStart.box.top };
    const point = cropPointerPoint(event);
    setCropBox({
      left: Math.min(origin.x, point.x),
      top: Math.min(origin.y, point.y),
      width: Math.abs(point.x - origin.x),
      height: Math.abs(point.y - origin.y),
    });
  } else if (editor.dragStart.mode === "move") {
    moveCropBox(dx, dy);
  } else {
    resizeCropBox(editor.dragStart.mode, dx, dy);
  }
}

function stopCropDrag() {
  if (state.cropEditor) {
    state.cropEditor.dragStart = null;
  }
}

function growCropBox(delta) {
  const editor = state.cropEditor;
  if (!editor?.box) {
    return;
  }
  const box = editor.box;
  setCropBox({
    left: box.left - delta,
    top: box.top - delta,
    width: box.width + delta * 2,
    height: box.height + delta * 2,
  });
}

function resetCropBox() {
  const editor = state.cropEditor;
  if (!editor) {
    return;
  }
  setCropBox(bboxToBox(editor.originalBbox, editor));
}

async function saveCropEditor() {
  const editor = state.cropEditor;
  if (!editor?.box || !state.currentJobId) {
    return;
  }
  const bbox = boxToBbox(editor.box, editor);
  elements.cropSaveBtn.disabled = true;
  setState(editor.mode === "add-image" ? "Adicionando imagem" : "Salvando crop");
  try {
    const endpoint = editor.mode === "add-image" ? `/api/jobs/${state.currentJobId}/add-image` : `/api/jobs/${state.currentJobId}/recrop`;
    const body =
      editor.mode === "add-image"
        ? {
            codigoQuestao: editor.codigoQuestao,
            page: editor.page,
            bbox,
          }
        : {
            assetId: editor.assetId,
            bbox,
            originalBbox: editor.originalBbox,
            padding: 0,
            learnFromCrop: elements.cropLearnInput.checked,
          };
    const response = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const payload = await readJsonResponse(response, editor.mode === "add-image" ? "Falha ao adicionar imagem." : "Falha ao salvar novo crop.");
    closeCropEditor();
    state.csvSheetLoadedFor = "";
    updateJob(payload);
  } finally {
    elements.cropSaveBtn.disabled = false;
  }
}

async function removeCropImage() {
  const editor = state.cropEditor;
  if (!editor?.assetId || !state.currentJobId) {
    return;
  }

  elements.cropRemoveImageBtn.disabled = true;
  elements.cropSaveBtn.disabled = true;
  setState("Removendo imagem");
  try {
    const response = await fetch(`/api/jobs/${state.currentJobId}/remove-image`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        assetId: editor.assetId,
        codigoQuestao: editor.codigoQuestao || "",
      }),
    });
    const payload = await readJsonResponse(response, "Falha ao remover imagem.");
    closeCropEditor();
    updateJob(payload);
  } finally {
    elements.cropRemoveImageBtn.disabled = false;
    elements.cropSaveBtn.disabled = false;
  }
}

function compactCellText(value) {
  return String(value ?? "").replace(/\s+/g, " ").trim();
}

function questionEntryCode(entry) {
  return entry?.code || entry?.row?.codigo_questao || entry?.question?.codigo_questao || "";
}

function reviewImageForQuestion(code) {
  const job = state.currentJob || {};
  const items = Array.isArray(job.result?.reviewItems) ? job.result.reviewItems : [];
  if (!code || !items.length) {
    return null;
  }
  const matches = items
    .map((item, index) => ({ item, index }))
    .filter(({ item }) => item.codigo_questao === code);
  const match = matches.find(({ item }) => item.review_url || item.image_url || item.review_local_path);
  if (!match) {
    return null;
  }
  const directUrl = match.item.review_url || match.item.image_url || "";
  const version = encodeURIComponent(
    `${match.item.review_local_path || directUrl}:${match.item.width || ""}x${match.item.height || ""}`,
  );
  return {
    url: directUrl || `/api/jobs/${job.id}/review-image/${match.index}?v=${version}`,
    label: directUrl ? "url pronta" : "imagem da revisao",
  };
}

function csvImageForEntry(entry) {
  const row = entry?.row || {};
  const code = questionEntryCode(entry);
  const publicUrl = String(row.imagem_url || "").trim();
  if (publicUrl) {
    return { url: publicUrl, label: "url no CSV" };
  }
  return reviewImageForQuestion(code);
}

function questionPageNumber(entry) {
  const question = entry?.question || {};
  const row = entry?.row || {};
  const raw = question.pagina ?? question.page ?? row.pagina ?? entry?.page;
  const page = Number.parseInt(String(raw ?? ""), 10);
  return Number.isFinite(page) && page > 0 ? page : 0;
}

function questionBBox(entry) {
  const bbox = entry?.question?.bbox;
  if (!Array.isArray(bbox) || bbox.length !== 4) {
    return null;
  }
  const values = bbox.map((value) => Number(value));
  if (!values.every((value) => Number.isFinite(value)) || values[2] <= values[0] || values[3] <= values[1]) {
    return null;
  }
  return values;
}

function questionPageSize(entry) {
  const question = entry?.question || {};
  const width = Number(question.page_width || question.pageWidth || 0);
  const height = Number(question.page_height || question.pageHeight || 0);
  return width > 0 && height > 0 ? { width, height } : null;
}

function pageReviewClass(entry) {
  const status = String(entry?.question?.status_validacao || entry?.question?.review_status || "").toLowerCase();
  if (questionEntryReady(entry)) {
    return "ok";
  }
  if (status.includes("bloqueio") || status.includes("blocked")) {
    return "blocked";
  }
  return "needs";
}

function pageReviewRows() {
  const rows = Array.isArray(state.csvQuestions) ? state.csvQuestions : [];
  return rows
    .map((entry) => ({
      entry,
      code: questionEntryCode(entry),
      page: questionPageNumber(entry),
      bbox: questionBBox(entry),
      size: questionPageSize(entry),
    }))
    .filter((row) => row.page > 0)
    .sort((left, right) => {
      if (left.page !== right.page) {
        return left.page - right.page;
      }
      const leftBox = left.bbox || [0, 0, 0, 0];
      const rightBox = right.bbox || [0, 0, 0, 0];
      return leftBox[1] - rightBox[1] || leftBox[0] - rightBox[0] || left.code.localeCompare(right.code);
    });
}

function syncPageReviewSelect(pages) {
  if (!elements.pageReviewSelect) {
    return "";
  }
  const current = Number.parseInt(String(state.pageReviewPage || elements.pageReviewSelect.value || ""), 10);
  const selected = pages.includes(current) ? current : pages[0];
  state.pageReviewPage = selected ? String(selected) : "";
  elements.pageReviewSelect.innerHTML = pages
    .map((page) => `<option value="${page}" ${page === selected ? "selected" : ""}>Pagina ${page}</option>`)
    .join("");
  elements.pageReviewSelect.disabled = pages.length <= 1;
  return state.pageReviewPage;
}

function syncPageReviewTargetSelect(pageRows) {
  if (!elements.pageReviewTargetSelect || !elements.pageReviewAddImageBtn) {
    return;
  }
  const current = elements.pageReviewTargetSelect.value;
  const rows = pageReviewRows();
  const targetRows = rows.filter((row) => row.code);
  const preferred = pageRows.find((row) => row.code)?.code || targetRows[0]?.code || "";
  const selected = targetRows.some((row) => row.code === current) ? current : preferred;
  elements.pageReviewTargetSelect.innerHTML = targetRows
    .map((row) => {
      const label = `${row.code} - pag. ${row.page}`;
      return `<option value="${escapeHtml(row.code)}" ${row.code === selected ? "selected" : ""}>${escapeHtml(label)}</option>`;
    })
    .join("");
  elements.pageReviewTargetSelect.disabled = !targetRows.length;
  elements.pageReviewAddImageBtn.disabled = !targetRows.length;
}

function renderPageReview() {
  if (!elements.pageReviewPanel || !elements.pageReviewState || !elements.pageReviewList || !elements.pageReviewOverlay) {
    return;
  }
  const rows = pageReviewRows();
  if (!state.currentJob?.result || !rows.length) {
    elements.pageReviewPanel.hidden = true;
    elements.pageReviewOverlay.innerHTML = "";
    elements.pageReviewList.innerHTML = "";
    return;
  }

  const pages = [...new Set(rows.map((row) => row.page))];
  const selectedPage = Number.parseInt(syncPageReviewSelect(pages), 10);
  const pageRows = rows.filter((row) => row.page === selectedPage);
  const boxes = pageRows.filter((row) => row.bbox && row.size);
  syncPageReviewTargetSelect(pageRows);
  elements.pageReviewPanel.hidden = false;
  elements.pageReviewState.textContent = `${boxes.length}/${pageRows.length} com area`;

  const imageSrc = `/api/jobs/${state.currentJobId}/page-image/${selectedPage}`;
  if (elements.pageReviewImage && elements.pageReviewImage.getAttribute("src") !== imageSrc) {
    elements.pageReviewImage.src = imageSrc;
  }

  elements.pageReviewOverlay.innerHTML = boxes
    .map((row) => {
      const [x0, y0, x1, y1] = row.bbox;
      const { width, height } = row.size;
      const left = clamp((x0 / width) * 100, 0, 100);
      const top = clamp((y0 / height) * 100, 0, 100);
      const boxWidth = clamp(((x1 - x0) / width) * 100, 0.5, 100 - left);
      const boxHeight = clamp(((y1 - y0) / height) * 100, 0.5, 100 - top);
      return `
        <button type="button" class="page-review-box ${pageReviewClass(row.entry)}" data-page-edit="${escapeHtml(row.code)}" style="left:${left}%;top:${top}%;width:${boxWidth}%;height:${boxHeight}%;">
          <span>${escapeHtml(row.code)}</span>
        </button>
      `;
    })
    .join("");

  elements.pageReviewList.innerHTML = pageRows
    .map((row) => {
      const question = row.entry?.question || {};
      const image = csvImageForEntry(row.entry);
      const code = row.code;
      const ready = questionEntryReady(row.entry);
      return `
        <article class="page-review-item ${pageReviewClass(row.entry)}">
          <label class="review-check">
            <input type="checkbox" data-page-check="${escapeHtml(code)}" ${ready ? "checked" : ""} ${code ? "" : "disabled"}>
            <strong>${escapeHtml(code || `Pagina ${row.page}`)}</strong>
          </label>
          <p>${escapeHtml(compactCellText(question.enunciado || row.entry?.row?.enunciado || "Sem enunciado"))}</p>
          <div class="page-review-actions">
            ${
              code
                ? `<button type="button" class="mini-btn compact" data-page-edit="${escapeHtml(code)}"><i data-lucide="file-pen-line"></i>Editar</button>`
                : ""
            }
            ${
              code && !image
                ? `<button type="button" class="mini-btn compact" data-page-add-image="${escapeHtml(code)}"><i data-lucide="image-plus"></i>Imagem</button>`
                : ""
            }
            <span>${row.bbox ? "com area" : "sem area"}</span>
          </div>
        </article>
      `;
    })
    .join("");

  elements.pageReviewOverlay.querySelectorAll("[data-page-edit]").forEach((button) => {
    button.addEventListener("click", () => {
      openQuestionEditor(button.getAttribute("data-page-edit") || "").catch((error) => {
        renderLogs([{ id: 1, at: new Date().toISOString(), source: "system", level: "error", message: "Erro ao abrir questao", detail: error.message }]);
      });
    });
  });
  elements.pageReviewList.querySelectorAll("[data-page-edit]").forEach((button) => {
    button.addEventListener("click", () => {
      openQuestionEditor(button.getAttribute("data-page-edit") || "").catch((error) => {
        renderLogs([{ id: 1, at: new Date().toISOString(), source: "system", level: "error", message: "Erro ao abrir questao", detail: error.message }]);
      });
    });
  });
  elements.pageReviewList.querySelectorAll("[data-page-add-image]").forEach((button) => {
    button.addEventListener("click", () => {
      openAddImageEditor(button.getAttribute("data-page-add-image") || "").catch((error) => {
        renderLogs([{ id: 1, at: new Date().toISOString(), source: "system", level: "error", message: "Erro ao adicionar imagem", detail: error.message }]);
      });
    });
  });
  elements.pageReviewList.querySelectorAll("[data-page-check]").forEach((input) => {
    input.addEventListener("change", () => {
      toggleQuestionCheck(input.getAttribute("data-page-check") || "", input.checked);
    });
  });
  createIcons();
}

function questionRecordReady(entry) {
  const question = entry?.question || {};
  const status = String(question.status_validacao || question.review_status || "").trim().toLowerCase();
  return Boolean(entry?.ready) || /^(aprovada_manual|pronta_para_exportacao|aprovada_pre_export|revisada)$/.test(status);
}

function questionEntryReady(entry) {
  const code = questionEntryCode(entry);
  if (code && Object.prototype.hasOwnProperty.call(state.questionChecks, code)) {
    return Boolean(state.questionChecks[code]);
  }
  return questionRecordReady(entry);
}

function syncQuestionChecksFromCsv() {
  state.csvQuestions.forEach((entry) => {
    const code = questionEntryCode(entry);
    if (code) {
      state.questionChecks[code] = questionRecordReady(entry);
    }
  });
}

function renderCsvSheetMessage(message, stateLabel = "Aviso") {
  if (!elements.csvSheet || !elements.csvSheetState) {
    return;
  }
  elements.csvSheetState.textContent = stateLabel;
  elements.csvSheet.innerHTML = `
    <tbody>
      <tr>
        <td class="csv-sheet-empty">${escapeHtml(message)}</td>
      </tr>
    </tbody>
  `;
}

function upsertCsvQuestion(payload) {
  if (!payload?.code) {
    return;
  }
  const existingIndex = state.csvQuestions.findIndex((entry) => questionEntryCode(entry) === payload.code);
  const previous = existingIndex >= 0 ? state.csvQuestions[existingIndex] : {};
  const next = {
    ...previous,
    code: payload.code,
    ready: payload.ready,
    row: payload.row || previous.row || {},
    csvLine: payload.csvLine || previous.csvLine || "",
    question: payload.question || previous.question || {},
  };
  if (existingIndex >= 0) {
    state.csvQuestions.splice(existingIndex, 1, next);
  } else {
    state.csvQuestions.push(next);
  }
  state.questionChecks[payload.code] = questionRecordReady(next);
  renderCsvSheet();
  renderPageReview();
}

function renderCsvSheet() {
  if (!elements.csvSheet || !elements.csvSheetState) {
    return;
  }
  const rows = Array.isArray(state.csvQuestions) ? state.csvQuestions : [];
  if (!state.currentJob?.result) {
    renderCsvSheetMessage("Aguardando questoes", "Aguardando");
    return;
  }
  if (!rows.length) {
    renderCsvSheetMessage("Nenhuma linha carregada", "Sem linhas");
    return;
  }

  const checked = rows.filter((entry) => questionEntryReady(entry)).length;
  elements.csvSheetState.textContent = `${checked}/${rows.length} prontas`;
  elements.csvSheet.innerHTML = `
    <thead>
      <tr>
        <th>Pronta</th>
        <th>Codigo</th>
        <th>Enunciado</th>
        <th>Imagem</th>
        <th>A</th>
        <th>B</th>
        <th>C</th>
        <th>D</th>
        <th>E</th>
        <th>Correta</th>
        <th>Editar</th>
      </tr>
    </thead>
    <tbody>
      ${rows
        .map((entry) => {
          const row = entry.row || {};
          const code = questionEntryCode(entry);
          const ready = questionEntryReady(entry);
          const image = csvImageForEntry(entry);
          return `
            <tr class="${ready ? "ready" : ""}">
              <td>
                <input type="checkbox" data-sheet-check="${escapeHtml(code)}" ${ready ? "checked" : ""} ${code ? "" : "disabled"}>
              </td>
              <td class="csv-code">${escapeHtml(code)}</td>
              <td class="csv-main">${escapeHtml(compactCellText(row.enunciado))}</td>
              <td class="csv-image-cell">
                ${
                  image?.url
                    ? `<div class="csv-image-preview"><img src="${escapeHtml(image.url)}" alt=""><span>${escapeHtml(image.label)}</span></div>`
                    : `<div class="csv-no-image-action"><span class="csv-no-image">sem imagem</span>${
                        code ? `<button type="button" class="mini-btn" data-sheet-add-image="${escapeHtml(code)}"><i data-lucide="image-plus"></i>Adicionar</button>` : ""
                      }</div>`
                }
              </td>
              <td>${escapeHtml(compactCellText(row.alternativa_a))}</td>
              <td>${escapeHtml(compactCellText(row.alternativa_b))}</td>
              <td>${escapeHtml(compactCellText(row.alternativa_c))}</td>
              <td>${escapeHtml(compactCellText(row.alternativa_d))}</td>
              <td>${escapeHtml(compactCellText(row.alternativa_e))}</td>
              <td>${escapeHtml(row.alternativa_correta || "")}</td>
              <td>
                ${
                  code
                    ? `<button type="button" class="mini-btn sheet-edit" data-sheet-edit="${escapeHtml(code)}"><i data-lucide="file-pen-line"></i>Editar</button>`
                    : ""
                }
              </td>
            </tr>
          `;
        })
        .join("")}
    </tbody>
  `;

  elements.csvSheet.querySelectorAll("[data-sheet-check]").forEach((input) => {
    input.addEventListener("change", () => {
      const code = input.getAttribute("data-sheet-check") || "";
      const checkedNow = input.checked;
      setQuestionReady(code, checkedNow).catch((error) => {
        renderLogs([
          {
            id: 1,
            at: new Date().toISOString(),
            source: "system",
            level: "error",
            message: "Erro ao marcar questao",
            detail: error.message,
          },
        ]);
      });
    });
  });
  elements.csvSheet.querySelectorAll("[data-sheet-edit]").forEach((button) => {
    button.addEventListener("click", () => {
      openQuestionEditor(button.getAttribute("data-sheet-edit") || "").catch((error) => {
        renderLogs([
          {
            id: 1,
            at: new Date().toISOString(),
            source: "system",
            level: "error",
            message: "Erro ao abrir questao",
            detail: error.message,
          },
        ]);
      });
    });
  });
  elements.csvSheet.querySelectorAll("[data-sheet-add-image]").forEach((button) => {
    button.addEventListener("click", () => {
      openAddImageEditor(button.getAttribute("data-sheet-add-image") || "").catch((error) => {
        renderLogs([
          {
            id: 1,
            at: new Date().toISOString(),
            source: "system",
            level: "error",
            message: "Erro ao adicionar imagem",
            detail: error.message,
          },
        ]);
      });
    });
  });
  createIcons();
}

async function loadCsvSheet(force = false) {
  if (!state.currentJobId || !state.currentJob?.result) {
    renderCsvSheet();
    return;
  }
  if (!force && state.csvSheetLoadedFor === state.currentJobId && state.csvQuestions.length) {
    renderCsvSheet();
    return;
  }
  elements.csvSheetState.textContent = "Carregando";
  const response = await fetch(`/api/jobs/${state.currentJobId}/questions`);
  const payload = await readJsonResponse(response, "Nao foi possivel abrir a planilha CSV.");
  state.csvQuestions = Array.isArray(payload.questions) ? payload.questions : [];
  state.csvSheetLoadedFor = state.currentJobId;
  syncQuestionChecksFromCsv();
  renderCsvSheet();
  renderPageReview();
  if (state.currentJob) {
    renderReview(state.currentJob);
  }
}

async function setQuestionReady(code, checked) {
  if (!code || !state.currentJobId) {
    return;
  }
  const previous = Boolean(state.questionChecks[code]);
  state.questionChecks[code] = checked;
  renderCsvSheet();
  renderPageReview();
  if (state.currentJob) {
    renderReview(state.currentJob);
  }

  try {
    const response = await fetch(`/api/jobs/${state.currentJobId}/questions/${encodeURIComponent(code)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        status_validacao: checked ? "pronta_para_exportacao" : "aguardando_revisao",
      }),
    });
    const payload = await readJsonResponse(response, "Nao foi possivel salvar a revisao da questao.");
    upsertCsvQuestion(payload);
    if (payload.job) {
      updateJob(payload.job);
    }
    return payload;
  } catch (error) {
    state.questionChecks[code] = previous;
    renderCsvSheet();
    renderPageReview();
    if (state.currentJob) {
      renderReview(state.currentJob);
    }
    throw error;
  }
}

function checkedQuestionCount(items) {
  return items.filter((item) => state.questionChecks[item.codigo_questao]).length;
}

function closeQuestionEditor() {
  elements.questionModal.hidden = true;
  state.questionEditor = null;
}

function fillQuestionEditor(payload) {
  const question = payload.question || {};
  const alternatives = question.alternativas || {};
  state.questionEditor = {
    code: payload.code,
    question,
  };
  elements.questionSubtitle.textContent = payload.code || "Questao";
  elements.questionCsvLine.textContent = payload.csvLine || "";
  elements.questionEnunciado.value = question.enunciado || "";
  elements.questionTextoComplementar.value = question.texto_complementar || question.texto_complementar_html || "";
  elements.questionResolucao.value = question.resolucao_html || "";
  elements.questionAltA.value = alternatives.A || alternatives.a || "";
  elements.questionAltB.value = alternatives.B || alternatives.b || "";
  elements.questionAltC.value = alternatives.C || alternatives.c || "";
  elements.questionAltD.value = alternatives.D || alternatives.d || "";
  elements.questionAltE.value = alternatives.E || alternatives.e || "";
  elements.questionResposta.value = (question.resposta_correta || "").toUpperCase().slice(0, 1);
  elements.questionDificuldade.value = question.dificuldade || "";
  prepareQuestionTaxonomyEditor(question).catch(() => {
    updateQuestionTaxonomyHint("Nao foi possivel carregar a taxonomia real para esta revisao.", true);
    setQuestionTaxonomyDisabled(true);
  });
}

async function openQuestionEditor(code) {
  if (!state.currentJobId || !code) {
    return;
  }
  const response = await fetch(`/api/jobs/${state.currentJobId}/questions/${encodeURIComponent(code)}`);
  const payload = await readJsonResponse(response, "Nao foi possivel abrir a questao.");
  fillQuestionEditor(payload);
  elements.questionModal.hidden = false;
  createIcons();
}

function questionEditorPayload() {
  return {
    enunciado: elements.questionEnunciado.value,
    texto_complementar: elements.questionTextoComplementar.value,
    resolucao_html: elements.questionResolucao.value,
    resposta_correta: elements.questionResposta.value,
    taxonomia_area: elements.questionCategoria.value,
    taxonomia_disciplina: elements.questionSubcategoria.value,
    taxonomia_assunto: elements.questionAssunto.value,
    competencia: elements.questionCompetencia.value,
    habilidade: elements.questionHabilidade.value,
    dificuldade: elements.questionDificuldade.value,
    status_validacao: "pronta_para_exportacao",
    alternativas: {
      A: elements.questionAltA.value,
      B: elements.questionAltB.value,
      C: elements.questionAltC.value,
      D: elements.questionAltD.value,
      E: elements.questionAltE.value,
    },
  };
}

async function saveQuestionEditor() {
  const editor = state.questionEditor;
  if (!editor?.code || !state.currentJobId) {
    return;
  }
  elements.questionSaveBtn.disabled = true;
  setState("Salvando questao");
  try {
    const response = await fetch(`/api/jobs/${state.currentJobId}/questions/${encodeURIComponent(editor.code)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(questionEditorPayload()),
    });
    const payload = await readJsonResponse(response, "Falha ao salvar questao.");
    state.questionChecks[editor.code] = Boolean(payload.ready);
    elements.questionCsvLine.textContent = payload.csvLine || "";
    upsertCsvQuestion(payload);
    closeQuestionEditor();
    updateJob(payload.job);
  } finally {
    elements.questionSaveBtn.disabled = false;
  }
}

function toggleQuestionCheck(code, checked) {
  if (!code) {
    return;
  }
  setQuestionReady(code, checked).catch((error) => {
    renderLogs([
      {
        id: 1,
        at: new Date().toISOString(),
        source: "system",
        level: "error",
        message: "Erro ao marcar questao",
        detail: error.message,
      },
    ]);
  });
}

async function markAllVisibleQuestions() {
  const items = Array.isArray(state.currentJob?.result?.reviewItems) ? state.currentJob.result.reviewItems : [];
  const codes = [...new Set(items.map((item) => item.codigo_questao).filter(Boolean))];
  elements.reviewCheckAllBtn.disabled = true;
  setState("Marcando questoes");
  try {
    for (const code of codes) {
      await setQuestionReady(code, true);
    }
  } finally {
    elements.reviewCheckAllBtn.disabled = false;
  }
}

function renderReview(job) {
  const result = job.result || {};
  const summary = result.reviewSummary || {};
  const audit = result.audit || {};
  const association = result.assetAssociation?.summary || audit.image_association || {};
  const items = Array.isArray(result.reviewItems) ? result.reviewItems : [];
  const visibleItems = items
    .map((item, index) => ({ item, index }))
    .filter(({ item }) => item.review_local_path || item.review_url || item.image_url || item.issues || item.codigo_questao);
  const totalQuestions = summary.total_questions ?? audit.total_questions ?? items.length ?? 0;
  const pending = summary.needs_review ?? visibleItems.filter(({ item }) => item.review_status !== "aprovada_pre_export").length;
  const critical = criticalReviewCount(job);
  const hasReviewContext = items.length || job.status === "review" || job.status === "completed";
  const checked = checkedQuestionCount(visibleItems.map(({ item }) => item));

  elements.reviewPanel.hidden = !state.reviewVisible || !hasReviewContext;
  elements.reviewCheckAllBtn.disabled = !visibleItems.length;
  elements.reviewState.textContent = critical
    ? "Bloqueado"
    : result.published
      ? "Salvo"
      : items.length
        ? "Aguardando salvar"
        : "Sem questoes";
  elements.reviewSummary.innerHTML = items.length
    ? `
      <div><strong>${summary.total_questions ?? 0}</strong><span>questoes</span></div>
      <div><strong>${summary.questions_with_images ?? 0}</strong><span>com imagem</span></div>
      <div><strong>${pending}</strong><span>pendencias</span></div>
      <div><strong>${critical}</strong><span>bloqueios</span></div>
      <div><strong>${checked}</strong><span>conferidas</span></div>
    `
    : `
      <div><strong>${totalQuestions}</strong><span>questoes</span></div>
      <div><strong>${summary.questions_with_images ?? 0}</strong><span>com imagem</span></div>
      <div><strong>${pending}</strong><span>pendencias</span></div>
      <div><strong>${critical}</strong><span>bloqueios</span></div>
      <div><strong>${checked}</strong><span>conferidas</span></div>
    `;
  renderCsvSheet();
  renderPageReview();
  const cards = visibleItems
    .map(({ item, index }) => {
      const code = item.codigo_questao || "";
      const isChecked = Boolean(state.questionChecks[code]);
      const directUrl = item.review_url || item.image_url || "";
      const hasImage = Boolean(item.review_local_path || directUrl);
      const version = encodeURIComponent(`${item.review_local_path || directUrl}:${item.width || ""}x${item.height || ""}`);
      const image = hasImage
        ? `<img src="${directUrl || `/api/jobs/${job.id}/review-image/${index}?v=${version}`}" alt="">`
        : `<div class="review-empty">sem imagem</div>`;
      return `
        <article class="review-card ${item.review_status === "aprovada_pre_export" ? "ok" : item.review_status === "bloqueio_revisao" ? "blocked" : "needs"}">
          <div class="review-card-head">
            <label class="review-check">
              <input type="checkbox" data-check-question="${escapeHtml(code)}" ${isChecked ? "checked" : ""}>
              <strong>${escapeHtml(code || "asset sem questao")}</strong>
            </label>
            <span>${escapeHtml(item.review_status || "")}</span>
          </div>
          ${image}
          <p>${escapeHtml(item.issues || "sem pendencias")}</p>
          <small>${escapeHtml(item.suggested_action || "")}</small>
          ${code ? `<button type="button" class="mini-btn" data-edit-question="${escapeHtml(code)}"><i data-lucide="file-pen-line"></i>Editar</button>` : ""}
          ${
            item.asset_id && item.review_local_path
              ? `<button type="button" class="mini-btn" data-edit-crop="${index}"><i data-lucide="crop"></i>Editar corte</button>`
              : ""
          }
          ${
            code && !hasImage
              ? `<button type="button" class="mini-btn" data-add-image="${escapeHtml(code)}"><i data-lucide="image-plus"></i>Adicionar imagem</button>`
              : ""
          }
        </article>
      `;
    })
    .join("");
  elements.reviewGrid.innerHTML = cards || `
    <div class="review-empty-state">
      <strong>Nenhuma questao para revisar</strong>
      <p>Este processamento terminou com ${totalQuestions} questao(oes) extraida(s). Quando houver imagens sem questao segura, elas aparecem em "assets sem dono" para indicar que o parser precisa de outro padrao de leitura.</p>
    </div>
  `;
  elements.reviewGrid.querySelectorAll("[data-edit-crop]").forEach((button) => {
    button.addEventListener("click", () => {
      openCropEditor(Number(button.getAttribute("data-edit-crop") || "0")).catch((error) => {
        renderLogs([
          {
            id: 1,
            at: new Date().toISOString(),
            source: "system",
            level: "error",
            message: "Erro ao abrir editor",
            detail: error.message,
          },
        ]);
      });
    });
  });
  elements.reviewGrid.querySelectorAll("[data-add-image]").forEach((button) => {
    button.addEventListener("click", () => {
      openAddImageEditor(button.getAttribute("data-add-image") || "").catch((error) => {
        renderLogs([
          {
            id: 1,
            at: new Date().toISOString(),
            source: "system",
            level: "error",
            message: "Erro ao adicionar imagem",
            detail: error.message,
          },
        ]);
      });
    });
  });
  elements.reviewGrid.querySelectorAll("[data-check-question]").forEach((input) => {
    input.addEventListener("change", () => {
      toggleQuestionCheck(input.getAttribute("data-check-question") || "", input.checked);
    });
  });
  elements.reviewGrid.querySelectorAll("[data-edit-question]").forEach((button) => {
    button.addEventListener("click", () => {
      openQuestionEditor(button.getAttribute("data-edit-question") || "").catch((error) => {
        renderLogs([
          {
            id: 1,
            at: new Date().toISOString(),
            source: "system",
            level: "error",
            message: "Erro ao abrir questao",
            detail: error.message,
          },
        ]);
      });
    });
  });
  createIcons();
}
function updateJob(job) {
  state.currentJob = job;
  state.currentJobId = job.id;
  const csvReady = Boolean(job.result?.csvReady || job.result?.csvPreview || job.result?.csv);
  elements.runId.textContent = job.id ? job.id.slice(0, 8) : "Sem execução";
  setProgress(job.progress);
  setState(job.status);
  updateMetrics(job);
  renderLogs(job.logs || []);
  setApiStates(job);
  renderReview(job);
  setActionVisibility(job);
  if ((job.status === "review" || job.status === "completed") && job.result) {
    loadCsvSheet().catch((error) => {
      renderCsvSheetMessage(error.message, "Erro");
    });
  }
  elements.activitySubtitle.textContent = job.logs?.at(-1)?.message || job.status;

  if (job.status === "running" || job.status === "pending") {
    setWorkflowStage("running", "Processando o PDF. Aguarde a extracao terminar para liberar a conferencia e a revisao.");
  } else if (job.status === "review") {
    setWorkflowStage("review", "Extracao concluida. Primeiro confira as questoes; depois use Revisar banca se precisar ajustar a memoria.");
  } else if (job.status === "publishing") {
    setWorkflowStage("publish", "Salvando o CSV desta execucao.");
  } else if (job.status === "completed") {
    setWorkflowStage("publish", "CSV pronto. Baixe ou revise novamente se necessario.");
  } else if (job.status === "failed") {
    setWorkflowStage("selected", "A execucao falhou. Revise o registro e tente novamente.");
  }

  if (job.status === "review") {
    const critical = criticalReviewCount(job);
    clearInterval(state.pollTimer);
    state.pollTimer = 0;
    elements.reviewBtn.disabled = false;
    elements.publishBtn.disabled = critical > 0;
    elements.downloadBtn.disabled = !csvReady;
    elements.generateBtn.disabled = !state.pdfFile;
  }

  if (job.status === "publishing") {
    elements.reviewBtn.disabled = true;
    elements.publishBtn.disabled = true;
    elements.downloadBtn.disabled = true;
    elements.generateBtn.disabled = true;
  }

  if (job.status === "completed") {
    clearInterval(state.pollTimer);
    state.pollTimer = 0;
    elements.reviewBtn.disabled = false;
    elements.publishBtn.disabled = true;
    elements.downloadBtn.disabled = !csvReady;
    elements.generateBtn.disabled = !state.pdfFile;
  }

  if (job.status === "failed") {
    clearInterval(state.pollTimer);
    state.pollTimer = 0;
    elements.reviewBtn.disabled = true;
    elements.publishBtn.disabled = true;
    elements.downloadBtn.disabled = true;
    elements.generateBtn.disabled = !state.pdfFile;
  }
}

async function refreshStatus() {
  try {
    const response = await fetch("/api/status");
    const status = await readJsonResponse(response, "Nao foi possivel consultar os servicos.");
    setStatus(elements.cloudinaryStatus, status.cloudinary.configured, "Cloudinary");
    setStatus(elements.documentAiStatus, status.documentAi.configured, "Document AI");
    setStatus(elements.googleStatus, status.gemini.configured, "Gemini");
    setStatus(elements.openaiStatus, status.openai.configured, "OpenAI");
    elements.cloudinaryState.textContent = status.cloudinary.configured ? status.cloudinary.mode : "missing";
    elements.documentAiState.textContent = status.documentAi.configured ? status.documentAi.authMode : "missing";
    elements.googleState.textContent = status.gemini.model || "missing";
    elements.openaiState.textContent = status.openai.model || "missing";
  } catch {
    setStatus(elements.cloudinaryStatus, false, "Cloudinary");
    setStatus(elements.documentAiStatus, false, "Document AI");
    setStatus(elements.googleStatus, false, "Gemini");
    setStatus(elements.openaiStatus, false, "OpenAI");
  }
}

function setPdfFile(file) {
  state.pdfFile = file;
  state.currentJob = null;
  state.currentCsv = "";
  state.currentCsvFilename = "questoes_para_banco.csv";
  state.questionChecks = {};
  state.csvQuestions = [];
  state.csvSheetLoadedFor = "";
  state.pageReviewPage = "";
  elements.pdfFileLabel.textContent = file ? `${file.name} - ${(file.size / 1024 / 1024).toFixed(1)} MB` : "Nenhum PDF selecionado";
  elements.generateBtn.disabled = !file;
  elements.reviewBtn.disabled = true;
  elements.publishBtn.disabled = true;
  elements.downloadBtn.disabled = true;
  elements.reviewPanel.hidden = true;
  elements.reviewSummary.innerHTML = "";
  elements.reviewGrid.innerHTML = "";
  renderPageReview();
  renderCsvSheetMessage("Aguardando questoes", "Aguardando");
  setState(file ? "Selecionado" : "Pronto");
  setProgress(0);
  setActionVisibility(null);
  elements.csvPreview.textContent = csvPreviewPlaceholder(null);
  if (file) {
    setWorkflowStage("selected", "PDF selecionado. Agora clique em Gerar CSV para iniciar a extracao.");
  } else {
    setWorkflowStage("selected", "Fluxo: selecione um PDF para comecar.");
  }
}

function bindDropzone() {
  elements.pdfInput.addEventListener("change", () => setPdfFile(elements.pdfInput.files?.[0] || null));

  for (const eventName of ["dragenter", "dragover"]) {
    elements.pdfDropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      elements.pdfDropzone.classList.add("dragging");
    });
  }

  for (const eventName of ["dragleave", "drop"]) {
    elements.pdfDropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      elements.pdfDropzone.classList.remove("dragging");
    });
  }

  elements.pdfDropzone.addEventListener("drop", (event) => {
    const file = event.dataTransfer?.files?.[0] || null;

    if (file) {
      elements.pdfInput.files = event.dataTransfer.files;
      setPdfFile(file);
    }
  });
}

async function pollJob() {
  if (!state.currentJobId) {
    return;
  }

  const response = await fetch(`/api/jobs/${state.currentJobId}`);
  const job = await readJsonResponse(response, "Processo nao encontrado.");

  updateJob(job);
}

async function generateCsv() {
  if (!state.pdfFile) {
    return;
  }

  const formData = new FormData();
  formData.append("pdf", state.pdfFile);

  if (elements.startPageInput.value) {
    formData.append("startPage", elements.startPageInput.value);
  }

  if (elements.limitPagesInput.value) {
    formData.append("limitPages", elements.limitPagesInput.value);
  }

  clearInterval(state.pollTimer);
  elements.generateBtn.disabled = true;
  elements.reviewBtn.disabled = true;
  elements.publishBtn.disabled = true;
  elements.downloadBtn.disabled = true;
  elements.csvPreview.textContent = "";
  state.csvQuestions = [];
  state.csvSheetLoadedFor = "";
  state.questionChecks = {};
  state.pageReviewPage = "";
  elements.reviewPanel.hidden = true;
  elements.reviewSummary.innerHTML = "";
  elements.reviewGrid.innerHTML = "";
  renderPageReview();
  renderCsvSheetMessage("Aguardando questoes", "Aguardando");
  renderLogs([]);
  setProgress(3);
  setState("Enviando");
  setActionVisibility({ status: "running" });
  setWorkflowStage("running", "Processando o PDF. Enquanto isso, acompanhe o registro ao lado.");
  elements.csvPreview.textContent = csvPreviewPlaceholder({ status: "running" });

  try {
    const response = await fetch("/api/pdf-jobs", {
      method: "POST",
      body: formData,
    });
    const job = await readJsonResponse(response, "Falha ao iniciar processo.");

    updateJob(job);
    if (!["completed", "review", "failed"].includes(job.status)) {
      state.pollTimer = window.setInterval(() => {
        pollJob().catch((error) => {
          clearInterval(state.pollTimer);
          state.pollTimer = 0;
          setState("Erro");
          renderLogs([
            ...(job.logs || []),
            {
              id: 99999,
              at: new Date().toISOString(),
              source: "system",
              level: "error",
              message: "Falha no polling",
              detail: error.message,
            },
          ]);
        });
      }, 1000);
    }
  } catch (error) {
    setState("Erro");
    elements.generateBtn.disabled = !state.pdfFile;
    renderLogs([
      {
        id: 1,
        at: new Date().toISOString(),
        source: "system",
        level: "error",
        message: "Erro",
        detail: error.message,
      },
    ]);
  }
}

async function publishReviewed() {
  if (!state.currentJobId) {
    return;
  }

  elements.publishBtn.disabled = true;
  elements.downloadBtn.disabled = true;
  setState("Salvando CSV cru");
  setProgress(95);

  try {
    const response = await fetch(`/api/jobs/${state.currentJobId}/publish`, {
      method: "POST",
    });
    const job = await readJsonResponse(response, "Falha ao publicar.");
    updateJob(job);
  } catch (error) {
    setState("Erro");
    elements.publishBtn.disabled = false;
    renderLogs([
      {
        id: 1,
        at: new Date().toISOString(),
        source: "system",
        level: "error",
        message: "Erro ao salvar CSV cru",
        detail: error.message,
      },
    ]);
  }
}

async function recropAsset(assetId) {
  if (!state.currentJobId || !assetId) {
    return;
  }
  setState("Ajustando crop");
  const response = await fetch(`/api/jobs/${state.currentJobId}/recrop`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ assetId, padding: 18 }),
  });
  const payload = await readJsonResponse(response, "Falha ao ajustar crop.");
  updateJob(payload);
}

function toggleReview() {
  state.reviewVisible = true;
  if (state.currentJob) {
    renderReview(state.currentJob);
    elements.reviewPanel.hidden = false;
    return;
  }
  if (state.currentJobId) {
    pollJob().catch(() => {});
  }
}

function withUtf8Bom(csv) {
  return csv.startsWith("\uFEFF") ? csv : `\uFEFF${csv}`;
}

function downloadCsv() {
  if (state.currentCsv) {
    const blob = new Blob([withUtf8Bom(state.currentCsv)], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = state.currentCsvFilename || "questoes_para_banco.csv";
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
    return;
  }

  if (!state.currentJobId) {
    return;
  }
  window.location.href = `/api/jobs/${state.currentJobId}/download`;
}

bindDropzone();
elements.generateBtn.addEventListener("click", generateCsv);
elements.reviewBtn.addEventListener("click", toggleReview);
elements.patternBtn.addEventListener("click", openPatternModal);
elements.publishBtn.addEventListener("click", publishReviewed);
elements.downloadBtn.addEventListener("click", downloadCsv);
elements.cropStage.addEventListener("pointerdown", startCropDraw);
elements.cropBox.addEventListener("pointerdown", startCropDrag);
window.addEventListener("pointermove", onCropPointerMove);
window.addEventListener("pointerup", stopCropDrag);
window.addEventListener("resize", () => {
  const editor = state.cropEditor;
  if (editor?.box) {
    const bbox = boxToBbox(editor.box, editor);
    window.requestAnimationFrame(() => setCropBox(bboxToBox(bbox, editor)));
  }
});
elements.cropCloseBtn.addEventListener("click", closeCropEditor);
elements.cropCancelBtn.addEventListener("click", closeCropEditor);
elements.questionCloseBtn.addEventListener("click", closeQuestionEditor);
elements.questionCancelBtn.addEventListener("click", closeQuestionEditor);
elements.questionSaveBtn.addEventListener("click", () => {
  saveQuestionEditor().catch((error) => {
    renderLogs([
      {
        id: 1,
        at: new Date().toISOString(),
        source: "system",
        level: "error",
        message: "Erro ao salvar questao",
        detail: error.message,
      },
    ]);
  });
});
elements.questionAddImageBtn.addEventListener("click", () => {
  const code = state.questionEditor?.code || "";
  openAddImageEditor(code).catch((error) => {
    renderLogs([
      {
        id: 1,
        at: new Date().toISOString(),
        source: "system",
        level: "error",
        message: "Erro ao adicionar imagem",
        detail: error.message,
      },
    ]);
  });
});
elements.pageReviewSelect?.addEventListener("change", () => {
  state.pageReviewPage = elements.pageReviewSelect.value;
  renderPageReview();
});
elements.questionCategoria?.addEventListener("change", () => {
  syncQuestionTaxonomyOptions({
    categoria: elements.questionCategoria.value,
    subcategoria: "",
    assunto: "",
    competencia: "",
    habilidade: "",
  });
});
elements.questionSubcategoria?.addEventListener("change", () => {
  syncQuestionTaxonomyOptions({
    categoria: elements.questionCategoria.value,
    subcategoria: elements.questionSubcategoria.value,
    assunto: "",
    competencia: elements.questionCompetencia.value,
    habilidade: elements.questionHabilidade.value,
  });
});
elements.questionCompetencia?.addEventListener("change", () => {
  syncQuestionTaxonomyOptions({
    categoria: elements.questionCategoria.value,
    subcategoria: elements.questionSubcategoria.value,
    assunto: elements.questionAssunto.value,
    competencia: elements.questionCompetencia.value,
    habilidade: "",
  });
});
elements.pageReviewAddImageBtn?.addEventListener("click", () => {
  const code = elements.pageReviewTargetSelect?.value || "";
  const page = elements.pageReviewSelect?.value || "";
  openAddImageEditor(code, page).catch((error) => {
    renderLogs([
      {
        id: 1,
        at: new Date().toISOString(),
        source: "system",
        level: "error",
        message: "Erro ao adicionar recorte",
        detail: error.message,
      },
    ]);
  });
});
elements.pageReviewImage?.addEventListener("error", () => {
  if (elements.pageReviewState && !elements.pageReviewPanel?.hidden) {
    elements.pageReviewState.textContent = "Imagem da pagina indisponivel";
  }
});
elements.reviewCheckAllBtn.addEventListener("click", () => {
  markAllVisibleQuestions().catch((error) => {
    renderLogs([
      {
        id: 1,
        at: new Date().toISOString(),
        source: "system",
        level: "error",
        message: "Erro ao marcar todas",
        detail: error.message,
      },
    ]);
  });
});
elements.patternCloseBtn.addEventListener("click", closePatternModal);
elements.patternCancelBtn.addEventListener("click", closePatternModal);
elements.patternLoadBtn.addEventListener("click", () => {
  loadBancaPattern().catch((error) => {
    elements.patternSubtitle.textContent = error.message;
  });
});
elements.patternSaveBtn.addEventListener("click", () => {
  saveBancaPattern().catch((error) => {
    elements.patternSubtitle.textContent = error.message;
  });
});
elements.patternSaveJobBtn.addEventListener("click", () => {
  saveCurrentJobBancaMemory().catch((error) => {
    elements.patternSubtitle.textContent = error.message;
  });
});
elements.patternImageAddBtn.addEventListener("click", () => {
  addPatternImage().catch((error) => {
    elements.patternSubtitle.textContent = error.message;
  });
});
document.addEventListener("paste", handlePatternPaste);
elements.cropGrowBtn.addEventListener("click", () => growCropBox(18));
elements.cropShrinkBtn.addEventListener("click", () => growCropBox(-18));
elements.cropResetBtn.addEventListener("click", resetCropBox);
elements.cropRemoveImageBtn.addEventListener("click", () => {
  removeCropImage().catch((error) => {
    renderLogs([
      {
        id: 1,
        at: new Date().toISOString(),
        source: "system",
        level: "error",
        message: "Erro ao remover imagem",
        detail: error.message,
      },
    ]);
  });
});
elements.cropSaveBtn.addEventListener("click", () => {
  saveCropEditor().catch((error) => {
    renderLogs([
      {
        id: 1,
        at: new Date().toISOString(),
        source: "system",
        level: "error",
        message: "Erro ao salvar crop",
        detail: error.message,
      },
    ]);
  });
});
createIcons();
setActionVisibility(null);
elements.csvPreview.textContent = csvPreviewPlaceholder(null);
setWorkflowStage("selected", "Fluxo: selecione um PDF para comecar.");
syncPatternBancaOptions("");
refreshStatus();
