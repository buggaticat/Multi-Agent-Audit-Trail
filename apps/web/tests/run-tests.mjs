import fs from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath, pathToFileURL } from "node:url";

const TEST_ROOT = path.dirname(fileURLToPath(import.meta.url));
const LOADER_PATH = path.join(TEST_ROOT, "loader.mjs");
const LOADER_URL = pathToFileURL(LOADER_PATH).href;

function collectTestFiles(directory) {
  const entries = fs.readdirSync(directory, { withFileTypes: true });
  const files = [];

  for (const entry of entries) {
    const absolutePath = path.join(directory, entry.name);
    if (entry.isDirectory()) {
      files.push(...collectTestFiles(absolutePath));
      continue;
    }
    if (entry.isFile() && entry.name.endsWith(".test.ts")) {
      files.push(absolutePath);
    }
  }

  return files;
}

const testFiles = collectTestFiles(TEST_ROOT).sort();
if (!testFiles.length) {
  console.error("No web tests were found.");
  process.exit(1);
}

const testFilePaths = testFiles.map((filePath) =>
  path.relative(process.cwd(), filePath).split(path.sep).join("/"),
);

const result = spawnSync(
  process.execPath,
  ["--test", "--experimental-strip-types", "--loader", LOADER_URL, ...testFilePaths],
  {
    stdio: "inherit",
    env: process.env,
  },
);

process.exit(result.status ?? 1);
