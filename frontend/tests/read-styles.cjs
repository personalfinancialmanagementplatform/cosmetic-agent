const { readFileSync } = require("node:fs");
const { resolve, dirname } = require("node:path");
const root = resolve(__dirname, "..");

function readStyles(relativePath, ancestors = new Set()) {
  const filename = resolve(root, relativePath);
  if (ancestors.has(filename))
    throw new Error(`Circular stylesheet import: ${relativePath}`);
  const next = new Set([...ancestors, filename]);
  return readFileSync(filename, "utf8").replace(
    /@import\s+["']([^"']+)["'];/g,
    (_, target) => readStyles(resolve(dirname(filename), target), next),
  );
}
module.exports = { readStyles };
