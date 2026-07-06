import path from "path";
import { processCsvFile } from "./csvProcessor";
import { projectRoot } from "./env";

const inputFile = path.resolve(process.argv[2] || path.join(projectRoot, "template.csv"));
const outputFile = path.resolve(process.argv[3] || path.join(projectRoot, "template_atualizado.csv"));

processCsvFile({
  inputFile,
  outputFile,
  baseDir: path.dirname(inputFile),
  logger: (message) => console.log(message),
})
  .then(({ stats }) => {
    console.log(`Planilha atualizada gerada com sucesso: ${outputFile}`);
    console.log(
      `Linhas: ${stats.rows} | Imagens enviadas: ${stats.imagesUploaded} | Falhas: ${stats.imagesFailed}`,
    );
  })
  .catch((error) => {
    console.error(error);
    process.exitCode = 1;
  });
