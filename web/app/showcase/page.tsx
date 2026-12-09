import Link from "next/link";
import { BookOpen, ClipboardCheck, Database, GitBranch, Search } from "lucide-react";
import report from "./report.json";

const labels: Record<string, string> = {
  tfidf: "V1 TF-IDF", dense: "Dense retrieval", hybrid: "Hybrid (RRF)", hybrid_rerank: "Hybrid + reranking",
};

const layers = [
  { name: "Evidence", icon: BookOpen, detail: "Course sources carry stable passage references back to their file and location." },
  { name: "Retrieval", icon: Search, detail: "Keyword and vector searches can be combined with reciprocal rank fusion and evaluated independently." },
  { name: "Learning agent", icon: GitBranch, detail: "LangGraph pauses for approval. A reviewed plan can resume from a persisted checkpoint." },
  { name: "Isolation", icon: Database, detail: "PostgreSQL row-level policies check course ownership. Separate workers claim indexing and benchmark jobs." },
];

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
      <div className="section-heading"><h2>System architecture</h2></div>
      <div className="architecture-grid">{layers.map(({ name, icon: Icon, detail }) =>
        <div key={name}><span className="icon-box"><Icon size={19} /></span><div><strong>{name}</strong><span>{detail}</span></div></div>)}</div>
    </section>
    <section className="card section-card">
      <div className="section-heading"><div><h2>Measured retrieval comparison</h2>
        <p>{report.questions} labeled sample questions · local retrieval · version {report.provenance.code_commit.slice(0, 7)}</p></div>
        <span className="icon-box"><ClipboardCheck size={19} /></span>
      </div>
      <div className="table-wrap"><table><thead><tr><th>Strategy</th><th>Recall@5</th><th>Precision@5</th><th>MRR@5</th><th>nDCG@5</th></tr></thead>
        <tbody>{report.retrieval.map(({ strategy, metrics }) => <tr key={strategy}><th>{labels[strategy]}</th>
          <td>{(100 * metrics.recall_at_5).toFixed(1)}%</td><td>{(100 * metrics.precision_at_5).toFixed(1)}%</td>
          <td>{metrics.mrr.toFixed(3)}</td><td>{metrics.ndcg_at_5.toFixed(3)}</td></tr>)}</tbody></table></div>
      <p className="muted">Run {report.run_id}. Scores use document-level labels. This run used no hosted model.</p>
      <p className="muted">Open the workspace to run the comparison or inspect its case-level results and your own execution traces.</p>
    </section>
  </main>;
}
