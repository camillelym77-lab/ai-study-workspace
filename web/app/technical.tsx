"use client";

import { useEffect, useState } from "react";
import { Activity, ChartNoAxesCombined, CheckCircle2, CircleDashed, Code2, Database, FlaskConical,
  GitBranch, Layers3, Pointer, RefreshCw, ShieldCheck } from "lucide-react";
import { Empty, IconBox, Notice, Section, STRATEGY_NAMES } from "./components";
import type { Action, Api, Navigate } from "./learning";
import type { Benchmark, BenchmarkCase, Health, HumanGrade, Session, Strategy, Trace } from "./types";

type BenchmarkJob = { id: string; status: "running" | "failed" | "complete"; detail?: string; benchmark_id?: string };
type Feedback = { count: number; average: number | null; recent: { rating: number; note: string; created: string }[] };

function percent(value: number | null) {
  return value === null ? "—" : `${Math.round(value * 100)}%`;
}

function dateText(iso?: string) {
  return iso ? new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "Just now";
}

function CaseGrade({ grade, save, busy }: {
  grade: HumanGrade | undefined; save: (input: { correctness: boolean; groundedness: boolean; citations: boolean; note: string }) => Promise<void>;
  busy: boolean;
}) {
  const [correctness, setCorrectness] = useState(!!grade?.correctness);
  const [groundedness, setGroundedness] = useState(!!grade?.groundedness);
  const [citations, setCitations] = useState(!!grade?.citations);
  const [note, setNote] = useState(grade?.note ?? "");
  return <details className="compact-details">
    <summary>{grade ? "Edit human review" : "Grade this answer"}</summary>
    <form onSubmit={event => { event.preventDefault(); void save({ correctness, groundedness, citations, note }); }}>
      <div className="plan-actions">
        <label className="check-label"><input type="checkbox" checked={correctness}
          onChange={event => setCorrectness(event.target.checked)} /> Correct answer</label>
        <label className="check-label"><input type="checkbox" checked={groundedness}
          onChange={event => setGroundedness(event.target.checked)} /> Grounded in sources</label>
        <label className="check-label"><input type="checkbox" checked={citations}
          onChange={event => setCitations(event.target.checked)} /> Accurate citations</label>
      </div>
      <label>Reviewer note<input value={note} maxLength={1000} onChange={event => setNote(event.target.value)}
        placeholder="Optional reason for the grade" /></label>
      <button type="submit" className="button secondary small" disabled={busy}>Save review</button>
    </form>
  </details>;
}

