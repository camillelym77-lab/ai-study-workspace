"use client";

import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Activity, ArrowRight, BookOpen, CalendarDays, ChevronDown, CircleHelp, FlaskConical,
  FolderOpen, GraduationCap, LayoutDashboard, LoaderCircle, LogOut, PanelLeft, Plus, Sparkles } from "lucide-react";
import { AuthScreen, Brand, Empty, Notice, SourceDialog } from "./components";
import { Chat, Library, Overview, Planner, Progress } from "./learning";
import { Evaluation, Observability } from "./technical";
import type { Citation, Course, Document, Health, Session, SourceDetail, Workspace } from "./types";

const NAV = [
  { key: "overview", name: "Overview", icon: LayoutDashboard },
  { key: "library", name: "Knowledge base", icon: FolderOpen },
  { key: "chat", name: "Ask workspace", icon: Sparkles },
  { key: "plan", name: "Learning agent", icon: CalendarDays },
  { key: "progress", name: "Practice & progress", icon: GraduationCap },
  { key: "evaluation", name: "Evaluation lab", icon: FlaskConical },
  { key: "traces", name: "Execution traces", icon: Activity },
] as const;
type View = typeof NAV[number]["key"];

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (typeof init?.body === "string") headers.set("Content-Type", "application/json");
  const response = await fetch(`/api${path}`, { ...init, headers, cache: "no-store" });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail: unknown = body?.detail;
    if (Array.isArray(detail)) throw new Error(detail.map(item => item.msg).join("; "));
    throw new Error(typeof detail === "string" ? detail : `Request failed (${response.status}).`);
  }
  return response.status === 204 ? undefined as T : response.json();
}

