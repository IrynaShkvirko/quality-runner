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

export class WrongToken extends Error {}

export interface DocumentEntry {
  path: string;
  kind: string;
  modified: string;
}

/** The token stays in memory: it is not put in browser storage or in a URL. */
async function get<Answer>(token: string, target: string): Promise<Answer> {
  const response = await fetch(target, { headers: { Authorization: `Bearer ${token}` } });
  if (response.status === 401) throw new WrongToken('That token was not accepted.');
  if (response.status === 413) throw new Error('That file is too large to show.');
  if (!response.ok) throw new Error(`The server answered ${response.status}.`);
  return (await response.json()) as Answer;
}

export const fetchRuns = async (token: string): Promise<Run[]> =>
  (await get<{ runs: Run[] }>(token, '/api/runs')).runs;

export const fetchDocuments = async (token: string): Promise<DocumentEntry[]> =>
  (await get<{ documents: DocumentEntry[] }>(token, '/api/documents')).documents;

export const fetchContent = async (token: string, path: string): Promise<string> =>
  (await get<{ document: { content: string } }>(token, `/api/documents/content?path=${encodeURIComponent(path)}`))
    .document.content;
