"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowDownToLine, ArrowRight, ArrowUpRight, BookOpen, CalendarDays, Check, CheckCircle2, Clock3,
  FileText, FolderOpen, GraduationCap, RotateCcw, Send, Sparkles, Trash2, Upload, X } from "lucide-react";
import { Empty, Hero, IconBox, Notice, Section, SourceChips, STRATEGY_NAMES } from "./components";
import type { Citation, Document, Health, Message, Plan, PlanningIntent, Profile, Quiz, QuizResult,
  Strategy, TaskInput, Workspace } from "./types";

export type Action = <T>(operation: () => Promise<T>) => Promise<T | undefined>;
export type Api = <T>(path: string, init?: RequestInit) => Promise<T>;
export type Navigate = (section: "overview" | "library" | "chat" | "plan" | "progress" | "evaluation" | "traces") => void;

type Shared = {
  workspace: Workspace; api: Api; execute: Action; refresh: () => Promise<void>;
  openSource: (source: Citation) => void; busy: boolean;
};

export function Overview({ workspace, navigate }: { workspace: Workspace; navigate: Navigate }) {
  const completed = workspace.tasks.filter(task => task.done).length;
  const metrics = [
    { label: "Knowledge sources", value: workspace.documents.length, color: "purple", icon: FolderOpen, section: "library" as const },
    { label: "Questions asked", value: workspace.messages.length, color: "blue", icon: Sparkles, section: "chat" as const },
    { label: "Tasks completed", value: `${completed}/${workspace.tasks.length}`, color: "green", icon: CheckCircle2, section: "plan" as const },
  ];
  const entryPoints = [
    { title: "Ask your sources", text: "Explore a topic and open the exact passages behind the answer.",
      icon: Sparkles, section: "chat" as const, color: "purple" },
    { title: "Build a study plan", text: "Turn a deadline and a time budget into tasks you can review and track.",
      icon: CalendarDays, section: "plan" as const, color: "blue" },
    { title: "Practice & track progress", text: "Practice active recall and see which topics need more attention.",
      icon: GraduationCap, section: "progress" as const, color: "green" },
  ];
  return <>
    <Hero title={workspace.name} subtitle="Organize your course material, find answers in your notes, and plan what to study next.">
      <button type="button" className="button light" onClick={() => navigate("chat")}><Sparkles size={17} /> Ask your notes <ArrowRight size={16} /></button>
    </Hero>
    <div className="stats">{metrics.map(({ label, value, color, icon: Icon, section }) =>
      <button type="button" className="card stat" key={label} onClick={() => navigate(section)}>
        <IconBox color={color}><Icon size={19} /></IconBox><div><span>{label}</span><strong>{value}</strong></div>
        <ArrowUpRight size={15} className="muted stat-arrow" />
      </button>)}</div>
    <Section title="Continue studying" />
    <div className="feature-grid">{entryPoints.map(({ title, text, icon: Icon, color, section }) =>
      <button type="button" className="card feature" key={title} onClick={() => navigate(section)}>
        <IconBox color={color}><Icon size={19} /></IconBox><h3>{title}</h3><p>{text}</p><ArrowRight size={16} />
      </button>)}</div>
    <section className="card section-card"><Section title="Recent sources"
      action={<button type="button" className="text-button" onClick={() => navigate("library")}>View library <ArrowRight size={15} /></button>} />
      {workspace.documents.length ? <div className="document-list">{workspace.documents.slice(0, 3).map(doc =>
        <div className="document-row" key={doc.id}><IconBox><FileText size={17} /></IconBox>
          <div><strong>{doc.name}</strong><span>{doc.passages} {doc.passages === 1 ? "passage" : "passages"}</span></div></div>)}</div>
        : <p className="muted">Add your first file to start asking questions about it.</p>}
    </section>
  </>;
}

