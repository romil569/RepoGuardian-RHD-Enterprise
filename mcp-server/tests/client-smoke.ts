import assert from "node:assert/strict";
import { createServer } from "node:http";
import type { AddressInfo } from "node:net";
import { Client } from "@modelcontextprotocol/client";
import { StdioClientTransport } from "@modelcontextprotocol/client/stdio";

// A small stand-in for the API, so that the test needs no running backend.
// Set REPOGUARDIAN_API_URL to run the same checks against a real one.
const calls: { path: string; token?: string; body?: { tool: string; payload: Record<string, unknown> } }[] = [];
const fake = createServer((request, response) => {
  let body = "";
  request.on("data", (part) => (body += part));
  request.on("end", () => {
    calls.push({ path: request.url ?? "", token: request.headers.authorization, body: body ? JSON.parse(body) : undefined });
    response.setHeader("Content-Type", "application/json");
    if (request.url === "/api/repositories") return void response.end(JSON.stringify([{ id: 7, full_name: "Owner/Repo" }]));
    if (body.includes('"issue_number":404')) response.statusCode = 422;
    response.end(JSON.stringify(response.statusCode === 422 ? { detail: "Issue not found in this repository" } : { ok: true }));
  });
});
await new Promise<void>((resolve) => fake.listen(0, "127.0.0.1", resolve));
const live = process.env.REPOGUARDIAN_API_URL;

const transport = new StdioClientTransport({
  command: process.execPath,
  args: ["./node_modules/tsx/dist/cli.mjs", "src/server.ts"],
  cwd: process.cwd(),
  env: { ...(process.env as Record<string, string>), REPOGUARDIAN_API_URL: live ?? `http://127.0.0.1:${(fake.address() as AddressInfo).port}`, REPOGUARDIAN_MCP_TOKEN: process.env.REPOGUARDIAN_MCP_TOKEN ?? "test-token-0123456789" },
  stderr: "pipe"
});
const client = new Client({ name: "repoguardian-mcp-smoke", version: "1.0.0" });
await client.connect(transport);

const { tools } = await client.listTools();
assert.equal(tools.length, 13);
assert.ok(tools.every((tool) => tool.description && tool.annotations?.destructiveHint === false));

const call = async (name: string, args: Record<string, unknown> = {}) => {
  const result = await client.callTool({ name, arguments: args });
  return { error: Boolean(result.isError), text: (result.content as { text: string }[])[0]!.text };
};
const listed = await call("rhd_list_repositories");
assert.equal(listed.error, false, listed.text);
const repository = (JSON.parse(listed.text) as { id: number; full_name: string }[])[0]!;
const samples: Record<string, Record<string, unknown>> = {
  rhd_search_repository: { query: "timeout" }, rhd_generate_report: { question: "What should I fix first?" }, rhd_investigate_issue: { issue_number: 9 },
  rhd_pr_risk: { pr_number: 105 }, rhd_prepare_action: { action_type: "ADD_LABEL" }
};
for (const { name } of tools) {
  if (name === "rhd_list_repositories") continue;
  const result = await call(name, { repository_id: repository.id, ...samples[name] });
  assert.equal(result.error, false, `${name}: ${result.text}`);
  if (live && name === "rhd_prepare_action") assert.match(result.text, /APPROVAL_REQUIRED/);
}
const missing = await call("rhd_investigate_issue", { repository_id: repository.id, issue_number: 404 });
assert.ok(missing.error && missing.text.includes("Issue not found"), missing.text);
assert.ok((await call("rhd_health_review", { repository_id: -1 })).error);

const { resources } = await client.listResources();
assert.ok(resources.some((resource) => resource.uri === "repoguardian://system/status"));
const { resourceTemplates } = await client.listResourceTemplates();
assert.ok(resourceTemplates.some((template) => template.uriTemplate === "repo://{owner}/{name}/summary"));
const summary = await client.readResource({ uri: `repo://${repository.full_name.toLowerCase()}/summary` });
assert.ok(JSON.stringify(summary).includes(repository.full_name));

const { prompts } = await client.listPrompts();
assert.ok(prompts.some((prompt) => prompt.name === "rhd-security-review"));
const prompt = await client.getPrompt({ name: "rhd-full-review", arguments: { repository: "owner/repo" } });
assert.equal(prompt.messages[0]?.role, "user");

if (!live) {
  assert.ok(calls.every((item) => item.token === "Bearer test-token-0123456789"));
  assert.ok(calls.every((item) => !item.body || !("approved" in item.body)));
}
await client.close();
fake.close();
console.log(`MCP checks passed (${tools.length} tools, ${live ? "real API" : "stand-in API"}).`);
