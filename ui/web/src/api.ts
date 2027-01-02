export interface Run {
  /** A gate of the run is open. */
  waiting?: boolean;
  /** `owner/name` of the repository, else the project's name. */
  repo?: string;
  /** The branch the run was last seen on, '' when its events name none. */
  branch?: string;
  /** When anything was last written to the run. */
  active?: string;
  /** How many agent sessions wrote to the run, 0 when it has no event file. */
  sessions?: number;
  /** `Design 3/6`, the phase it is in. */
  stage?: string;
  /** `KEY · ticket title`, '' when the title is not known. */
  name?: string;
  id: string;
  modified: string;
  has_events: boolean;
  date: string;
  status: string;
  platform: string;
  env: string;
  build: string;
  modules: string[];
  phases: string[];
}

export interface Phase {
  id: string;
  name: string;
  state: 'done' | 'waiting' | 'running' | 'pending' | 'skipped' | 'unknown';
}

export interface Timeline {
  waiting: boolean;
  phases: Phase[];
}

export interface UsageRow {
  counts: string[];
  unsplit: string;
  total: string;
  cost: string;
}

export interface RunUsage {
  id: string;
  status: string;
  note: string;
  usage: UsageRow | null;
  phases: (UsageRow & { phase: string })[];
}

export interface Usage {
  columns: string[];
  priced: boolean;
  runs: RunUsage[];
}

export interface Step {
  id: string;
  /** The id of the subagent call this one belongs to, or ''. */
  parent: string;
  name: string;
  detail: string;
  state: 'running' | 'done' | 'failed' | 'interrupted';
  /** Seconds since 1970. */
  started: number;
  ended: number | null;
}

export interface Question {
  question: string;
  options: string[];
}

export interface PermissionRequest {
  id: string;
  tool: string;
  input: Record<string, unknown>;
}

export interface Window {
  /** 0 to 1. */
  utilization: number;
  resets_at: string;
}

export interface Limits {
  /** The subscription's windows, null until a run has reported them. */
  five_hour: Window | null;
  seven_day: Window | null;
  /** Tokens of today's runs. */
  tokens: string;
}

/** A skill or subagent a session used; `tokens` is what a subagent spent, once known. */
export interface SessionCall {
  id: string;
  kind: 'skill' | 'agent';
  label: string;
  state: Step['state'];
  started: number;
  ended: number | null;
  tokens: number | null;
}

/** One session of a started run: a phase, or what an answer resumed. */
export interface RunSession {
  session: string;
  phase: string;
  state: 'running' | 'finished' | 'failed' | 'stopped' | 'rate_limited';
  model: string;
  started: number;
  ended: number | null;
  cost_usd: number;
  calls: SessionCall[];
}

export interface AutomateProgress {
  files: { name: string; failed: number; passed: boolean }[];
  max_attempts: number;
  check: { passed: boolean; commit: string; tests: number; repeat: number | null } | null;
  review: { round: number; verdict: string; musts: number; shoulds: number }[];
  pull_request: string;
  /** What the pull request says now; null or missing before the server has read it. */
  pull?: PullStatus | null;
}

export interface PullStatus {
  state: string;
  draft?: boolean;
  review?: string;
  passed?: number;
  pending?: number;
  failed?: string[];
  /** The latest of what happened on it, each listed once, the oldest first. */
  changes?: { at: string; text: string }[];
  /** The last read failed, so the rest may be old. */
  stale: boolean;
}

export interface Launch {
  /** Seconds since 1970 when the latest turn started, and ended if it has. */
  started?: number;
  ended?: number | null;
  /** The last message sent into the session, '' before the first. */
  sent?: string;
  /** The id of the run this session works on, '' until it has a journal. */
  run?: string;
  /** Tool calls that wait for you to allow or deny them. */
  permissions?: PermissionRequest[];
  /** Every permission request of this session is allowed without asking. */
  allow_all?: boolean;
  /** False when there is a choice to answer, or no run to go on with. */
  can_next?: boolean;
  /** The ended session committed its work, so a message starts the next phase unless it is for the one that ended. */
  hands_over?: boolean;
  /** How many sessions in a row went on with Execute by themselves. */
  batches?: number;
  /** An ``automate`` run: it writes tests and has no phases. */
  automate?: boolean;
  /** How far an ``automate`` run got; null until its tests have a branch. */
  progress?: AutomateProgress | null;
  /** The phase that closed before this one started by itself, '' when a person started it. */
  started_after?: string;
  /** The server's own checks of the phase, once it has ended. */
  checks?: { name: string; ok: boolean; detail: string }[];
  /** Asked by the run and not answered yet. */
  question?: Question | null;
  /** Seconds since 1970 when it was asked. */
  asked?: number | null;
  /** The configured project name, else the project folder. */
  project?: string;
  repo?: string;
  branch?: string;
  steps?: Step[];
  sessions?: RunSession[];
  /** Earlier steps the server no longer keeps. */
  hidden?: number;
  id: string;
  /** Seconds since 1970 when the session last printed anything. */
  heard?: number;
  /** The session failed or was stopped, and no gate waits: it can be told to go on. */
  can_continue?: boolean;
  /** A message written while the session ran, not sent yet. */
  later?: string;
  /** Names the run through all its phases, each of which has an `id` of its own. */
  key?: string;
  command: string;
  /** `KEY · title` of the ticket, when the command names one. */
  name?: string;
  /** Names of the files attached to the run. */
  files?: string[];
  /** `queued`: it starts when the running session ends. */
  state: 'queued' | 'running' | 'finished' | 'failed' | 'stopped' | 'rate_limited';
  message: string;
  resume: string;
}

