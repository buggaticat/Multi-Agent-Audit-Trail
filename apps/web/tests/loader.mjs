import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const TEST_ROOT = path.dirname(fileURLToPath(import.meta.url));
const WEB_ROOT = path.resolve(TEST_ROOT, "..");
const EXTENSIONS = [".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"];

function resolveCandidate(specifierPath) {
  if (path.extname(specifierPath)) {
    if (fs.existsSync(specifierPath)) {
      return pathToFileURL(specifierPath).href;
    }
    return null;
  }

  for (const extension of EXTENSIONS) {
    const withExtension = `${specifierPath}${extension}`;
    if (fs.existsSync(withExtension)) {
      return pathToFileURL(withExtension).href;
    }
  }

  if (fs.existsSync(specifierPath) && fs.statSync(specifierPath).isDirectory()) {
    for (const extension of EXTENSIONS) {
      const indexFile = path.join(specifierPath, `index${extension}`);
      if (fs.existsSync(indexFile)) {
        return pathToFileURL(indexFile).href;
      }
    }
  }

  return null;
}

export async function resolve(specifier, context, defaultResolve) {
  if (specifier.startsWith("@/")) {
    const candidate = resolveCandidate(path.resolve(WEB_ROOT, specifier.slice(2)));
    if (candidate) {
      return { url: candidate, shortCircuit: true };
    }
  }

  return defaultResolve(specifier, context, defaultResolve);
}
