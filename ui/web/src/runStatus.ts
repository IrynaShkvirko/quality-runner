/*
 * Which group of the run list a run is in, and the one state its card shows.
 */
import type { Launch, Run } from './api';
import { ACCEPT_ALL } from './QuestionCard';

export type Group = 'waiting' | 'working' | 'unfinished' | 'settled';
export type Tone = 'wait' | 'bad' | 'live' | 'ok' | 'idle';

export interface Status {
  group: Group;
  label: string;
  tone: Tone;
}

export const GROUPS: [Group, string][] = [
  ['waiting', 'Waiting for you'],
  ['working', 'Working'],
  ['unfinished', 'Unfinished'],
  ['settled', 'Settled'],
];

/** A run of another session that wrote nothing for this long is not called working. */
export const QUIET_MS = 30 * 60 * 1000;

const DOING: Record<string, string> = {
  Explore: 'Exploring',
  Define: 'Defining',
  Design: 'Designing',
  Verify: 'Verifying',
  Execute: 'Executing',
  Report: 'Reporting',
};

/** The command as the start form was given it: without the plugin's prefix. */
export const askedFor = (command: string): string =>
  command.replace(/^\/quality-runner:(?:quality-runner\s*|(?=automate\b))/, '');

const OVER: Record<string, string> = { closed: 'Closed', provisional: 'Provisional' };

/** How a run closed, '' while it is open. */
export const closedAs = (run?: Run): string => (run && OVER[run.status]) ?? '';

const ENDED: Partial<Record<Launch['state'], string>> = { failed: 'Failed', stopped: 'Stopped', rate_limited: 'Rate limited' };

/** "Verify 4/6" -> "Verifying 4/6". */
const doing = (stage: string): string => stage.replace(/^\w+/, (name) => DOING[name] ?? name);

const waiting = (label: string, tone: Tone = 'wait'): Status => ({ group: 'waiting', label, tone });

/** The run this server started: its session says more than its journal does. */
export function launchStatus(launch: Launch, own?: Run): Status {
  if (launch.state === 'queued') return { group: 'working', label: 'Queued', tone: 'idle' };
  if (launch.state === 'running') {
    if (launch.permissions?.length) return waiting('Needs permission');
    return { group: 'working', label: own?.stage ? doing(own.stage) : 'Working', tone: 'live' };
  }
  // The same rule as the decision card: a question that offers to accept all is a decision.
  if (launch.question) return waiting(launch.question.options.some((option) => ACCEPT_ALL.test(option)) ? 'Needs decision' : 'Needs answer');
  const ended = ENDED[launch.state];
  if (ended) return waiting(ended, launch.state === 'failed' ? 'bad' : 'wait');
  const over = own ? OVER[own.status] : undefined;
  if (over) return { group: 'settled', label: over, tone: 'ok' };
  if (launch.checks?.some((check) => !check.ok)) return waiting('Checks failed', 'bad');
  if (own?.waiting) return waiting('Needs decision');
  // It asks its questions as cards, so one that ended without a question is over.
  if (launch.automate) return { group: 'settled', label: 'Ended', tone: 'ok' };
  if (launch.can_next === false) return waiting('Needs answer');
  return waiting('Ready for next phase');
}

/** One run of the list: a run started from the page, or one known from its journal. */
export interface Row {
  key: string;
  status: Status;
  /** Its journal, once it has one. */
  journal?: Run;
  /** Set for a run started from this page. */
  launch?: Launch;
  repo?: string;
  /** ISO 8601. */
  at?: string;
  title: string;
  branch?: string;
}

function since(launch: Launch): string | undefined {
  const seconds = launch.ended ?? launch.started;
  return seconds ? new Date(seconds * 1000).toISOString() : undefined;
}

/** Every run, the latest first. A started run has its own entry, so its journal is not listed a second time. */
export function runRows(runs: Run[], launches: Launch[], now: Date): Row[] {
  const own = new Set(launches.map((launch) => launch.run));
  const started: Row[] = launches.map((launch) => {
    const journal = runs.find((run) => run.id === launch.run);
    return {
      key: launch.key ?? launch.id,
      status: launchStatus(launch, journal),
      journal,
      launch,
      repo: launch.repo ?? journal?.repo ?? launch.project,
      at: since(launch) ?? journal?.active,
      title: launch.name || journal?.name || askedFor(launch.command),
      branch: journal?.branch || launch.branch,
    };
  });
  const journals: Row[] = runs
    .filter((run) => !own.has(run.id))
    .map((run) => ({
      key: run.id,
      status: runStatus(run, now),
      journal: run,
      repo: run.repo,
      at: run.active ?? run.modified,
      title: run.name || run.id,
      branch: run.branch,
    }));
  return [...started, ...journals].sort((a, b) => (b.at ?? '').localeCompare(a.at ?? ''));
}

/** A run known from its journal alone. */
export function runStatus(run: Run, now: Date): Status {
  const over = OVER[run.status];
  if (over) return { group: 'settled', label: over, tone: 'ok' };
  if (run.waiting) return waiting('Needs decision');
  const written = Date.parse(run.active ?? run.modified);
  if (now.getTime() - written < QUIET_MS) {
    return { group: 'working', label: run.stage ? doing(run.stage) : 'Working', tone: 'live' };
  }
  return { group: 'unfinished', label: run.stage ? `Paused at ${run.stage}` : 'Paused', tone: 'idle' };
}
