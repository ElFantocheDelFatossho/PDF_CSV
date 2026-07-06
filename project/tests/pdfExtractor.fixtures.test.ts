import fs from "fs/promises";
import path from "path";
import { describe, expect, it } from "vitest";
import { readPdfExtractionArtifacts } from "../src/pdfExtractor";

const workspaceRoot = path.resolve(process.cwd(), "..");
const baselinePath = path.join(workspaceRoot, "tests", "fixtures", "regression_baseline.json");

type MetricDirection = "min" | "max";
type BaselineMetric = { value: number; direction: MetricDirection };
type FixtureConfig = { run_dir: string; metrics: Record<string, BaselineMetric> };

async function loadBaseline(): Promise<Record<string, FixtureConfig>> {
  const raw = JSON.parse(await fs.readFile(baselinePath, "utf8")) as { fixtures: Record<string, FixtureConfig> };
  return raw.fixtures;
}

function csvHeader(csv: string) {
  return csv.replace(/^\uFEFF/, "").split(/\r?\n/, 1)[0];
}

describe("pdfExtractor fixture artifact reader", () => {
  it.each(["UNICAMP", "ENEM", "FUVEST", "UERJ"])("reads %s artifacts with review contract intact", async (fixtureName) => {
    const fixtures = await loadBaseline();
    const fixture = fixtures[fixtureName];
    const runDir = path.join(workspaceRoot, fixture.run_dir);

    await expect(fs.access(runDir)).resolves.toBeUndefined();
    const result = await readPdfExtractionArtifacts(runDir, `${fixtureName.toLowerCase()}_fixture.csv`);
    const expectedReviewRows = fixture.metrics.needs_review?.value ?? 0;
    const expectedQuestions = fixture.metrics.review_questions?.value ?? 0;

    expect(result.runDir).toBe(runDir);
    expect(result.csv.length).toBeGreaterThan(0);
    expect(csvHeader(result.csv)).toBe(
      "codigo_questao;banca;aplicacao;categoria;subcategoria;assunto;competencia;habilidade;dificuldade;enunciado;texto_complementar_html;resolucao_html;imagem_url;alternativa_a;alternativa_b;alternativa_c;alternativa_d;alternativa_e;alternativa_correta",
    );
    expect(result.audit).toBeTruthy();
    expect(result.reviewSummary).toBeTruthy();
    expect(result.assetAssociation).toBeTruthy();

    const summary = result.reviewSummary as { total_questions?: number; needs_review?: number };
    expect(Number(summary.total_questions || 0)).toBeGreaterThanOrEqual(expectedQuestions);
    expect(Number(summary.needs_review || 0)).toBeLessThanOrEqual(expectedReviewRows);
    expect(result.reviewItems.length).toBeGreaterThanOrEqual(expectedQuestions);
  });
});
