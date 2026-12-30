"use client";

import { useState, type ReactNode } from "react";
import { Loaded, Page } from "@/components/app/page";
import { useApp } from "@/components/app/provider";
import { Badge, Button, Card, Failure, PageHeader, type Tone } from "@/components/ui";
import { accessToken, api, API_BASE_URL, ApiError } from "@/lib/api";
import { dateTime, words } from "@/lib/format";
import type { Status } from "@/lib/types";
import { useApi } from "@/lib/use-api";

type Provider = { provider: string; model: string; state: string; runs_locally: boolean; last_error: string | null };
type Access = { signed_in: boolean; credential_source: string; reachable: boolean; rate_limit: { limit: number | null; remaining: number | null } | null; detail: string | null };

function Row({ name, tone, state, children }: { name: string; tone?: Tone; state?: string; children?: ReactNode }) {
  return <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-1 px-4 py-3 sm:px-5"><dt className="font-medium">{name}</dt><dd className="min-w-0 max-w-xl flex-1 basis-60 text-muted sm:text-right">{state && <Badge tone={tone}>{state}</Badge>}{children && <span className="mt-1 block text-[13px]">{children}</span>}</dd></div>;
}

export function SettingsView() {
  const status = useApi<Status>("/api/system/status");
  return (
    <Page>
      <PageHeader title="Settings" description="What this installation is connected to. Values are set on the server, in the .env file." />
      <div className="space-y-5">
        {status.error?.code === "ACCESS_TOKEN_REQUIRED" || status.data ? <AccessToken required={status.error?.code === "ACCESS_TOKEN_REQUIRED"} /> : null}
        <Card title="Status">
          <Loaded from={status}>
            {(data) => (
              <dl className="divide-y">
                <Row name="API" tone="good" state="Running">{API_BASE_URL}</Row>
                <Row name="Database" tone={data.database === "ok" ? "good" : "critical"} state={data.database === "ok" ? "Connected" : "Not available"}>{data.database_kind === "postgresql" ? "PostgreSQL" : "SQLite, a file on the server"}</Row>
                <Row name="Background analysis" tone={data.background_jobs === "off" ? "high" : "good"} state={words(data.background_jobs)}>{data.queue}</Row>
                <Row name="Search" tone="good" state="Working">{data.search}</Row>
                <Row name="Writing to GitHub" tone={data.github_writes === "disabled" ? "neutral" : "high"} state={data.github_writes === "disabled" ? "Off" : "On, with approval"}>{data.write_repository ? `Only to ${data.write_repository}` : "Set GITHUB_WRITE_MODE=enabled to allow approved labels and comments."}</Row>
                <Row name="GitHub webhooks" tone={data.webhooks === "signed" ? "good" : data.webhooks === "off" ? "neutral" : "high"} state={words(data.webhooks)}>{data.webhooks === "off" ? "Set GITHUB_WEBHOOK_SECRET to receive signed events." : undefined}</Row>
              </dl>
            )}
          </Loaded>
        </Card>
        <GitHubCard />
        <Providers />
        <Evaluation />
        <Policy />
      </div>
    </Page>
  );
}

function AccessToken({ required }: { required: boolean }) {
  const { refresh } = useApp();
  const [value, setValue] = useState("");
  const [saved, setSaved] = useState(() => typeof window !== "undefined" && Boolean(accessToken.get()));
  if (!required && !saved) return null;
  const store = (token: string) => { accessToken.set(token); setSaved(Boolean(token)); setValue(""); refresh(); location.reload(); };
  return (
    <Card id="access" title="Access token">
      <form className="px-4 pb-4 sm:px-5" onSubmit={(event) => { event.preventDefault(); if (value.trim()) store(value.trim()); }}>
        <p className="mb-3 text-muted">{required ? "This server asks for its access token (API_ACCESS_TOKEN). " : "A token is in use. "}It is kept in this browser tab only. Do not enter a GitHub or AI provider key here.</p>
        <div className="flex flex-wrap gap-2"><input type="password" autoComplete="off" value={value} onChange={(event) => setValue(event.target.value)} aria-label="Access token" className="field !w-auto min-w-0 flex-1 basis-60" /><Button type="submit" tone="primary" disabled={!value.trim()}>Use token</Button>{saved && <Button onClick={() => store("")}>Forget token</Button>}</div>
      </form>
    </Card>
  );
}

