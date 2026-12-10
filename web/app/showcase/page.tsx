import Link from "next/link";
import { BookOpen, ClipboardCheck, Database, GitBranch, Search } from "lucide-react";
import report from "./report.json";
import evidence from "./release-evidence.json";

const labels: Record<string, string> = {
  tfidf: "V1 TF-IDF", dense: "Dense retrieval", hybrid: "Hybrid (RRF)", hybrid_rerank: "Hybrid + reranking",
};

const layers = [
  { name: "Evidence", icon: BookOpen, detail: "Course sources carry stable passage references back to their file and location." },
  { name: "Retrieval", icon: Search, detail: "Keyword and vector searches can be combined with reciprocal rank fusion and evaluated independently." },
  { name: "Learning agent", icon: GitBranch, detail: "LangGraph pauses for approval. A reviewed plan can resume from a persisted checkpoint." },
  { name: "Isolation", icon: Database, detail: "PostgreSQL row-level policies check course ownership. Separate workers claim indexing and benchmark jobs." },
];
const repository = "https://github.com/camillelym77-lab/ai-study-workspace/blob/feat/agentic-learning-workspace-v2";
const percent = (score: number) => `${(score * 100).toFixed(0)}%`;

export default function Showcase() {
  return <main className="auth-wrap">
    <div className="auth-top"><Link href="/" className="button secondary">Back to StudyPilot</Link></div>
    <section className="hero">
      <div className="hero-content"><p>StudyPilot</p><h1>Technical showcase</h1>
        <p>Inspect the retrieval experiment and see where evidence, approval, and isolation enter the learning workflow.</p>
        <Link className="button light" href="/">Open the learning workspace</Link>
      </div>
    </section>
    <section className="card section-card">
      <div className="section-heading"><div><h2>From V1 to V2</h2>
        <p>V1 ranks original passages with TF-IDF. V2 adds bilingual indexing, provider embeddings, hybrid ranking, cited generation and a checkpointed learning workflow.</p></div></div>
      <div className="architecture-grid">
        <div><span className="icon-box"><Search size={19} /></span><div><strong>RAG pipeline</strong>
          <span>TXT, Office, PDF or OCR → page-aware passages → lexical and dense retrieval → reranking → cited answer → evidence review.</span></div></div>
        <div><span className="icon-box"><GitBranch size={19} /></span><div><strong>Agent workflow</strong>
          <span>Goal and constraints → tool calls → persistent draft → human approval → tasks → practice evidence → suggested replan.</span></div></div>
        <div><span className="icon-box"><BookOpen size={19} /></span><div><strong>Personalized practice</strong>
          <span>Observed attempts feed mastery and review dates. Replanning uses these signals and preserves completed work.</span></div></div>
      </div>
    </section>
    <section className="card section-card">
      <div className="section-heading"><h2>System architecture</h2></div>
      <div className="architecture-grid">{layers.map(({ name, icon: Icon, detail }) =>
        <div key={name}><span className="icon-box"><Icon size={19} /></span><div><strong>{name}</strong><span>{detail}</span></div></div>)}</div>
    </section>
    <section className="card section-card">
      <div className="section-heading"><div><h2>Measured retrieval comparison</h2>
        <p>Historical benchmark · {report.questions} reference-labeled questions · local retrieval · version {report.provenance.code_commit.slice(0, 7)}</p></div>
        <span className="icon-box"><ClipboardCheck size={19} /></span>
      </div>
      <div className="table-wrap"><table><thead><tr><th>Strategy</th><th>Recall@5</th><th>Precision@5</th><th>MRR@5</th><th>nDCG@5</th></tr></thead>
        <tbody>{report.retrieval.map(({ strategy, metrics }) => <tr key={strategy}><th>{labels[strategy]}</th>
          <td>{(100 * metrics.recall_at_5).toFixed(1)}%</td><td>{(100 * metrics.precision_at_5).toFixed(1)}%</td>
          <td>{metrics.mrr.toFixed(3)}</td><td>{metrics.ndcg_at_5.toFixed(3)}</td></tr>)}</tbody></table></div>
      <p className="muted">Run {report.run_id}. Scores use document-level labels. This run used no hosted model.</p>
      <p className="muted">Open the workspace to run the comparison or inspect its case-level results and your own execution traces.</p>
    </section>
    <section className="card section-card">
      <div className="section-heading"><div><h2>Frozen bilingual validation</h2>
        <p>Recorded local Qwen and Nomic runs · {evidence.dataset} · {evidence.commit.slice(0, 7)}</p></div></div>
      <div className="table-wrap"><table><thead><tr><th>Strategy</th><th>MRR@5 before → after</th><th>Terms matched</th>
        <th>Correct refusal</th><th>False refusal</th><th>Mean latency</th></tr></thead><tbody>
        {evidence.validation.map(row => <tr key={row.strategy}><th>{labels[row.strategy]}</th>
          <td>{row.before.mrr.toFixed(2)} → {row.after.mrr.toFixed(2)}</td><td>{percent(row.after.reference_term_match)}</td>
          <td>{percent(row.after.correct_refusal)}</td><td>{percent(row.after.false_refusal)}</td>
          <td>{Math.round(row.after.latency_ms)} ms</td></tr>)}
      </tbody></table></div>
      <p className="muted">{evidence.grade} These were recorded runs. Live runs are available inside the Evaluation Lab.</p>
      <a href={`${repository}/docs/rag-case-study.md`}>Read the evaluation case study</a>
    </section>
    <section className="card section-card">
      <div className="section-heading"><div><h2>Recorded Agent recovery</h2>
        <p>Local process interruption and automatic recovery · run {evidence.recovery.run}</p></div></div>
      <ol>{evidence.recovery.events.map((state, index) => <li key={index}>{state.replaceAll("_", " ")}</li>)}</ol>
      <p>{evidence.recovery.retrievalSteps} persisted retrieval execution · {evidence.recovery.savedTasks} tasks saved
        {" · "}{evidence.recovery.tokens.input} input tokens · {evidence.recovery.tokens.output} output tokens</p>
      <p>In a separate feedback run, approval replaced {evidence.adaptive.replaced} unfinished tasks and preserved completed work.</p>
      <a href={`${repository}/evaluation/agent-auto-recovery.json`}>Inspect the recorded recovery evidence</a>
    </section>
  </main>;
}
