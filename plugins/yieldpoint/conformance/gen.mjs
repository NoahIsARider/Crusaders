import { readFile, readdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createHandoverEngine } from "yieldpoint";

const root = path.dirname(fileURLToPath(import.meta.url));
const policyPath = path.join(root, "policies", "adaptive.json");
const tracesDir = path.join(root, "traces");
const generatedWith = "yieldpoint 0.2.2";

const policy = JSON.parse(await readFile(policyPath, "utf8"));
const files = (await readdir(tracesDir)).filter((name) => name.endsWith(".json")).sort();

for (const file of files) {
  const tracePath = path.join(tracesDir, file);
  const trace = JSON.parse(await readFile(tracePath, "utf8"));
  const engine = createHandoverEngine(policy);
  const taskId = trace.name ?? file.replace(/\.json$/, "");
  engine.createTask(taskId);

  const expect = [];
  for (const step of trace.steps) {
    const signals = { ...step.signals };
    if (step.elapsedMs !== undefined) {
      signals.elapsedMs = step.elapsedMs;
    }
    const result = engine.update(taskId, signals);
    expect.push(result.currentLevel);
  }

  const output = { ...trace, generated_with: generatedWith, expect };
  await writeFile(tracePath, `${JSON.stringify(output, null, 2)}\n`, "utf8");
  console.log(`${file}: ${expect.join(" -> ")}`);
}
