import { afterEach, describe, expect, it } from "vitest";
import {
  loadRealTaxonomyCatalog,
  resetRealTaxonomyCatalogForTests,
  taxonomyRealPayload,
  validApplications,
  validBancas,
  validateBancaApplication,
  validateSkillChain,
  validateSubjectChain,
} from "../src/taxonomyReal";

afterEach(() => {
  resetRealTaxonomyCatalogForTests();
});

describe("real taxonomy catalog", () => {
  it("loads admin JSON with banca/application CSV supplement", () => {
    const catalog = loadRealTaxonomyCatalog();

    expect(catalog.advisoryOnly).toBe(true);
    expect(catalog.extractedAt).toBe("2026-06-19T05:23:55.162Z");
    expect(validBancas()).toContain("FUVEST");
    expect(validBancas()).toContain("ENCCEJA");
    expect(validApplications("FUVEST")).toContain("2026");
    expect(validateBancaApplication("ENCCEJA", "2024")).toBe(true);
    expect(validateBancaApplication("ITA", "2025")).toBe(false);
  });

  it("validates category-subcategory-subject chains", () => {
    expect(validateSubjectChain("Ciências da Natureza", "Biologia", "Citologia: Bioenergética")).toBe(true);
    expect(validateSubjectChain("Ciencias da Natureza", "Biologia", "Citologia: Bioenergetica")).toBe(true);
    expect(validateSubjectChain("Ciências da Natureza", "Biologia", "Assunto Inventado")).toBe(false);
  });

  it("validates competency-skill chains inside the category", () => {
    expect(validateSkillChain("Ciências da Natureza", "Competência 2", "H5")).toBe(true);
    expect(validateSkillChain("Ciências da Natureza", "Competência 2", "H10")).toBe(false);
    expect(validateSkillChain("Ciências Humanas", "Competência 2", "H10")).toBe(true);
  });

  it("exposes a stable payload for API/UI consumers", () => {
    const payload = taxonomyRealPayload();

    expect(payload.bancas.length).toBeGreaterThanOrEqual(12);
    expect(payload.subjects.length).toBeGreaterThan(100);
    expect(payload.skills.length).toBeGreaterThan(100);
  });
});