export function Library({ workspace, api, execute, refresh, busy, openDocument }: Shared & {
  openDocument: (document: Document) => void;
}) {
  const fileInput = useRef<HTMLInputElement>(null);
  const [notice, setNotice] = useState("");
  const [selected, setSelected] = useState<File[]>([]);
  const [language, setLanguage] = useState("eng");
  const [confirm, setConfirm] = useState<string | null>(null);
  const indexing = workspace.documents.some(doc => doc.status === "queued" || doc.status === "processing");
  const hostedUpload = process.env.NEXT_PUBLIC_STUDY_HOSTED_UPLOAD === "1";

  useEffect(() => {
    if (!indexing) return;
    const timer = window.setInterval(() => { void refresh().catch(() => {}); }, 1800);
    return () => window.clearInterval(timer);
  }, [indexing, refresh]);

  async function indexAgain(id: string, action: "retry" | "reindex") {
    const result = await execute(() => api(`/documents/${id}/${action}?language=${encodeURIComponent(language)}`, { method: "POST" }));
    if (result) await refresh();
  }


  async function upload() {
    if (!selected.length) return;
    if (hostedUpload && selected.reduce((size, file) => size + file.size, 0) > 4 * 1024 * 1024) {
      setNotice("This hosted workspace accepts up to 4 MiB per batch. Select smaller files or upload them separately.");
      return;
    }
    setNotice("");
    const form = new FormData();
    selected.forEach(file => form.append("files", file));
    form.set("language", language);
    const result = await execute(() => api<{ documents: Document[]; errors: { name: string; detail: string }[] }>(
      "/documents", { method: "POST", body: form }));
    if (!result) return;
    const queued = result.documents.filter(doc => doc.status === "queued").length;
    setNotice([queued ? `Queued ${queued} file(s) for indexing.`
      : result.documents.length ? `Indexed ${result.documents.length} file(s).` : "",
      ...result.errors.map(file => `${file.name}: ${file.detail}`)].filter(Boolean).join(" "));
    setSelected([]);
    if (fileInput.current) fileInput.current.value = "";
    await refresh();
  }

  async function remove(id: string) {
    const result = await execute(async () => { await api(`/documents/${id}`, { method: "DELETE" }); return true; });
    if (result) { setConfirm(null); await refresh(); }
  }

  return <>
    <Section title="Knowledge base" text="Upload course files and inspect the passages available to retrieval." />
    <section className="card section-card">
      <form onSubmit={event => { event.preventDefault(); void upload(); }}>
        <label className="upload-drop" onDragOver={event => event.preventDefault()} onDrop={event => {
          event.preventDefault(); setSelected(Array.from(event.dataTransfer.files));
        }}>
          <input ref={fileInput} type="file" multiple aria-label="Choose source files" accept=".txt,.pdf,.docx,.pptx,.png,.jpg,.jpeg,.webp"
            onChange={event => setSelected(Array.from(event.target.files ?? []))} />
          <IconBox><Upload size={22} /></IconBox>
          <strong>Drop files here or click to browse</strong><span>TXT, PDF, Word, PowerPoint and images · {hostedUpload ? "4 MiB per batch" : "12 MiB each"}</span>
        </label>
        {!!selected.length && <p className="picked-files">{selected.map(file => file.name).join(", ")}</p>}
        <div className="form-actions"><label>OCR language
          <input value={language} onChange={event => setLanguage(event.target.value)} placeholder="eng" pattern="[a-z]{3}(_[a-z]{3,5})?(\+[a-z]{3}(_[a-z]{3,5})?){0,2}" />
        </label><button className="button primary" type="submit" disabled={busy || !selected.length}><Upload size={16} /> Index sources</button></div>
      </form>
      {notice && <Notice>{notice}</Notice>}
    </section>
    <section className="card section-card"><Section title="Course sources" text={`${workspace.documents.length} indexed files`} />
      {workspace.documents.length ? <div className="document-list">{workspace.documents.map(doc =>
        <div className="document-row" key={doc.id}>
          <IconBox><FileText size={18} /></IconBox>
          <button type="button" className="document-link" onClick={() => openDocument(doc)}>
            <strong>{doc.name}</strong><span>{doc.status && doc.status !== "indexed"
              ? doc.error ? `${doc.status}: ${doc.error}` : doc.status
              : `${doc.passages} ${doc.passages === 1 ? "passage" : "passages"}`}</span>
          </button>
          {(doc.status === "failed" || doc.status === "partial") && <button type="button" className="button secondary small" disabled={busy}
            onClick={() => void indexAgain(doc.id, "retry")}>Retry indexing</button>}
          {(!doc.status || doc.status === "indexed") && doc.name.toLowerCase().endsWith(".pdf") &&
            <button type="button" className="icon-button" title="Reindex PDF" aria-label={`Reindex ${doc.name}`} disabled={busy}
              onClick={() => void indexAgain(doc.id, "reindex")}><RotateCcw size={17} /></button>}
          <a href={`/api/courses/${workspace.id}/documents/${doc.id}/original`} className="icon-button" title="Download original" aria-label={`Download ${doc.name}`}><ArrowDownToLine size={17} /></a>
          {confirm === doc.id
            ? <><button className="button danger small" disabled={busy} onClick={() => void remove(doc.id)}>Remove</button>
              <button className="icon-button" onClick={() => setConfirm(null)} aria-label="Cancel removal"><X size={16} /></button></>
            : <button className="icon-button" type="button" onClick={() => setConfirm(doc.id)} aria-label={`Remove ${doc.name}`}><Trash2 size={17} /></button>}
        </div>)}</div> : <Empty title="No sources yet">Add a document to start building this course’s library.</Empty>}
    </section>
  </>;
}

