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

/** The token stays in memory: it is not put in browser storage or in a URL. */
export async function fetchRuns(token: string): Promise<Run[]> {
  const response = await fetch('/api/runs', { headers: { Authorization: `Bearer ${token}` } });
  if (response.status === 401) throw new WrongToken('That token was not accepted.');
  if (!response.ok) throw new Error(`The server answered ${response.status}.`);
  return ((await response.json()) as { runs: Run[] }).runs;
}
