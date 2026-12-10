import { useEffect, useRef } from "react";
import type { FormEvent, ReactNode } from "react";
import Link from "next/link";
import { ArrowDownToLine, ArrowUpRight, BookOpen, CircleAlert, FileText, LoaderCircle, Sparkles, X } from "lucide-react";
import type { Citation, Health, SourceDetail, Strategy } from "./types";

export const STRATEGY_NAMES: Record<Strategy, string> = {
  tfidf: "V1 TF-IDF", dense: "Dense retrieval", hybrid: "Hybrid (RRF)", hybrid_rerank: "Hybrid + reranking",
};

export function IconBox({ children, color = "purple" }: { children: ReactNode; color?: string }) {
  return <span className={`icon-box ${color}`}>{children}</span>;
}

export function Notice({ error, children }: { error?: boolean; children: ReactNode }) {
  return <div className={`notice ${error ? "error" : ""}`} role={error ? "alert" : "status"}>
    {error && <CircleAlert size={17} />}{children}
  </div>;
}

export function Empty({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) {
  return <div className="empty"><IconBox><BookOpen size={22} /></IconBox>
    <h3>{title}</h3><p>{children}</p>{action}</div>;
}

export function Section({ title, text, action }: { title: string; text?: string; action?: ReactNode }) {
  return <div className="section-heading"><div><h2>{title}</h2>{text && <p>{text}</p>}</div>{action}</div>;
}

export function Brand() {
  return <div className="brand"><span className="brand-mark"><BookOpen size={21} strokeWidth={2.2} /></span>
    <div><strong>StudyPilot</strong><span>Agentic Learning Workspace</span></div></div>;
}

export function SourceChips({ citations, open }: { citations: Citation[]; open: (source: Citation) => void }) {
  return <div className="source-list">{citations.map((source, index) =>
    <button type="button" className="source-chip" key={source.id} onClick={() => open(source)}>
      <span>{source.number ?? index + 1}</span><FileText size={14} />
      <span className="source-name">{source.document}</span><ArrowUpRight size={13} />
    </button>
  )}</div>;
}

export function SourceDialog({ source, courseId, selected, close }: {
  source: SourceDetail | null; courseId: string; selected: string | null; close: () => void;
}) {
  const closeButton = useRef<HTMLButtonElement>(null);
  const highlighted = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!source) return;
    const previousFocus = document.activeElement;
    closeButton.current?.focus();
    highlighted.current?.scrollIntoView({ block: "nearest" });
    return () => { if (previousFocus instanceof HTMLElement) previousFocus.focus(); };
  }, [source, selected]);
  if (!source) return null;
  return <div className="modal-backdrop" onClick={close}>
    <section className="modal source-modal" role="dialog" aria-modal="true" aria-label={source.name}
      onClick={event => event.stopPropagation()}>
      <div className="modal-header"><div><p className="muted">Source document</p><h2>{source.name}</h2></div>
        <button type="button" ref={closeButton} className="icon-button" onClick={close} aria-label="Close source"><X size={20} /></button>
      </div>
      <a className="button secondary small" href={`/api/courses/${courseId}/documents/${source.id}/original`}>
        <ArrowDownToLine size={15} />Download original
      </a>
      {selected && !source.passages.some(passage => passage.id === selected) &&
        <p className="muted" role="status">This cited passage changed during reindexing. Review the original document below.</p>}
      <div className="passages">
        {source.passages.map(passage => <article key={passage.id} ref={selected === passage.id ? highlighted : null}
          className={selected === passage.id ? "highlight" : ""}>
          <b>{passage.location} · Passage {passage.position}</b><p>{passage.text}</p>
        </article>)}
      </div>
    </section>
  </div>;
}

export function Hero({ title, subtitle, children }: { title: string; subtitle: string; children?: ReactNode }) {
  return <section className="hero"><div className="hero-content"><h1>{title}</h1><p>{subtitle}</p>{children}</div>
    <span className="hero-ring one" aria-hidden="true" /><span className="hero-ring two" aria-hidden="true" />
    <span className="hero-ring three" aria-hidden="true" /><div className="hero-symbol" aria-hidden="true"><Sparkles size={47} strokeWidth={1.5} /></div>
  </section>;
}

export function AuthScreen({ busy, error, health, mode, setMode, demo, submit }: {
  busy: boolean; error: string; health: Health | null; mode: "welcome" | "login" | "signup";
  setMode: (mode: "welcome" | "login" | "signup") => void;
  demo: () => void; submit: (event: FormEvent<HTMLFormElement>) => void;
}) {
  return <main className="auth-wrap"><div className="auth-top"><Brand />
    <Link className="text-button" href="/showcase">Technical showcase <ArrowUpRight size={15} /></Link></div>
    <div className="auth-grid"><div>
      <Hero title="Your course notes. Ready to study."
        subtitle="Build a course knowledge base, get answers with sources, and turn what you learn into a study plan.">
        <button type="button" className="button light" onClick={demo} disabled={busy}>
          {busy ? <LoaderCircle size={18} className="spin" /> : <Sparkles size={18} />} Try the demo
        </button>
      </Hero>
      <div className="auth-features">
        <span><FileText size={17} /> Source-backed answers</span><span><BookOpen size={17} /> Course workspaces</span>
        <span><Sparkles size={17} /> Adaptive study plans</span>
      </div>
    </div><section className="card auth-card">
      <Section title={mode === "signup" ? "Create an account" : "Sign in"}
        text="Save your course sources, study plans, and progress." />
      <form onSubmit={submit}>
        <label>Email<input name="email" type="email" required autoComplete="email" placeholder="you@example.com" /></label>
        <label>Password<input name="password" type="password" minLength={8} maxLength={128} required
          autoComplete={mode === "signup" ? "new-password" : "current-password"} placeholder="At least 8 characters" /></label>
        <button type="submit" className="button primary" disabled={busy}>{mode === "signup" ? "Create account" : "Sign in"}</button>
      </form>
      {error && <Notice error>{error}</Notice>}
      <button type="button" className="text-button" onClick={() => setMode(mode === "signup" ? "login" : "signup")}>
        {mode === "signup" ? "Already have an account? Sign in" : "New to StudyPilot? Create an account"}
      </button>
      {health?.supabase_auth && <p className="muted">Authentication provided by Supabase.</p>}
    </section></div>
  </main>;
}
