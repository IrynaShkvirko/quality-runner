export interface Run {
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

export interface Launch {
  /** Tool calls that wait for you to allow or deny them. */
  permissions?: PermissionRequest[];
  /** Asked by the run and not answered yet. */
  question?: Question | null;
  steps?: Step[];
  /** Earlier steps the server no longer keeps. */
  hidden?: number;
  id: string;
  command: string;
  state: 'running' | 'finished' | 'failed' | 'stopped' | 'rate_limited';
  message: string;
  resume: string;
}

export class WrongToken extends Error {}

export interface DocumentEntry {
  path: string;
  kind: string;
  modified: string;
}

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

export const fetchLaunch = async (token: string): Promise<Launch | null> =>
  (await get<{ launch?: Launch | null }>(token, '/api/launch')).launch ?? null;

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

export const startRun = (token: string, args: string): Promise<void> => post(token, '/api/launch', { arguments: args });

export const answerRun = (token: string, id: string, answer: string): Promise<void> =>
  post(token, '/api/launch/answer', { id, answer });

export const nextPhase = (token: string, id: string): Promise<void> => post(token, '/api/launch/next', { id });

export const decidePermission = (token: string, id: string, request: string, allow: boolean): Promise<void> =>
  post(token, '/api/launch/permission', { id, request, allow });

export const stopRun = (token: string): Promise<void> => post(token, '/api/launch/stop', {});

export const fetchDocuments = async (token: string): Promise<DocumentEntry[]> =>
  (await get<{ documents: DocumentEntry[] }>(token, '/api/documents')).documents;

export const fetchContent = async (token: string, path: string): Promise<string> =>
  (await get<{ document: { content: string } }>(token, `/api/documents/content?path=${encodeURIComponent(path)}`))
    .document.content;