const SAMPLE_PROMPTS = [
  "How does hybrid search combine keyword and vector retrieval?",
  "What does a human approval checkpoint do?",
  "How do recall and precision at K differ?",
];

export function Chat({ workspace, api, execute, refresh, openSource, busy, health }: Shared & { health: Health | null }) {
  const [strategy, setStrategy] = useState<Strategy>("hybrid");
  const [question, setQuestion] = useState("");
  const end = useRef<HTMLDivElement>(null);

  async function send(text: string) {
    if (!text.trim()) return;
    const response = await execute(() => api<Message>("/ask", {
      method: "POST", body: JSON.stringify({ question: text, strategy }),
    }));
    if (response) {
      setQuestion("");
      await refresh();
      requestAnimationFrame(() => end.current?.scrollIntoView({ behavior: "smooth", block: "nearest" }));
    }
  }

  async function removeTurn(message: Message) {
    if (!window.confirm("Delete this conversation turn and all later turns that may refer to it?")) return;
    await execute(async () => {
      await api(`/memory/messages/${message.id}`, { method: "DELETE" });
      await refresh();
    });
  }

  return <>
    <Section title="Ask your workspace" text="Ask a question about your course material and verify the answer against its sources."
      action={<label className="inline-label">Retrieval strategy<select value={strategy}
        onChange={event => setStrategy(event.target.value as Strategy)}>
        {Object.entries(STRATEGY_NAMES).map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select></label>} />
    <section className="card chat">
      <div className="conversation">
        {!workspace.messages.length && <div className="chat-empty">
          <IconBox><Sparkles size={23} /></IconBox><h3>What are you studying?</h3>
          <p>{workspace.documents.length ? "Ask a question or try one of the examples below." : "Upload sources in the Knowledge base to give your questions context."}</p>
          {!!workspace.documents.length && <div className="prompt-list">{SAMPLE_PROMPTS.map(prompt =>
            <button type="button" key={prompt} onClick={() => void send(prompt)} disabled={busy}>{prompt}<ArrowUpRight size={14} /></button>)}</div>}
        </div>}
        {workspace.messages.map(message => <article className="message" key={message.id}>
          <p className="user-question">{message.question}{" "}
            <button type="button" className="text-button" disabled={busy}
              onClick={() => void removeTurn(message)}>Delete from here</button></p>
          <div className="assistant-answer"><IconBox><Sparkles size={17} /></IconBox>
            <div><div className="answer-label">{message.result.mode === "llm" ? "Grounded answer" :
              message.result.mode === "extractive" ? "Relevant passages" : "Insufficient evidence"}
              <span>{message.result.engine}</span></div>
              <p className="preline">{message.result.answer}</p>
              <SourceChips citations={message.result.citations} open={openSource} />
            </div></div>
        </article>)}
        <div ref={end} />
      </div>
      <form className="chat-composer" onSubmit={event => { event.preventDefault(); void send(question); }}>
        <textarea aria-label="Ask a question" value={question} onChange={event => setQuestion(event.target.value)}
          placeholder="Ask a question about your course…" rows={2} maxLength={1200}
          onKeyDown={event => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); if (!busy) void send(question); } }} />
        <div><span>{health?.model_configured ? "Model adapter configured" : "Local retrieval mode"}</span>
          <button type="submit" className="button primary" disabled={busy || question.trim().length < 2}>Send <Send size={16} /></button></div>
      </form>
    </section>
  </>;
}

