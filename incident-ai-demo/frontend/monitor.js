import { predict } from "./src/predict.js";
export { predict };
﻿import { readdir, stat, open } from "node:fs/promises";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../airflow/logs/dag_id=inventory_pipeline_demo/", import.meta.url));

async function directories(path, prefix) {
  return (await readdir(path, { withFileTypes: true }))
    .filter(entry => entry.isDirectory() && entry.name.startsWith(prefix))
    .map(entry => entry.name);
}

async function observe(path) {
  const file = await open(path, "r");
  try {
    const { size } = await file.stat();
    const buffer = Buffer.alloc(Math.min(size, 65536));
    const { bytesRead } = await file.read(buffer, 0, buffer.length, size - buffer.length);
    const result = {};
    for (const line of buffer.toString("utf8", 0, bytesRead).split("\n")) {
      try {
        const {event, timestamp} = JSON.parse(line);
        if (!Number.isFinite(Date.parse(timestamp))) continue;
        if (event === "Task instance is in running state") result.start = Date.parse(timestamp);
        if (event === "Task instance in success state") {
          result.state = "success";
          result.time = timestamp;
        } else if (["Task instance in failure state", "Task failed with exception"].includes(event)) {
          if (result.state !== "failed") result.time = timestamp;
          result.state = "failed";
        }
        const match = /^(\d+) inventory records extracted$/.exec(event);
        if (match) result.records = Number(match[1]);
      } catch { /* Airflow may still be appending the last line. */ }
    }
    return result;
  } finally {
    await file.close();
  }
}

export async function scanInventory(base = root, now = Date.now()) {
  const runs = await Promise.all((await directories(base, "run_id=")).map(async name => ({
    name, modified: (await stat(join(base, name))).mtimeMs,
  })));
  const failures = [], observations = [];
  for (const { name } of runs.sort((a, b) => b.modified - a.modified).slice(0, 30)) {
    const run = name.slice(7).replaceAll("\uf03a", ":");
    if (!/^[\w.:+~-]+$/.test(run)) continue;
    for (const folder of await directories(join(base, name), "task_id=")) {
      const task = folder.slice(8);
      if (!/^(extract|transform|load|validate)_inventory$/.test(task)) continue;
      const path = join(base, name, folder);
      const attempts = (await readdir(path, { withFileTypes: true }))
        .filter(entry => entry.isFile())
        .map(entry => /^attempt=(\d+)\.log$/.exec(entry.name))
        .filter(Boolean).sort((a, b) => Number(b[1]) - Number(a[1]));
      if (!attempts.length) continue;
      const sample = await observe(join(path, attempts[0][0]));
      const attempt = attempts[0][1];
      if (sample.state === "failed") failures.push({ run, task, time: sample.time, attempt });
      if (!run.startsWith("heal__")) observations.push({run, task, attempt, ...sample});
    }
  }
  failures.sort((a,b) => Date.parse(b.time) - Date.parse(a.time));
  return {failures, prediction: predict(observations, now), checked: now};
}

export async function scanFailures(base) {
  return (await scanInventory(base)).failures;
}

function monitor(server) {
  let snapshot = null;
  let scanning = false;
  async function update() {
    if (scanning) return;
    scanning = true;
    try {
      snapshot = await scanInventory();
    } catch {
      snapshot = null;
    } finally {
      scanning = false;
    }
  }
  update();
  const timer = setInterval(update, 15000);
  server.httpServer?.once("close", () => clearInterval(timer));
  server.middlewares.use("/inventory-alerts", (_req, res) => {
    res.writeHead(snapshot ? 200 : 503, {
      "Content-Type": "application/json", "Cache-Control": "no-store",
    });
    res.end(JSON.stringify(snapshot));
  });
}

export default { name: "inventory-monitor", configureServer: monitor, configurePreviewServer: monitor };