function GitHubCard() {
  const { status } = useApp();
  const [result, setResult] = useState<Access | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (status?.mode === "PUBLIC_READ_ONLY") return null;
  async function check() {
    setBusy(true);
    setError(null);
    try { setResult(await api<Access>("/api/system/github")); } catch (problem) { setError(problem instanceof ApiError ? problem.message : "The check failed."); } finally { setBusy(false); }
  }
  return (
    <Card title="GitHub access" action={<Button small busy={busy} onClick={() => void check()}>Check now</Button>}>
      <div className="px-4 pb-4 sm:px-5">{error ? <Failure error={error} /> : result ? <p>{result.reachable ? "GitHub is reachable. " : `GitHub is not reachable. ${result.detail ?? ""} `}{result.signed_in ? `Signed in through ${result.credential_source === "github_cli" ? "the GitHub CLI" : "GITHUB_TOKEN"}.` : "Not signed in, so only public repositories work, with 60 requests an hour."}{result.rate_limit?.remaining != null && ` ${result.rate_limit.remaining} of ${result.rate_limit.limit} requests are left this hour.`}</p> : <p className="text-muted">Asks GitHub whether the server is signed in and how many requests are left this hour.</p>}</div>
    </Card>
  );
}

const PROVIDER_TONE: Record<string, Tone> = { WORKING: "good", ALWAYS_ON: "good", FAILING: "critical", PAUSED_AFTER_ERRORS: "critical", CONFIGURED_NOT_TESTED: "info" };

function Providers() {
  const { status } = useApp();
  const gateway = useApi<{ active: string; providers: Provider[] }>("/api/platform/model-gateway");
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function test() {
    setBusy(true);
    try {
      const answer = await api<{ provider: string; status: string; error: string | null }>("/api/platform/model-gateway/probe", { method: "POST", body: {} });
      setMessage(answer.provider === "deterministic" ? "No language model answered, so the built-in rules are in use." : `${answer.provider} answered.`);
    } catch (problem) { setMessage(problem instanceof Error ? problem.message : "The test failed."); } finally { setBusy(false); gateway.reload(); }
  }
  return (
    <Card title="Language model" action={status?.mode !== "PUBLIC_READ_ONLY" && <Button small busy={busy} onClick={() => void test()}>Test</Button>}>
      <Loaded from={gateway}>
        {(data) => (
          <>
            <p className="px-4 pb-3 text-muted sm:px-5">{data.active === "deterministic" ? "None is in use. Answers come from built-in rules and the evidence they find. A model is optional and would only add a short summary." : `${data.active} writes the short summaries. Their citations are checked before you see them.`}</p>
            {message && <p role="status" className="mx-4 mb-3 rounded-lg bg-sunken px-3 py-2 sm:mx-5">{message}</p>}
            <dl className="divide-y border-t">{data.providers.map((item) => <Row key={item.provider} name={item.provider === "deterministic" ? "Built-in rules" : item.provider} tone={PROVIDER_TONE[item.state]} state={words(item.state)}>{item.provider !== "deterministic" && `${item.model}, ${item.runs_locally ? "runs on this computer" : "sends evidence text to an outside service"}`}{item.last_error && `. ${item.last_error}`}</Row>)}</dl>
          </>
        )}
      </Loaded>
    </Card>
  );
}

type Score = { cases?: number; accuracy?: number; precision?: number; recall?: number; hit_rate_at_5?: number; pairwise_accuracy?: number; handled_correctly?: number; facts_without_valid_citation?: number; verified_facts?: number };
type EvaluationResult = { status: string; ran_at?: string; limits?: string[]; held_out_intent_routing: Record<"english" | "hinglish", Score> } & Record<Exclude<string, "held_out_intent_routing">, Score>;