function localDay(offset: number) {
  const date = new Date();
  date.setDate(date.getDate() + offset);
  const year = date.getFullYear();
  return `${year}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

function ReviewPlan({ plan, execute, api, refresh, openSource, busy }: Pick<Shared, "execute" | "api" | "refresh" | "openSource" | "busy"> & { plan: Plan }) {
  const [tasks, setTasks] = useState(plan.payload.tasks);
  const submission = useRef<{ body: string; key: string } | null>(null);

  function change<K extends keyof TaskInput>(index: number, key: K, value: TaskInput[K]) {
    setTasks(current => current.map((task, i) => i === index ? { ...task, [key]: value } : task));
  }

  async function decide(action: "approve" | "reject") {
    const body = JSON.stringify({ action, tasks: action === "approve" ? tasks : undefined });
    if (submission.current?.body !== body) submission.current = { body, key: crypto.randomUUID() };
    const key = submission.current.key;
    await execute(() => api<Plan>(`/plans/${plan.id}/decision`, {
      method: "POST", body, headers: { "Idempotency-Key": key },
    }));
    await refresh().catch(() => {});
  }

  return <section className="card section-card"><Section title="Review proposed plan"
    text={`${plan.payload.goal} · ${plan.payload.validation.days} days · ${plan.payload.validation.total_minutes} minutes`} />
    <SourceChips citations={plan.payload.sources} open={openSource} />
    {plan.payload.practice_sample && <div className="case-row">
      <strong>Practice preview · {plan.payload.practice_sample.topic}</strong>
      <p>{plan.payload.practice_sample.question}</p>
      <SourceChips citations={[plan.payload.practice_sample.citation]} open={openSource} />
    </div>}
    {plan.payload.replan && <Notice>Approving this replan replaces the listed unfinished tasks in the previous plan.</Notice>}
    {!!plan.payload.replan_reasons?.length && <ul className="compact-details">
      {plan.payload.replan_reasons.map(reason => <li key={reason}>{reason}</li>)}
    </ul>}
    {plan.payload.mode === "local_rules" && <Notice>This draft uses local rules. No model-generated plan is available.</Notice>}
    {!!plan.payload.replaces?.length && <details className="compact-details"><summary>Tasks this draft will replace</summary>
      {plan.payload.replaces.map((task, index) => <p key={index}>{task.day} · {task.title} · {task.minutes} min</p>)}</details>}
    <form onSubmit={event => { event.preventDefault(); void decide("approve"); }}>
      <div className="edit-list">{tasks.map((task, index) => <div className="edit-row" key={index}>
        <label>Task<input value={task.title} onChange={event => change(index, "title", event.target.value)} required maxLength={220} /></label>
        <label>Topic<input value={task.topic} onChange={event => change(index, "topic", event.target.value)} required maxLength={120} /></label>
        <label>Study date<input type="date" value={task.day} onChange={event => change(index, "day", event.target.value)}
          min={plan.payload.start} max={plan.payload.deadline} required /></label>
        <label>Minutes<input type="number" min={5} max={plan.payload.minutes_per_day} value={task.minutes}
          onChange={event => change(index, "minutes", Number(event.target.value))} required /></label>
        <button type="button" className="icon-button" onClick={() => setTasks(items => items.filter((_, i) => index !== i))}
          disabled={tasks.length === 1} aria-label={`Remove task ${index + 1}`}><X size={18} /></button>
      </div>)}</div>
      <div className="plan-actions"><button className="button primary" type="submit" disabled={busy}><Check size={17} /> Approve and save</button>
        <button className="button secondary" type="button" onClick={() => void decide("reject")} disabled={busy}>Reject draft</button></div>
    </form>
  </section>;
}

export function Planner(props: Shared) {
  const { workspace, api, execute, refresh, busy } = props;
  const [goal, setGoal] = useState(workspace.profile.goal ?? "");
  const [start, setStart] = useState(localDay(0));
  const [deadline, setDeadline] = useState(localDay(7));
  const [minutes, setMinutes] = useState<number | "">(45);
  const [exam, setExam] = useState("");
  const [timezone, setTimezone] = useState("");
  const [priorities, setPriorities] = useState("");
  const [intent, setIntent] = useState<PlanningIntent | null>(null);
  const [clarification, setClarification] = useState("");
  const [suggestionKey, setSuggestionKey] = useState("");
  const request = useRef<{ body: string; replan: boolean; key: string } | null>(null);
  const form = useRef<HTMLFormElement>(null);

  async function applyGoalConstraints() {
    const browserTimezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    const result = await execute(() => api<PlanningIntent>(
      "/planning-intent", { method: "POST", body: JSON.stringify({ goal, start: start || localDay(0), timezone: timezone || browserTimezone }) }));
    if (!result) return;
    if (result.start) setStart(result.start);
    setDeadline(result.conflicts.some(item => /deadline|exam/i.test(item)) ? "" : result.deadline ?? "");
    setMinutes(result.minutes_per_day ?? "");
    setExam(result.exam_date ?? "");
    if (result.timezone) setTimezone(result.timezone);
    setPriorities(result.priorities.map(item => item.value).join(", "));
    setIntent(result);
    setClarification(result.missing.length ? `Please confirm or enter your ${result.missing.join(" and ")}.`
      : "Review and confirm the extracted schedule before drafting.");
  }

  async function draft(replan: boolean) {
    if (!form.current?.reportValidity() || minutes === "") return;
    const body = JSON.stringify({ goal, start, deadline, minutes_per_day: minutes, exam_date: exam || null,
      timezone: timezone || Intl.DateTimeFormat().resolvedOptions().timeZone,
      priorities: priorities.split(/[,，]/).map(item => item.trim()).filter(Boolean).slice(0, 5) });
    if (request.current?.body !== body || request.current.replan !== replan) {
      request.current = { body, replan, key: crypto.randomUUID() };
    }
    const key = request.current.key;
    const suggestion = replan && suggestionKey ? `&recommendation=${encodeURIComponent(suggestionKey)}` : "";
    const result = await execute(() => api<Plan>(`/plans?replan=${replan}${suggestion}`,
      { method: "POST", body, headers: { "Idempotency-Key": key } }));
    if (result) { request.current = null; setSuggestionKey(""); }
    await refresh().catch(() => {});
  }

  async function toggle(id: string, done: boolean) {
    const result = await execute(() => api(`/tasks/${id}`, { method: "PATCH", body: JSON.stringify({ done }) }));
    if (result) await refresh();
  }

  return <>
    <Section title="Learning agent" text="Generate a plan using your goal, course sources and practice history." />
    {workspace.recommendation && <section className="card section-card">
      <Section title="Suggested replan" text="Review what changed before drafting an update." />
      <ul>{workspace.recommendation.reasons.map(reason => <li key={reason}>{reason}</li>)}</ul>
      <button className="button secondary" type="button" onClick={() => {
        const suggestion = workspace.recommendation;
        if (!suggestion) return;
        setSuggestionKey(suggestion.key); setGoal(suggestion.goal); setStart(suggestion.start);
        setDeadline(suggestion.needs_new_deadline ? "" : suggestion.deadline); setExam("");
        setMinutes(suggestion.minutes_per_day); setPriorities(suggestion.priorities.join(", "));
        setClarification(suggestion.needs_new_deadline ? "Enter a new deadline, then choose Replan from progress."
          : "Review the suggested inputs, then choose Replan from progress.");
      }}>Use suggested inputs</button>
    </section>}
    <section className="card section-card"><Section title="Set a study goal"
      text="The agent checks the schedule before presenting tasks for your review." />
      <form ref={form} onSubmit={event => { event.preventDefault(); void draft(false); }}>
        <label>Study goal<textarea value={goal} onChange={event => setGoal(event.target.value)} minLength={3} maxLength={1200}
          placeholder="Prepare for my course exam. I need extra practice on RAG and evaluation." required rows={2} /></label>
        <button type="button" className="text-button" disabled={busy || goal.trim().length < 3}
          onClick={() => void applyGoalConstraints()}>Extract dates and time with AI</button>
        {clarification && <Notice>{clarification}</Notice>}
        {intent?.conflicts.map(conflict => <Notice key={conflict} error>{conflict}</Notice>)}
        {!!intent && <details className="compact-details"><summary>Where the details came from</summary>
          {Object.entries(intent.fields).map(([key, field]) => <p key={key}>
            {key.replaceAll("_", " ")} · {field.value} · {field.source.replaceAll("_", " ")}
          {field.evidence && ` · “${field.evidence}”`}
          </p>)}
          {intent.priorities.map((item, index) => <p key={index}>
            {item.value} · {item.source === "explicit" ? "Stated in the goal" : "Model suggestion"}
          </p>)}
        </details>}
        <div className="fields-three"><label>Start date<input type="date" value={start} onChange={event => setStart(event.target.value)} required /></label>
          <label>Deadline<input type="date" value={deadline} min={start} onChange={event => setDeadline(event.target.value)} required /></label>
          <label>Minutes per day<input type="number" value={minutes} min={5} max={720} onChange={event => setMinutes(event.target.value ? Number(event.target.value) : "")} required /></label></div>
        <div className="fields-three"><label>Exam date<input type="date" value={exam} onChange={event => setExam(event.target.value)} /></label>
          <label>Time zone<input value={timezone} onChange={event => setTimezone(event.target.value)} placeholder="Use browser time zone" /></label>
          <label>Priorities<input value={priorities} onChange={event => setPriorities(event.target.value)} placeholder="Separate topics with commas" maxLength={610} /></label></div>
        <div className="plan-actions"><button type="submit" className="button primary" disabled={busy}><Sparkles size={17} /> Draft study plan</button>
          {!!workspace.tasks.length && <button className="button secondary" type="button" disabled={busy || goal.trim().length < 3}
            onClick={() => void draft(true)}><RotateCcw size={16} /> Replan from progress</button>}</div>
      </form>
    </section>
    {!!workspace.agent_runs.length && <section className="card section-card"><Section title="Planning runs" />
      {workspace.agent_runs.slice(0, 5).map(run => <details key={run.id} className="compact-details">
        <summary>{run.status.replaceAll("_", " ")} · {run.id}</summary>
        {run.events.map((event, index) => <p key={index}>{event.status.replaceAll("_", " ")} · {new Date(event.at).toLocaleString()}
          {event.attempt_id && ` · Attempt ${event.attempt_id}`}</p>)}
      </details>)}
      {workspace.agent_runs.filter(run => ["queued", "running", "resuming", "failed", "deciding"].includes(run.status))
        .map(run => <button key={run.id} type="button" className="button secondary small" disabled={busy}
          onClick={() => void execute(async () => {
            await api(`/plan-runs/${run.id}/resume`, { method: "POST" });
            await refresh();
          })}>{run.status === "deciding" ? "Resume saved decision" : "Resume planning"} · {run.id.slice(0, 8)}</button>)}
    </section>}
    {workspace.plans.filter(plan => plan.status === "pending" &&
      !workspace.agent_runs.some(run => run.id === plan.id && run.status === "deciding"))
      .map(plan => <ReviewPlan key={plan.id} plan={plan} {...props} />)}
    <section className="card section-card"><Section title="Saved tasks" text="Mark tasks complete to inform your next plan." />
      {workspace.tasks.length ? <div className="task-list">{workspace.tasks.map(task => <label className="task-row" key={task.id}>
        <input type="checkbox" checked={!!task.done} disabled={busy} onChange={event => void toggle(task.id, event.target.checked)} />
        <span className={task.done ? "task-done" : ""}><strong>{task.title}</strong><small>{task.topic} · {task.day}</small></span>
        <span className="task-minutes"><Clock3 size={14} /> {task.minutes} min</span>
      </label>)}</div> : <Empty title="No approved tasks">Review and approve a draft to add items to your schedule.</Empty>}
      {workspace.plans.some(plan => plan.status !== "pending") && <details className="plan-history"><summary>Plan decisions</summary>
        {workspace.plans.filter(plan => plan.status !== "pending").map(plan => <p key={plan.id}><strong>{plan.status}</strong> · {plan.payload.goal}</p>)}</details>}
    </section>
  </>;
}

export function Progress({ workspace, api, execute, refresh, busy, openSource }: Shared) {
  const [profile, setProfile] = useState<Profile>(workspace.profile);
  const [topics, setTopics] = useState((workspace.profile.weak_topics ?? []).join(", "));
  const [topic, setTopic] = useState("");
  const [quiz, setQuiz] = useState<Quiz | null>(null);
  const [result, setResult] = useState<QuizResult | null>(null);
  const [saved, setSaved] = useState(false);
  const [memoryScope, setMemoryScope] = useState("learning");

  async function saveProfile() {
    const values = { ...profile, weak_topics: topics.split(",").map(item => item.trim()).filter(Boolean) };
    const response = await execute(() => api<Profile>("/profile", { method: "PUT", body: JSON.stringify(values) }));
    if (response) { setSaved(true); await refresh(); }
  }

  async function startQuiz() {
    const response = await execute(() => api<Quiz>("/quizzes", { method: "POST", body: JSON.stringify({ topic }) }));
    if (response) { setQuiz(response); setResult(null); }
  }

  async function clearMemory() {
    const consequences: Record<string, string> = {
      learning: "Clear this course's profile, conversation, practice records, planning checkpoints and pending drafts? Approved tasks and source files stay.",
      profile: "Clear the profile and planning copies of it, including pending drafts and checkpoints? Approved tasks stay.",
      conversation: "Clear this course's conversation and associated traces?",
      practice: "Clear this course's quiz history, mastery and review schedule, plus pending drafts and planning checkpoints that may contain them?",
      planning: "Delete this course's approved tasks, plan history, planning runs and checkpoints?",
    };
    if (!window.confirm(consequences[memoryScope])) return;
    await execute(async () => {
      await api(`/memory?scope=${memoryScope}`, { method: "DELETE" });
      if (memoryScope === "learning" || memoryScope === "profile") {
        setProfile({}); setTopics(""); setSaved(false);
      }
      if (memoryScope === "learning" || memoryScope === "practice") {
        setQuiz(null); setResult(null);
      }
      await refresh();
    });
  }

  async function grade(choice: string) {
    if (!quiz) return;
    const response = await execute(() => api<QuizResult>(`/quizzes/${quiz.id}/answer`, {
      method: "POST", body: JSON.stringify({ choice }),
    }));
    if (response) { setResult(response); await refresh(); }
  }

  return <>
    <Section title="Practice & progress" text="Use source-backed quizzes to measure your understanding and update your study priorities." />
    <div className="split"><section className="card section-card"><Section title="Practice a topic" />
      <form className="inline-form" onSubmit={event => { event.preventDefault(); void startQuiz(); }}>
        <label>Topic<input value={topic} onChange={event => setTopic(event.target.value)} placeholder="e.g. Hybrid search" required minLength={2} maxLength={120} /></label>
        <button className="button primary" disabled={busy} type="submit"><Sparkles size={16} /> Generate question</button>
      </form>
      {quiz?.available ? <div className="quiz"><p>{quiz.question}</p>
        <div className="quiz-options">{quiz.options.map(option => <button className="button secondary" type="button"
          key={option} disabled={busy || !!result} onClick={() => void grade(option)}>{option}</button>)}</div>
        {result && <><Notice>{result.correct ? "Correct." : `The correct answer is ${result.answer}.`}</Notice>
          <SourceChips citations={[result.citation]} open={openSource} /></>}
      </div> : quiz && <Notice>There’s not enough relevant course text for a practice question on that topic.</Notice>}
    </section><section className="card section-card"><Section title="Measured mastery" text="Practice accuracy by topic." />
      {workspace.mastery.length ? <div className="mastery-list">{workspace.mastery.map(row =>
        <div key={row.topic}><div><strong>{row.topic}</strong><span>{row.correct}/{row.attempts} correct</span></div>
          <progress aria-label={row.topic} value={row.accuracy ?? 0} max={1} /></div>)}</div>
        : <Empty title="No practice results yet">Complete a quiz to start measuring topic mastery.</Empty>}
    </section></div>
    <div className="split"><section className="card section-card">
      <Section title="Review schedule" text="Correct streaks extend the time between practice sessions." />
      {workspace.practice.schedule.length ? <div className="document-list">
        {workspace.practice.schedule.map(item => <div className="document-row" key={item.topic}>
          <IconBox color="blue"><CalendarDays size={17} /></IconBox>
          <div><strong>{item.topic}</strong><span>Review {item.due} · {item.interval_days} day interval</span></div>
          <button type="button" className="text-button" onClick={() => setTopic(item.topic)}>Use topic</button>
        </div>)}</div> : <p className="muted">Practice a topic to start its review schedule.</p>}
    </section><section className="card section-card">
      <Section title="Mistake review" text="Revisit previous responses and their source passages." />
      {workspace.practice.reviews.some(item => !item.correct) ? <div className="case-list">
        {workspace.practice.reviews.filter(item => !item.correct).map(item => <div key={item.id} className="case-row">
          <strong>{item.question}</strong><small>Selected: {item.selected} · Correct: {item.expected}</small>
          <SourceChips citations={[item.citation]} open={openSource} />
        </div>)}</div> : <p className="muted">Incorrect practice answers appear here when you have them.</p>}
    </section></div>
    <section className="card section-card"><Section title="Learner profile" text="These preferences, goals, and weak topics carry over to future plans." />
      <form onSubmit={event => { event.preventDefault(); void saveProfile(); }} className="profile-form">
        <label>Learning goal<input value={profile.goal ?? ""} onChange={event => setProfile({ ...profile, goal: event.target.value })} maxLength={700} /></label>
        <label>Study preferences<textarea value={profile.preference ?? ""} onChange={event => setProfile({ ...profile, preference: event.target.value })} maxLength={500} rows={2} /></label>
        <label>Topics to revisit<input value={topics} onChange={event => setTopics(event.target.value)} placeholder="Separate topics with a comma" /></label>
        <div className="fields-three">
          <label>Available minutes per day<input type="number" min={5} max={720} value={profile.minutes_per_day ?? ""}
            onChange={event => setProfile({ ...profile, minutes_per_day: event.target.value ? Number(event.target.value) : undefined })} /></label>
          <label>Exam date<input type="date" value={profile.exam_date ?? ""}
            onChange={event => setProfile({ ...profile, exam_date: event.target.value || undefined })} /></label>
        </div>
        <div className="plan-actions"><button type="submit" className="button primary" disabled={busy}>Save profile</button>
          {saved && <span className="muted" role="status">Profile saved.</span>}</div>
      </form>
    </section>
    <section className="card section-card"><Section title="Memory controls"
      text="Choose which records to remove from this course. Source files are retained." />
      <div className="plan-actions"><label>Memory to clear<select value={memoryScope} onChange={event => setMemoryScope(event.target.value)}>
        <option value="learning">Profile, conversation and practice</option>
        <option value="profile">Learner profile</option>
        <option value="conversation">Conversation</option>
        <option value="practice">Practice and mastery</option>
        <option value="planning">Plan history and approved tasks</option>
      </select></label>
      <button type="button" className="button secondary" disabled={busy}
        onClick={() => void clearMemory()}>Clear selected memory</button></div>
    </section>
  </>;
}
