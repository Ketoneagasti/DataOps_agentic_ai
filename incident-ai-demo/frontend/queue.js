import { readFile } from "node:fs/promises";
import { parseEnv } from "node:util";

const fields = ["number", "short_description", "priority", "state", "assigned_to", "assignment_group", "sys_updated_on"];

export function snapshot(records) {
  if (!Array.isArray(records)) throw new Error("Invalid incident response");
  return {
    checked: Date.now(), limited: records.length > 100,
    incidents: records.slice(0, 100).map(record => {
      if (!/^INC\d+$/.test(record.number)) throw new Error("Invalid incident number");
      return Object.fromEntries(fields.map(key => {
        const value = record[key]?.display_value ?? record[key];
        return [key, typeof value === "string" ? value : ""];
      }));
    })
  };
}

async function loadQueue() {
  const file = await readFile(new URL("../agent-backend/.env", import.meta.url), "utf8").catch(() => "");
  const { SERVICENOW_URL: base, SERVICENOW_USER: user, SERVICENOW_PASSWORD: pass } =
    { ...parseEnv(file), ...process.env };
  if (!base || !user || !pass) throw new Error("Missing configuration");
  const url = new URL("/api/now/v2/table/incident", base);
  if (url.protocol !== "https:") throw new Error("HTTPS required");
  url.search = new URLSearchParams({
    sysparm_query: "active=true^stateNOT IN6,7,8^ORDERBYDESCsys_updated_on^ORDERBYsys_id",
    sysparm_limit: "101", sysparm_display_value: "true", sysparm_fields: fields.join(","),
    sysparm_exclude_reference_link: "true"
  });
  const response = await fetch(url, {
    headers: { Authorization: "Basic " + Buffer.from(user + ":" + pass).toString("base64"), Accept: "application/json" },
    redirect: "error", signal: AbortSignal.timeout(15000)
  });
  if (!response.ok) throw new Error("Lookup failed");
  return snapshot((await response.json()).result);
}

function configure(server) {
  let pending;
  server.middlewares.use("/incident-queue", async (req, res) => {
    res.setHeader("Cache-Control", "no-store");
    res.setHeader("Content-Type", "application/json");
    if (req.method !== "GET" || req.headers["x-command-center"] !== "1" ||
        !["127.0.0.1", "::1", "::ffff:127.0.0.1"].includes(req.socket.remoteAddress) ||
        (req.headers["sec-fetch-site"] && req.headers["sec-fetch-site"] !== "same-origin")) {
      res.writeHead(403).end();
      return;
    }
    try {
      pending ??= loadQueue().finally(() => { pending = null; });
      res.end(JSON.stringify(await pending));
    } catch {
      res.writeHead(503).end(JSON.stringify({error: "ServiceNow unavailable"}));
    }
  });
}
export default { name: "incident-queue", configureServer: configure, configurePreviewServer: configure };