export function Evaluation({ api, execute, busy, health, session, navigate }: {
  api: Api; execute: Action; busy: boolean; health: Health | null; session: Session; navigate: Navigate;
}) {
  const [reports, setReports] = useState<Benchmark[]>([]);
  const [current, setCurrent] = useState<Benchmark | null>(null);
  const [comparison, setComparison] = useState("");
  const [caseStrategy, setCaseStrategy] = useState<Strategy | "all">("all");
  const [casesText, setCasesText] = useState("");
  const [provider, setProvider] = useState(false);
  const [job, setJob] = useState<BenchmarkJob | null>(null);
  const [feedback, setFeedback] = useState<Feedback | null>(null);
  const [rating, setRating] = useState(5);
  const [note, setNote] = useState("");
  const [recorded, setRecorded] = useState(false);
  const [loadError, setLoadError] = useState("");

  useEffect(() => {
    let active = true;
    Promise.all([api<Benchmark[]>("/benchmarks"), api<Feedback>("/feedback"), api<BenchmarkJob[]>("/benchmark-jobs")])
      .then(([benchmarks, summary, jobs]) => {
        if (active) {
          setReports(benchmarks); setCurrent(benchmarks[0] ?? null); setFeedback(summary);
          setJob(jobs[0]?.status === "running" || jobs[0]?.status === "failed" ? jobs[0] : null);
        }
      }).catch(error => { if (active) setLoadError(error.message); });
    return () => { active = false; };
  }, [api]);

  useEffect(() => {
    if (job?.status !== "running") return;
    let active = true;
    const timer = window.setInterval(async () => {
      try {
        const [latest] = await api<BenchmarkJob[]>("/benchmark-jobs");
        if (!active || !latest || latest.status === "running") return;
        if (latest.status === "complete") {
          const reports = await api<Benchmark[]>("/benchmarks");
          if (!active) return;
          setReports(reports);
          setCurrent(reports.find(report => report.id === latest.benchmark_id) ?? reports[0] ?? null);
        }
        setJob(latest.status === "complete" ? null : latest);
      } catch (error) {
        if (active) setLoadError(error instanceof Error ? error.message : "Could not check the provider run");
      }
    }, 2000);
    return () => { active = false; window.clearInterval(timer); };
  }, [api, job]);

  async function run() {
    const result = await execute(async () => {
      let cases: BenchmarkCase[] = [];
      if (casesText.trim()) {
        const parsed: unknown = JSON.parse(casesText);
        if (!Array.isArray(parsed) || !parsed.length) throw new Error("Paste a nonempty JSON array of labeled cases.");
        cases = parsed as BenchmarkCase[];
      }
      return api<Benchmark | BenchmarkJob>("/benchmarks", { method: "POST", body: JSON.stringify({ cases, use_provider: provider }) });
    });
    if (result && "status" in result) { setJob(result); setLoadError(""); }
    else if (result) { setCurrent(result); setReports(list => [result, ...list].slice(0, 10)); }
  }

  async function gradeCase(strategy: Strategy, caseIndex: number, review: {
    correctness: boolean; groundedness: boolean; citations: boolean; note: string;
  }) {
    if (!current) return;
    const saved = await execute(() => api<HumanGrade>(`/benchmarks/${current.id}/grades/${strategy}/${caseIndex}`, {
      method: "PUT", body: JSON.stringify(review),
    }));
    if (!saved) return;
    const updated = { ...current,
      grades: [...(current.grades ?? []).filter(grade => grade.strategy !== strategy || grade.case_index !== caseIndex), saved] };
    setCurrent(updated);
    setReports(list => list.map(report => report.id === current.id ? updated : report));
  }

  async function saveFeedback() {
    const response = await execute(async () => {
      await api("/feedback", { method: "POST", body: JSON.stringify({ rating, note }) });
      return api<Feedback>("/feedback");
    });
    if (response) { setFeedback(response); setNote(""); setRecorded(true); }
  }

  return <>
    <Section title="Evaluation lab" text="Measure retrieval and answer quality across strategies on the same labeled cases."
      action={<button className="button secondary small" onClick={() => navigate("traces")}><Activity size={16} /> Execution traces</button>} />
    {loadError && <Notice error>{loadError}</Notice>}
    <section className="card section-card"><Section title="Run a benchmark"
      text="Use the 30 labeled cases shipped with the demo course, or supply labels for your own documents." />
      <details className="compact-details"><summary>Use a custom dataset</summary>
        <label>Labeled cases (JSON)<textarea value={casesText} onChange={event => setCasesText(event.target.value)}
          placeholder={'[{"question":"What is a context window?","documents":["Language Models.txt"],"answer_terms":["tokens"]}]'}
          rows={4} /></label>
      </details>
      <div className="plan-actions"><button className="button primary" type="button" onClick={() => void run()} disabled={busy || job?.status === "running"}>
        <FlaskConical size={17} /> Run benchmark</button>
        {health?.model_configured && !session.demo && <label className="check-label">
          <input type="checkbox" checked={provider} onChange={event => setProvider(event.target.checked)} /> Include model provider</label>}</div>
      {job?.status === "running" && <Notice>Provider benchmark running. Results will appear here when it finishes.</Notice>}
      {job?.status === "failed" && <Notice error>{job.detail ?? "The provider benchmark failed."}</Notice>}
    </section>
    {current ? <>
      <section className="card section-card">
        <Section title="Retrieval comparison" text={`${current.payload.questions} labeled questions · ${current.payload.provider_enabled ?
          (current.payload.environment === "production" ? "Production provider run" :
            current.payload.environment === "protected_preview" ? "Protected preview provider run" : "Local provider run") : "Local run"}`}
          action={<label className="inline-label">Run<select value={current.id} onChange={event =>
            setCurrent(reports.find(report => report.id === event.target.value) ?? null)}>
            {reports.map(report => <option value={report.id} key={report.id}>{dateText(report.created)}</option>)}</select></label>} />
        <div className="benchmark-bars">{current.payload.reports.map((report, index) => <div key={report.strategy}>
          <div><strong>{STRATEGY_NAMES[report.strategy]}</strong><span>Recall@5 {percent(report.metrics.recall_at_5)}</span></div>
          <progress aria-label={`${STRATEGY_NAMES[report.strategy]} Recall at 5`} className={`meter-${index}`} value={report.metrics.recall_at_5 ?? 0} max={1} />
        </div>)}</div>
        <div className="table-wrap"><table><thead><tr>
          <th>Strategy</th><th>Precision@5</th><th>MRR</th><th>nDCG@5</th><th>Citation labels</th><th>Term coverage</th><th>Answerable / refusal</th><th>Average time</th><th>Tokens / cost</th>
        </tr></thead><tbody>{current.payload.reports.map(({ strategy, engine, metrics }) =>
          <tr key={strategy}><th>{STRATEGY_NAMES[strategy]}<small>{engine}</small></th><td>{percent(metrics.precision_at_5)}</td>
            <td>{metrics.mrr?.toFixed(2) ?? "—"}</td><td>{metrics.ndcg_at_5?.toFixed(2) ?? "—"}</td><td>{percent(metrics.citation_label_precision)}</td>
            <td>{percent(metrics.reference_term_coverage)}</td><td>{percent(metrics.answerability_accuracy)} / {percent(metrics.refusal_accuracy)}</td>
            <td>{metrics.average_ms} ms</td><td>{metrics.tokens.input + metrics.tokens.output + (metrics.tokens.embedding ?? 0)} / {metrics.estimated_cost_usd === null
              ? "Unknown" : `Est. $${metrics.estimated_cost_usd.toFixed(5)}`}</td></tr>)}</tbody></table></div>
        {reports.some(report => report.id !== current.id) && <label>Compare saved run
          <select value={comparison} onChange={event => setComparison(event.target.value)}>
            <option value="">Choose another run</option>
            {reports.filter(report => report.id !== current.id).map(report =>
              <option key={report.id} value={report.id}>{dateText(report.created)} · {report.id.slice(0, 8)}</option>)}
          </select></label>}
        {reports.filter(report => report.id === comparison && report.id !== current.id).map(previous =>
          <div key={previous.id} className="case-row">
            {!current.payload.provenance?.dataset_sha256 ||
              current.payload.provenance.dataset_sha256 !== previous.payload.provenance?.dataset_sha256 ||
              current.payload.provenance.corpus_sha256 !== previous.payload.provenance?.corpus_sha256
              ? <p>These runs use different or unrecorded datasets or corpora. Inspect the results independently.</p>
              : current.payload.reports.map(row => {
                const prior = previous.payload.reports.find(item => item.strategy === row.strategy);
                return prior && <p key={row.strategy}>{STRATEGY_NAMES[row.strategy]} · Recall@5 {percent(prior.metrics.recall_at_5)} → {percent(row.metrics.recall_at_5)}
                  {" · "}Average {prior.metrics.average_ms} → {row.metrics.average_ms} ms</p>;
              })}
          </div>)}
        <button className="button secondary small" type="button" onClick={() => {
          void execute(async () => {
            const report = await api(`/benchmarks/${current.id}/export`);
            const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: "application/json" }));
            const link = document.createElement("a");
            link.href = url;
            link.download = `studypilot-evaluation-${current.id}.json`;
            link.click();
            window.setTimeout(() => URL.revokeObjectURL(url), 1000);
          });
        }}>Export run JSON</button>
        <p className="muted">{current.payload.source_labels}</p>
        {!!current.grades?.length && <p className="human-summary">
          {current.grades.length} human reviews · Correctness {percent(current.grades.reduce((n, row) => n + row.correctness, 0) / current.grades.length)}
          {" · "}Groundedness {percent(current.grades.reduce((n, row) => n + row.groundedness, 0) / current.grades.length)}
          {" · "}Citation accuracy {percent(current.grades.reduce((n, row) => n + row.citations, 0) / current.grades.length)}
        </p>}
        <label>Inspect cases<select value={caseStrategy} onChange={event => setCaseStrategy(event.target.value as Strategy | "all")}>
          <option value="all">All strategies</option>
          {current.payload.reports.map(({ strategy }) => <option key={strategy} value={strategy}>{STRATEGY_NAMES[strategy]}</option>)}
        </select></label>
        {current.payload.reports.filter(row => caseStrategy === "all" || row.strategy === caseStrategy)
          .map(({ strategy, cases }) => <details key={strategy} className="compact-details">
          <summary>{STRATEGY_NAMES[strategy]} · case results</summary>
          <div className="case-list">{cases.map((item, index) => <div key={index} className="case-row">
            <strong>{item.question}</strong>
            <small>Expected: {item.expected.join(", ") || "No supporting source"} · Retrieved: {item.retrieved.join(", ") || "None"}</small>
            <small>Cited: {item.cited.join(", ") || "None"} · {item.ms} ms · {item.answerability_correct ? "Answerability matched" : "Answerability mismatch"}</small>
            {!!item.expected.some(label => !item.retrieved.includes(label)) && <small>Retrieval missed a reference source.</small>}
            {!!item.cited.some(label => !item.expected.includes(label)) && <small>A citation differs from the reference labels.</small>}
            {!item.answerability_correct && <small>{item.expected.length ? "False refusal" : "False acceptance"}</small>}
            <p className="preline">{item.answer}</p>
            <CaseGrade key={`${current.id}-${strategy}-${index}`} busy={busy}
              grade={current.grades?.find(grade => grade.strategy === strategy && grade.case_index === index)}
              save={review => gradeCase(strategy, index, review)} />
          </div>)}</div>
        </details>)}
      </section>
      <section className="card section-card"><Section title="Agent checks" text={`${percent(current.payload.agent.passing_rate)} passed · ${current.payload.agent.ms} ms`} />
        <div className="check-grid">{Object.entries(current.payload.agent.checks).map(([key, passed]) => <div key={key}>
          {passed ? <CheckCircle2 className="check-pass" size={18} /> : <CircleDashed size={18} />}<span>{key.replaceAll("_", " ")}</span>
        </div>)}</div>
      </section>
    </> : <section className="card"><Empty title="No benchmark runs yet">Run an evaluation to see scores and inspect individual cases.</Empty></section>}
    <section className="card section-card"><Section title="User feedback"
      text={feedback?.count ? `${feedback.count} responses · Average ${Number(feedback.average).toFixed(1)}/5` : "Collect a rating and optional comment about the workspace."} />
      <form onSubmit={event => { event.preventDefault(); void saveFeedback(); }}>
        <div className="feedback-fields"><label>Rating<select value={rating} onChange={event => setRating(Number(event.target.value))}>
          {[5, 4, 3, 2, 1].map(score => <option key={score} value={score}>{score}/5</option>)}</select></label>
          <label>Comment<input value={note} onChange={event => setNote(event.target.value)} maxLength={1200} placeholder="What helped or got in your way?" /></label></div>
        <div className="plan-actions"><button className="button secondary" type="submit" disabled={busy}>Save feedback</button>
          {recorded && <span role="status" className="muted">Feedback recorded.</span>}</div>
      </form>
      {!!feedback?.recent.length && <details className="compact-details"><summary>Recent feedback</summary>
        {feedback.recent.map((item, index) => <p key={index}><strong>{item.rating}/5</strong> · {item.note || "No comment"} · {dateText(item.created)}</p>)}
      </details>}
    </section>
  </>;
}