export class WrongToken extends Error {}

export interface DocumentEntry {
  path: string;
  kind: string;
  modified: string;
  /** The tracker's titles of those features that have one. */
  titles?: Record<string, string>;
  /** The ids of a test-case file's cases, and of a note's bugs. */
  cases?: string[];
  bugs?: string[];
  /** The features the file is about; none for a file of no one feature. */
  features?: string[];
}

/** Which started run a read is about: the latest one without a key. */
const about = (run?: string): string => (run ? `?run=${encodeURIComponent(run)}` : '');

/** The token stays in memory: it is not put in browser storage or in a URL. */
export interface Connection {
  id: string;
  name: string;
  status: 'ok' | 'warning' | 'failed' | 'not_configured';
  summary: string;
  details: [string, string][];
  checked: string;
}

export interface Settings {
  path: string;
  error: string;
  problems: string[];
  limits: [string, string, string][];
  web: [string, string][];
  sections: { name: string; rows: { key: string; value: string; set: boolean }[] }[];
}

export interface Ability {
  name: string;
  description: string;
  facts: [string, string][];
}

export interface Abilities {
  skills: Ability[];
  agents: Ability[];
  guards: Ability[];
}

export interface Summary {
  active: { id: string; phase: string; waiting: boolean; modified: string }[];
  finished: number;
  tokens: string;
  cost: string;
  events: { run: string; ts: string; type: string; text: string }[];
}

async function get<Answer>(token: string, target: string): Promise<Answer> {
  const response = await fetch(target, { headers: { Authorization: `Bearer ${token}` } });
  if (response.status === 401) throw new WrongToken('That token was not accepted.');
  if (response.status === 413) throw new Error('That file is too large to show.');
  if (!response.ok) throw new Error(`The server answered ${response.status}.`);
  return (await response.json()) as Answer;
}

export const fetchRuns = async (token: string): Promise<Run[]> =>
  (await get<{ runs: Run[] }>(token, '/api/runs')).runs;

export const fetchTimeline = async (token: string, run: string): Promise<Timeline> =>
  (await get<{ run: { timeline: Timeline } }>(token, `/api/runs/${encodeURIComponent(run)}`)).run.timeline;

export const fetchUsage = (token: string): Promise<Usage> => get<Usage>(token, '/api/usage');

export const fetchConnections = async (token: string, id = ''): Promise<Connection[]> =>
  (await get<{ connections: Connection[] }>(token, `/api/connections${id ? `/${id}` : ''}`)).connections;

export const fetchSettings = (token: string): Promise<Settings> => get<Settings>(token, '/api/config');

export const fetchAbilities = (token: string): Promise<Abilities> => get<Abilities>(token, '/api/capabilities');

export const fetchOverview = (token: string): Promise<Summary> => get<Summary>(token, '/api/overview');

export const fetchLimits = (token: string): Promise<Limits> => get<Limits>(token, '/api/limits');

export interface ConsoleEvent {
  seq: number;
  /** Seconds since 1970. */
  at: number;
  kind: 'message' | 'tool' | 'system' | 'finished' | 'error';
  who?: 'you' | 'claude';
  text?: string;
  failed?: boolean;
  name?: string;
  input?: string;
  output?: string;
  state?: 'running' | 'ok' | 'failed' | 'stopped';
  ms?: number | null;
  /** A subagent's own call. */
  sub?: boolean;
}

export interface ConsoleLog {
  id: string;
  state: Launch['state'];
  events: ConsoleEvent[];
  /** Earlier events the server no longer keeps. */
  dropped: number;
  model: string;
  /** Messages sent into the session, the first command included. */
  sends: number;
  turns: number;
  duration_ms: number;
  cost_usd: number;
  input: number;
  output: number;
  cache_read: number;
  cache_write: number;
}

