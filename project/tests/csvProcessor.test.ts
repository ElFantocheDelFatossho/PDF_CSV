import { describe, expect, it } from "vitest";
import { processCsvBuffer } from "../src/csvProcessor";

describe("csvProcessor sanitization", () => {
  it("normaliza CR solitario, remove controles invalidos e neutraliza formula injection", async () => {
    const input = [
      "codigo_questao;enunciado;imagem_url",
      'Q1;"=SOMA(1;1)\rlinha\x07 dois";local\\imagem.png',
    ].join("\n");

    const result = await processCsvBuffer(Buffer.from(input, "utf8"), {
      baseDir: "D:\\PDF CSV\\project",
    });

    expect(result.records[0].enunciado).toBe("'=SOMA(1;1)\nlinha  dois");
    expect(result.csv).toContain("'=SOMA(1;1)\nlinha  dois");
  });
});