export function Observability({ api, execute, health }: { api: Api; execute: Action; health: Health | null }) {
  const [traces, setTraces] = useState<Trace[]>([]);
  const [active, setActive] = useState<string | null>(null);
  const [loadError, setLoadError] = useState("");

  useEffect(() => {
    let mounted = true;
    api<Trace[]>("/traces").then(data => {
      if (mounted) { setTraces(data); setActive(data[0]?.id ?? null); }
    }).catch(error => { if (mounted) setLoadError(error.message); });
    return () => { mounted = false; };
  }, [api]);

  async function reload() {
    const rows = await execute(() => api<Trace[]>("/traces"));
    if (rows) { setTraces(rows); setActive(rows[0]?.id ?? null); }
  }

  const trace = traces.find(row => row.id === active);
  return <>
    <Section title="Execution traces" text="Inspect recorded tools, inputs, outputs, durations and fallback states."
      action={<button className="button secondary small" type="button" onClick={() => void reload()}><RefreshCw size={16} /> Refresh</button>} />
    {loadError && <Notice error>{loadError}</Notice>}
    <section className="card section-card">
      {!trace ? <Empty title="No traces for this course">Ask a question, draft a plan, or run the evaluation lab to capture a trace.</Empty> :
        <><label>Run<select value={active ?? ""} onChange={event => setActive(event.target.value)}>
          {traces.map(row => <option key={row.id} value={row.id}>{row.kind} · {dateText(row.created)}</option>)}</select></label>
          <div className="trace-meta"><span>{trace.status.replaceAll("_", " ")}</span><b>{trace.payload.ms} ms</b>
            {trace.payload.run_id && <b>Run {trace.payload.run_id}</b>}
            <b>{trace.payload.tokens.input} input / {trace.payload.tokens.output} output / {trace.payload.tokens.embedding ?? 0} embedding tokens</b>
            <b>{trace.payload.estimated_cost_usd === null ? "Cost unknown" : `Estimated $${trace.payload.estimated_cost_usd}`}</b></div>
          <div className="trace-list">{trace.payload.steps.map((step, index) => <details key={index}>
            <summary><Activity size={15} /><strong>{step.name}</strong><span>{step.status.replaceAll("_", " ")} · {step.ms} ms</span></summary>
            {step.input !== null && <div><b>Input</b><pre>{JSON.stringify(step.input, null, 2)}</pre></div>}
            {step.output !== null && <div><b>Output</b><pre>{JSON.stringify(step.output, null, 2)}</pre></div>}
          </details>)}</div></>}
    </section>
    <section className="card section-card">
      <Section title="System architecture" text="The application services and data stores available to this workspace." />
      <div className="architecture-grid">
        {[
          { icon: Code2, title: "Web client", text: "Next.js · TypeScript · Tailwind tooling" },
          { icon: ShieldCheck, title: "Application API", text: `FastAPI · ${health?.supabase_auth ? "Supabase Auth" : "Local account sessions"}` },
          { icon: Layers3, title: "Retrieval engine", text: "TF-IDF baseline · dense vectors · hybrid reranking · citations" },
          { icon: GitBranch, title: "Agent workflow", text: "LangGraph · course tools · constraint checks · approval" },
          { icon: Database, title: "Data & storage", text: `${health?.database ?? "Unknown"} · ${health?.storage ?? "unknown"} original files` },
          { icon: ChartNoAxesCombined, title: "Evaluation", text: "Reference labels · metrics · independent review · traces" },
        ].map(({ icon: Icon, title, text }) => <div key={title}><IconBox><Icon size={18} /></IconBox><div><strong>{title}</strong><span>{text}</span></div></div>)}
      </div>
    </section>
  </>;
}
