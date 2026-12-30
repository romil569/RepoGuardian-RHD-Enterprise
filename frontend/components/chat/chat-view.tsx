"use client";

import { ArrowUp, BookMarked, Square } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { WithRepository } from "@/components/app/page";
import { JobProgress } from "@/components/app/job-progress";
import { useApp } from "@/components/app/provider";
import { Button, cx, Dialog, Failure, Loading } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import type { Answer, Conversation, Message, Repo } from "@/lib/types";
import { AnswerView, Sources } from "./answer";

const STARTERS = [
  ["Get oriented", ["What does this repository do?", "Show me the architecture"]],
  ["Plan the work", ["What should I fix first?", "Which open pull requests are riskiest?", "Show duplicate issues"]],
  ["Check before you ship", ["Is it ready for a release?", "Which issues are security-related?", "What technical debt is there?"]]
] as const;

export function ChatView() {
  const { repository } = useApp();
  const params = useSearchParams();
  const conversation = params.get("c");
  // A new key gives every conversation and repository its own clean state.
  return <WithRepository>{() => <Chat key={`${repository?.id}`} repository={repository as Repo} conversation={conversation} first={params.get("q")} />}</WithRepository>;
}

function Chat({ repository, conversation, first }: { repository: Repo; conversation: string | null; first: string | null }) {
  const router = useRouter();
  const { refreshConversations, selectRepository } = useApp();
  const [messages, setMessages] = useState<Message[]>([]);
  const [loaded, setLoaded] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ problem: ApiError; question?: string } | null>(null);
  const [shown, setShown] = useState<{ message: Message["id"]; source: number | null } | null>(null);
  const [drawer, setDrawer] = useState(false);
  const request = useRef<AbortController | null>(null);
  const asked = useRef<string | null>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const open = useRef<string | null>(null);

  useEffect(() => () => request.current?.abort(), []);

  const load = useCallback((id: string) => {
    const controller = new AbortController();
    api<Conversation & { messages: Message[] }>(`/api/v5/conversations/${id}`, { signal: controller.signal })
      .then((data) => {
        open.current = id;
        setMessages(data.messages);
        setLoaded(id);
        setShown(null);
        setError(null);
        if (data.repository_id !== repository.id) selectRepository(data.repository_id);
      })
      .catch((problem) => { if (!controller.signal.aborted) { setLoaded(id); setMessages([]); setError({ problem: problem instanceof ApiError ? problem : new ApiError("The conversation could not be opened.", 0) }); } });
    return () => controller.abort();
  }, [repository.id, selectRepository]);

  useEffect(() => {
    if (conversation === open.current) return;
    if (conversation) return load(conversation);
    // "New conversation" was chosen: start from an empty page.
    request.current?.abort();
    open.current = null;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setMessages([]);
    setLoaded(null);
    setShown(null);
    setError(null);
    input.current?.focus();
  }, [conversation, load]);

  const ask = useCallback(async (text: string) => {
    const question = text.trim();
    if (!question) return;
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    const now = new Date().toISOString();
    setMessages((current) => [...current, { id: `question-${now}`, role: "user", content: question, answer: null, created_at: now }]);
    setDraft("");
    setBusy(true);
    setError(null);
    try {
      const answer = await api<Answer & { session_id: string }>("/api/rhd/query", { method: "POST", signal: controller.signal, body: { repository_id: repository.id, question, session_id: open.current } });
      const id = `answer-${now}`;
      setMessages((current) => [...current, { id, role: "assistant", content: answer.answer, answer, created_at: new Date().toISOString() }]);
      setShown({ message: id, source: null });
      open.current = answer.session_id;
      setLoaded(answer.session_id);
      router.replace(`/chat?c=${answer.session_id}`, { scroll: false });
      refreshConversations();
    } catch (problem) {
      const stopped = controller.signal.aborted;
      setMessages((current) => current.filter((item) => item.id !== `question-${now}`));
      if (!stopped || controller.signal.reason === "stopped") setDraft((current) => current || question);
      if (!stopped) setError({ problem: problem instanceof ApiError ? problem : new ApiError("The question could not be answered.", 0), question });
    } finally {
      if (request.current === controller) setBusy(false);
    }
  }, [refreshConversations, repository.id, router]);

  useEffect(() => {
    if (!first) asked.current = null;
    if (!first || asked.current === first) return;
    // The timer keeps React's development double-run from sending the question twice.
    const timer = setTimeout(() => {
      asked.current = first;
      // A question handed over from another page always starts its own conversation.
      open.current = null;
      void ask(first);
    });
    return () => clearTimeout(timer);
     
  }, [first, ask]);

  useEffect(() => { if (messages.length) bottom.current?.scrollIntoView({ block: "end", behavior: "smooth" }); }, [messages.length, busy]);

  const visible = messages.filter((item) => item.role !== "system");
  const answered = visible.filter((item) => item.answer);
  const context = answered.find((item) => item.id === shown?.message) ?? answered[answered.length - 1];
  const showSource = (message: Message["id"], source: number) => {
    setShown({ message, source });
    if (matchMedia("(min-width: 1280px)").matches) requestAnimationFrame(() => document.querySelector(`[data-panel] [data-source="${source}"]`)?.scrollIntoView({ block: "nearest" }));
    else setDrawer(true);
  };
  const waiting = Boolean(conversation) && loaded !== conversation && !busy;

  return (
    <div className="flex h-full min-h-0">
      <section aria-label="Conversation" className="flex min-w-0 flex-1 flex-col">
        <h1 className="sr-only">Ask RHD about {repository.full_name}</h1>
        <div className="min-h-0 flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-3xl px-4 py-6 sm:px-6">
            <JobProgress />
            {waiting ? <Loading /> : visible.length === 0 && !error ? (
              <div className="py-6 sm:py-14">
                <h2 className="text-2xl">Ask about {repository.name}</h2>
                <p className="mt-1 max-w-xl text-muted">Every fact in an answer links to an issue, a pull request, a release or a line of code. Guesses are marked as guesses.</p>
                <div className="mt-8 grid gap-6 sm:grid-cols-3">{STARTERS.map(([title, questions]) => <div key={title}><h3 className="mb-1.5 text-[13px] text-muted">{title}</h3><ul className="space-y-1">{questions.map((item) => <li key={item}><button type="button" onClick={() => void ask(item)} className="-mx-2 rounded-lg px-2 py-1.5 text-left hover:bg-sunken hover:text-accent">{item}</button></li>)}</ul></div>)}</div>
              </div>
            ) : null}
            <ol className="space-y-8">
              {visible.map((item, index) => (
                <li key={item.id}>
                  {item.role === "user" ? <div className="flex justify-end"><p className="max-w-[85%] whitespace-pre-wrap break-words rounded-2xl rounded-br-md bg-sunken px-4 py-2.5"><span className="sr-only">You asked: </span>{item.content}</p></div>
                    : item.answer ? <AnswerView question={visible[index - 1]?.content ?? "Answer"} answer={item.answer} busy={busy} last={index === visible.length - 1} onAsk={(text) => void ask(text)} onSource={(source) => showSource(item.id, source)} />
                    : <p className="text-muted">{item.content}</p>}
                </li>
              ))}
            </ol>
            {busy && <p role="status" className="mt-8 flex items-center gap-2 text-muted"><span aria-hidden className="h-2 w-2 animate-pulse rounded-full bg-accent" />Looking through the repository</p>}
            {error && <div className="mt-6"><Failure error={error.problem} retry={error.question ? () => void ask(error.question as string) : undefined} /></div>}
            <div ref={bottom} className="h-6" />
          </div>
        </div>
        <form className="mx-auto w-full max-w-3xl px-4 pb-4 sm:px-6" onSubmit={(event) => { event.preventDefault(); if (!busy) void ask(draft); }}>
          <div className="card flex items-end gap-2 p-2 focus-within:border-accent">
            <textarea ref={input} rows={1} maxLength={4000} value={draft} onChange={(event) => setDraft(event.target.value)} aria-label="Your question" placeholder={`Ask about ${repository.name}`}
              onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); if (!busy) void ask(draft); } }}
              className="max-h-40 min-h-10 min-w-0 flex-1 resize-none bg-transparent px-2 py-2 placeholder:text-muted [field-sizing:content] focus-visible:outline-none" />
            {context && <Button small tone="ghost" icon={BookMarked} className="mb-1 xl:hidden" onClick={() => setDrawer(true)}>Sources</Button>}
            {/* The keys stop React from turning the clicked Stop button into a submit button. */}
            {busy ? <Button key="stop" aria-label="Stop" className="!w-10 !px-0" onClick={() => request.current?.abort("stopped")}><Square aria-hidden className="h-3.5 w-3.5 fill-current" /></Button> : <Button key="send" type="submit" tone="primary" aria-label="Send" className="!w-10 !px-0" disabled={!draft.trim()}><ArrowUp aria-hidden className="h-5 w-5" /></Button>}
          </div>
          <p className="mt-1.5 text-center text-xs text-muted">Enter sends, Shift and Enter adds a line. Check the sources before you act.</p>
        </form>
      </section>
      <aside data-panel aria-label="Sources" className={cx("hidden w-80 shrink-0 overflow-y-auto border-l bg-surface", context && "xl:block")}><h2 className="px-5 pt-4 text-[15px]">Sources</h2><Sources answer={context?.answer ?? null} active={shown?.source ?? null} /></aside>
      <Dialog side="right" title="Sources" open={drawer} onClose={() => setDrawer(false)}><Sources answer={context?.answer ?? null} active={shown?.source ?? null} /></Dialog>
    </div>
  );
}