function Evaluation() {
  const latest = useApi<EvaluationResult>("/api/evaluation");
  const [fresh, setFresh] = useState<EvaluationResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const result = fresh ?? latest.data;
  const percent = (value: number | undefined) => (value === undefined ? "" : `${Math.round(value * 100)}%`);
  async function run() {
    setBusy(true);
    setError(null);
    try { setFresh(await api<EvaluationResult>("/api/evaluation/run", { method: "POST" })); } catch (problem) { setError(problem instanceof Error ? problem.message : "The run failed."); } finally { setBusy(false); }
  }
  const rows: [string, string, number | undefined][] = result?.status === "OK" ? [
    ["Finds a right source in the top five", percent(result.retrieval.hit_rate_at_5), result.retrieval.cases],
    ["Picks the right issue category", percent(result.classification.accuracy), result.classification.cases],
    ["Security reports found", percent(result.security_signals.recall), result.security_signals.cases],
    ["Security flags that were right", percent(result.security_signals.precision), undefined],
    ["Duplicate pairs found", percent(result.duplicate_pairs.recall), result.duplicate_pairs.cases],
    ["Ranks the more urgent of two issues higher", percent(result.priority_order.pairwise_accuracy), result.priority_order.cases],
    ["Understands a question it was not tuned for", percent(result.held_out_intent_routing.english.accuracy), result.held_out_intent_routing.english.cases],
    ["The same in Hinglish", percent(result.held_out_intent_routing.hinglish.accuracy), result.held_out_intent_routing.hinglish.cases],
    ["Facts without a valid source", String(result.grounding.facts_without_valid_citation), result.grounding.verified_facts],
    ["GitHub failures explained correctly", `${result.failure_handling.handled_correctly}`, result.failure_handling.cases]
  ] : [];
  return (
    <Card title="Quality check" action={<Button small busy={busy} onClick={() => void run()}>Run now</Button>}>
      <div className="px-4 pb-4 sm:px-5">
        <p className="text-muted">Scores the rules on a small made-up repository with known answers. It does not measure your repositories.</p>
        {error && <div className="mt-3"><Failure error={error} /></div>}
        {rows.length > 0 && (
          <><table className="mt-3 w-full"><thead><tr className="text-left text-[13px] text-muted"><th className="py-1 font-medium">Check</th><th className="text-right font-medium">Result</th><th className="w-20 text-right font-medium">Cases</th></tr></thead><tbody>{rows.map(([name, value, cases]) => <tr key={name} className="border-t"><td className="py-1.5 pr-3">{name}</td><td className="text-right font-medium tabular-nums">{value}</td><td className="text-right tabular-nums text-muted">{cases}</td></tr>)}</tbody></table>
            {result?.ran_at && <p className="mt-2 text-[13px] text-muted">Ran {dateTime(result.ran_at)}.</p>}
            <ul className="mt-2 list-disc space-y-1 pl-4 text-[13px] text-muted">{result?.limits?.map((item) => <li key={item}>{item}</li>)}</ul></>
        )}
      </div>
    </Card>
  );
}

function Policy() {
  const policy = useApi<Record<string, unknown>>("/api/settings/policy");
  return (
    <Card title="Rules and limits">
      <Loaded from={policy}>{(data) => <dl className="grid gap-x-10 px-4 pb-4 sm:px-5 md:grid-cols-2">{Object.entries({ ...data, ...(data.sync_limits as object) }).filter(([, value]) => typeof value !== "object").map(([key, value]) => <div key={key} className="flex justify-between gap-4 border-t py-1.5"><dt className="text-muted">{key in (data.sync_limits as object) ? `Newest ${words(key).toLowerCase()} read` : words(key)}</dt><dd className="break-all text-right tabular-nums">{typeof value === "boolean" ? (value ? "Yes" : "No") : String(value)}</dd></div>)}</dl>}</Loaded>
    </Card>
  );
}
