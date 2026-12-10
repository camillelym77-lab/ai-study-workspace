export type Course = { id: string; name: string };
export type Document = { id: string; name: string; mime: string; passages: number; status?: "queued" | "processing" | "indexed" | "failed" | "partial"; error?: string | null };
export type Citation = {
  id: string; document_id: string; document: string; location: string; text: string;
  number?: number; score?: number;
};
export type SourceDetail = {
  id: string; name: string; passages: { id: string; location: string; position: number; text: string }[];
};
export type Profile = { preference?: string; goal?: string; weak_topics?: string[]; minutes_per_day?: number; exam_date?: string };
export type Session = { email: string | null; demo: boolean; remaining: number };
export type Health = { database: string; model_configured: boolean; storage: string; supabase_auth: boolean };
export type Strategy = "tfidf" | "dense" | "hybrid" | "hybrid_rerank";
export type Answer = {
  answer: string; citations: Citation[]; mode: "insufficient" | "llm" | "extractive";
  strategy: Strategy; engine: string; trace_id: string;
};
export type Message = { id: string; question: string; result: Answer; created: string };
export type TaskInput = { title: string; topic: string; minutes: number; day: string };
export type Task = TaskInput & { id: string; done: number; plan_id: string };
export type Mastery = { topic: string; attempts: number; correct: number; accuracy: number | null };
export type PlanRequest = { goal: string; start: string; deadline: string; minutes_per_day: number };
export type PlanningIntent = {
  start: string | null; deadline: string | null; exam_date: string | null; timezone: string | null;
  minutes_per_day: number | null; missing: string[]; conflicts: string[];
  priorities: { value: string; source: string }[];
  fields: Record<string, { value: string | number; source: string; evidence: string | null }>;
};
export type AgentRun = {
  id: string; status: string; attempts: number; created: string; updated: string;
  events: { at: string; status: string; attempt_id?: string; trace_id?: string }[];
};
export type Plan = {
  id: string; status: "pending" | "approved" | "rejected";
  payload: PlanRequest & {
    sources: Citation[]; tasks: TaskInput[]; mastery: Mastery[]; trace_id: string; replan?: boolean; previous_plan_id?: string; replaces?: TaskInput[]; mode?: string; replan_reasons?: string[];
    practice_sample?: { topic: string; question: string; citation: Citation } | null;
    validation: { valid: boolean; days: number; total_minutes: number; maximum_daily_minutes: number };
  };
};
export type PracticeHistory = {
  reviews: { id: string; correct: number; question: string; topic: string; selected: string; expected: string; citation: Citation }[];
  schedule: { topic: string; due: string; interval_days: number }[];
};
export type Workspace = Course & {
  documents: Document[]; profile: Profile; messages: Message[]; plans: Plan[]; tasks: Task[]; mastery: Mastery[];
  practice: PracticeHistory; agent_runs: AgentRun[];
  recommendation?: { key: string; reasons: string[]; priorities: string[]; goal: string; start: string;
    deadline: string; minutes_per_day: number; needs_new_deadline: boolean } | null;
};
export type Quiz = { id: string; available: boolean; topic: string; question: string; options: string[] };
export type QuizResult = { correct: boolean; answer: string; citation: Citation };
export type Trace = {
  id: string; kind: string; status: string; created: string;
  payload: {
    ms: number; run_id?: string; tokens: { input: number; output: number; embedding: number }; estimated_cost_usd: number | null;
    steps: { name: string; ms: number; status: string; input: unknown; output: unknown }[];
  };
};
export type BenchmarkCase = { question: string; documents: string[]; answer_terms?: string[] };
export type CaseResult = {
  question: string; expected: string[]; retrieved: string[]; cited: string[]; answer: string;
  mode: string; ms: number; answerability_correct: boolean;
};
export type Metrics = {
  recall_at_5: number | null; precision_at_5: number | null; mrr: number | null; ndcg_at_5?: number | null;
  citation_label_precision: number | null; reference_term_coverage: number | null;
  answerability_accuracy: number; refusal_accuracy: number | null; average_ms: number;
  estimated_cost_usd: number | null; tokens: { input: number; output: number; embedding: number };
};
export type HumanGrade = {
  strategy: Strategy; case_index: number; correctness: number; groundedness: number; citations: number; note: string;
};
export type Benchmark = {
  id: string; created?: string; grades?: HumanGrade[];
  payload: {
    questions: number; provider_enabled: boolean; source_labels: string; trace_id: string;
    environment?: string;
    provenance?: { dataset_sha256?: string; corpus_sha256?: string; code_commit?: string;
      generation_model?: string; embedding_model?: string };
    reports: { strategy: Strategy; engine: string; metrics: Metrics; cases: CaseResult[] }[];
    agent: { checks: Record<string, boolean>; passing_rate: number; ms: number };
  };
};