export default function Page() {
  const [session, setSession] = useState<Session | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [courses, setCourses] = useState<Course[]>([]);
  const [courseId, setCourseId] = useState("");
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [view, setView] = useState<View>("overview");
  const [authMode, setAuthMode] = useState<"welcome" | "login" | "signup">("welcome");
  const [source, setSource] = useState<SourceDetail | null>(null);
  const [passageId, setPassageId] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [showNavigation, setShowNavigation] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const refreshCourses = useCallback(async () => {
    const rows = await request<Course[]>("/courses");
    setCourses(rows);
    setCourseId(current => rows.some(item => item.id === current) ? current : rows[0]?.id ?? "");
  }, []);

  useEffect(() => {
    if (new URLSearchParams(window.location.search).get("auth") === "confirmed" && window.location.hash) {
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
    }
    const controller = new AbortController();
    request<Health>("/health", { signal: controller.signal }).then(setHealth).catch(() => {});
    request<Session>("/session", { signal: controller.signal })
      .then(async account => {
        setSession(account);
        await refreshCourses();
      }).catch(() => {}).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [refreshCourses]);

  const api = useCallback(<T,>(path: string, init?: RequestInit) =>
    request<T>(`/courses/${courseId}${path}`, init), [courseId]);

  const refresh = useCallback(async () => {
    if (courseId) setWorkspace(await api<Workspace>(""));
  }, [api, courseId]);

  useEffect(() => {
    const controller = new AbortController();
    if (courseId) {
      api<Workspace>("", { signal: controller.signal }).then(setWorkspace)
        .catch(err => { if (!controller.signal.aborted) setError(err.message); });
    }
    return () => controller.abort();
  }, [api, courseId]);

  useEffect(() => {
    if (!source) return;
    function escape(event: KeyboardEvent) {
      if (event.key === "Escape") setSource(null);
    }
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, [source]);

  const pendingRuns = workspace?.agent_runs.some(run =>
    ["queued", "running", "resuming", "deciding"].includes(run.status)
    || (run.status === "failed" && run.attempts < 5));
  useEffect(() => {
    if (!pendingRuns || !courseId || busy) return;
    const timer = window.setInterval(() => { void refresh().catch(() => {}); }, 3500);
    return () => window.clearInterval(timer);
  }, [pendingRuns, courseId, busy, refresh]);

  async function execute<T>(operation: () => Promise<T>) {
    setBusy(true);
    setError("");
    try {
      const result = await operation();
      if (session?.demo) void request<Session>("/session").then(setSession).catch(() => {});
      return result;
    } catch (err) {
      setError(err instanceof Error ? err.message : "The request could not be completed.");
      return undefined;
    } finally {
      setBusy(false);
    }
  }

  async function openDemo() {
    await execute(async () => {
      setSession(await request<Session>("/session/demo", { method: "POST" }));
      await refreshCourses();
    });
  }

  async function submitAccount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    await execute(async () => {
      const payload = await request<Session & { confirmation_required?: boolean }>(
        `/session/${authMode === "signup" ? "signup" : "login"}`,
        { method: "POST", body: JSON.stringify(Object.fromEntries(form)) },
      );
      if (payload.confirmation_required) {
        setAuthMode("login");
        setError("Check your email for the confirmation link, then sign in.");
        return;
      }
      setSession(payload);
      await refreshCourses();
    });
  }

  async function addCourse(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const name = String(new FormData(event.currentTarget).get("name") ?? "");
    await execute(async () => {
      const created = await request<Course>("/courses", { method: "POST", body: JSON.stringify({ name }) });
      await refreshCourses();
      setCourseId(created.id);
      setView("overview");
      setCreating(false);
    });
  }

  async function signOut() {
    await execute(async () => {
      await request("/session", { method: "DELETE" });
      setSession(null);
      setCourses([]);
      setWorkspace(null);
      setCourseId("");
      setView("overview");
      setAuthMode("welcome");
    });
  }

  function navigate(section: View) {
    setView(section);
    setError("");
    setShowNavigation(false);
    window.scrollTo({ top: 0, behavior: "instant" });
  }

  async function openDocument(id: string, passage: string | null = null) {
    setPassageId(passage);
    const detail = await execute(() => api<SourceDetail>(`/documents/${id}`));
    if (detail) setSource(detail);
  }

  const props = workspace && { workspace, api, execute, refresh, busy,
    openSource: (source: Citation) => void openDocument(source.document_id, source.id) };

  if (loading) return <main className="loading" aria-label="Loading workspace"><LoaderCircle className="spin" size={28} /></main>;
  if (!session) return <AuthScreen busy={busy} error={error} health={health} mode={authMode}
    setMode={mode => { setAuthMode(mode); setError(""); }} demo={() => void openDemo()} submit={submitAccount} />;

  const activeCourse = courses.find(course => course.id === courseId);
  const sectionName = NAV.find(item => item.key === view)?.name;
  return <div className="app-shell">
    {showNavigation && <button className="mobile-backdrop" onClick={() => setShowNavigation(false)} aria-label="Close navigation" />}
    <aside className={`sidebar ${showNavigation ? "sidebar-open" : ""}`}>
      <Brand />
      <div className="course-switch">
        <label htmlFor="course-select">Course workspace</label>
        <div><BookOpen size={16} /><select id="course-select" value={courseId} onChange={event => {
          setCourseId(event.target.value); navigate("overview");
        }}>
          {!courses.length && <option value="">No courses yet</option>}
          {courses.map(course => <option key={course.id} value={course.id}>{course.name}</option>)}
        </select><ChevronDown size={15} /></div>
        <button type="button" className="text-button" onClick={() => { setCreating(true); setShowNavigation(false); }}><Plus size={16} /> New course</button>
      </div>
      <nav aria-label="Workspace" className="main-nav">
        <span className="nav-label">Study tools</span>
        {NAV.slice(0, 5).map(({ key, name, icon: Icon }) => <button type="button" key={key} onClick={() => navigate(key)}
          aria-current={view === key ? "page" : undefined}><Icon size={18} />{name}</button>)}
        <span className="nav-label tech-label">Technical showcase</span>
        {NAV.slice(5).map(({ key, name, icon: Icon }) => <button type="button" key={key} onClick={() => navigate(key)}
          aria-current={view === key ? "page" : undefined}><Icon size={18} />{name}</button>)}
      </nav>
      <div className="sidebar-bottom">
        <div className="account"><span className="account-icon">{session.demo ? "D" : session.email?.[0]?.toUpperCase()}</span>
          <div><strong>{session.demo ? "Demo session" : session.email}</strong>
            <span>{session.demo ? `${session.remaining} actions remaining` : "Personal workspace"}</span></div></div>
        <button className="icon-button" type="button" onClick={() => void signOut()} aria-label="Sign out"><LogOut size={18} /></button>
      </div>
    </aside>
    <div className="app-body">
      <header className="topbar">
        <div><button className="icon-button hamburger" aria-label="Open navigation" onClick={() => setShowNavigation(true)}><PanelLeft size={20} /></button>
          <span>{activeCourse?.name ?? "Workspace"}</span><span className="slash">/</span><strong>{sectionName}</strong></div>
        <button className="button secondary small tech-link" type="button" onClick={() => navigate("traces")}><CircleHelp size={16} /> How it works</button>
      </header>
      <main className="content">
        {error && <Notice error>{error}</Notice>}
        {busy && <div className="busy-indicator" role="status"><LoaderCircle size={16} className="spin" /> Working…</div>}
        {creating && <section className="card section-card new-course"><h2>Create a course</h2>
          <form onSubmit={addCourse} className="inline-form"><label>Course name
            <input name="name" placeholder="e.g. Machine Learning" maxLength={100} autoFocus required /></label>
            <button className="button primary" disabled={busy}>Create course <ArrowRight size={16} /></button>
            <button type="button" className="button secondary" onClick={() => setCreating(false)}>Cancel</button>
          </form></section>}
        {!courseId ? <section className="card"><Empty title="Create your first course"
          action={<button className="button primary" type="button" onClick={() => setCreating(true)}><Plus size={16} /> New course</button>}>
          Keep each course’s sources, conversations and learning progress together.</Empty></section>
          : !props || workspace?.id !== courseId ? <div className="loading"><LoaderCircle size={25} className="spin" /></div> :
          <div key={courseId}>
            {view === "overview" && <Overview workspace={props.workspace} navigate={navigate} />}
            {view === "library" && <Library {...props} openDocument={(doc: Document) => void openDocument(doc.id)} />}
            {view === "chat" && <Chat {...props} health={health} />}
            {view === "plan" && <Planner {...props} />}
            {view === "progress" && <Progress {...props} />}
            {view === "evaluation" && <Evaluation api={api} execute={execute} busy={busy} health={health} session={session} navigate={navigate} />}
            {view === "traces" && <Observability api={api} execute={execute} health={health} />}
          </div>}
      </main>
    </div>
    <SourceDialog source={source} courseId={courseId} selected={passageId} close={() => setSource(null)} />
  </div>;
}