export const fetchConsole = async (token: string, run?: string): Promise<ConsoleLog | null> =>
  (await get<{ console?: ConsoleLog | null }>(token, `/api/launch/console${about(run)}`)).console ?? null;

export interface Panel {
  facts: [string, string][];
  /** The repository's web page, '' when it has none to link to. */
  repo_url?: string;
  artifacts: { path: string; kind: string }[];
  phases: { phase: string; total: string; cost: string }[];
  limits: [string, string][];
}

export type ThreadItem = { seq: number } & (
  | { kind: 'you'; text: string; files: string[] }
  | { kind: 'claude'; text: string }
  | { kind: 'answered'; at: number; chosen: string; others: string[] }
  | { kind: 'work'; started: number; ended: number; calls: { name: string; detail: string; state: string }[] }
  | { kind: 'phase' }
);

/** The started run's conversation, over all its phases; `id` names the session it was read for. */
export interface ThreadLog {
  id: string;
  items: ThreadItem[];
}

export const fetchThread = async (token: string, run?: string): Promise<ThreadLog | null> =>
  (await get<{ thread?: ThreadLog | null }>(token, `/api/launch/thread${about(run)}`)).thread ?? null;

export const fetchPanel = async (token: string, run?: string): Promise<Panel | null> =>
  (await get<{ panel?: Panel | null }>(token, `/api/launch/panel${about(run)}`)).panel ?? null;

/**
 * The started run that is shown, all started runs (without their steps), and where the project's runs stop for you
 * unless a run says otherwise (`gates.mode`).
 */
export const fetchLaunch = async (token: string, run?: string): Promise<{ launch: Launch | null; launches: Launch[]; gates: string; parallel: number; archived: string[] }> => {
  const found = await get<{ launch?: Launch | null; launches?: Launch[]; gates?: string; parallel?: number; archived?: string[] }>(token, `/api/launch${about(run)}`);
  const launch = found.launch ?? null;
  return { launch, launches: found.launches ?? (launch ? [launch] : []), gates: found.gates ?? 'single-approval', parallel: found.parallel ?? 1, archived: found.archived ?? [] };
};

async function post(token: string, target: string, body: unknown): Promise<void> {
  const response = await fetch(target, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (response.status === 401) throw new WrongToken('That token was not accepted.');
  if (!response.ok) {
    const answer = (await response.json().catch(() => ({}))) as { error?: string };
    throw new Error(answer.error ?? `The server answered ${response.status}.`);
  }
}

export interface Upload {
  name: string;
  /** The file's bytes as base64. */
  data: string;
}

export const startRun = (token: string, args: string, notes = '', files: Upload[] = []): Promise<void> =>
  post(token, '/api/launch', { arguments: args, ...(notes ? { notes } : {}), ...(files.length ? { files } : {}) });

export const answerRun = (token: string, id: string, answer: string, files: Upload[] = []): Promise<void> =>
  post(token, '/api/launch/answer', files.length ? { id, answer, files } : { id, answer });

/** `id` is a started run's key, or a journal's name. */
export const archiveRun = (token: string, id: string, archived: boolean): Promise<void> => post(token, '/api/launch/archive', { id, archived });

/** For good: the card, the conversation and the journal. Documents stay. */
export const deleteRun = (token: string, id: string): Promise<void> => post(token, '/api/launch/delete', { id });

/** Forget the message written while the session ran. */
export const dropMessage = (token: string, id: string): Promise<void> => post(token, '/api/launch/drop', { id });

/** `message` is what you tell the phase that starts. */
export const nextPhase = (token: string, id: string, message = '', files: Upload[] = []): Promise<void> =>
  post(token, '/api/launch/next', { id, ...(message ? { message } : {}), ...(files.length ? { files } : {}) });

export const decidePermission = (token: string, id: string, request: string, allow: boolean, all = false): Promise<void> =>
  post(token, '/api/launch/permission', { id, request, allow, ...(all ? { all } : {}) });

export const stopRun = (token: string, id?: string): Promise<void> => post(token, '/api/launch/stop', id ? { id } : {});

export const fetchDocuments = async (token: string): Promise<DocumentEntry[]> =>
  (await get<{ documents: DocumentEntry[] }>(token, '/api/documents')).documents;

export const fetchContent = async (token: string, path: string): Promise<string> =>
  (await get<{ document: { content: string } }>(token, `/api/documents/content?path=${encodeURIComponent(path)}`))
    .document.content;
