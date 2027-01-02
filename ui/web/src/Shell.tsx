import { useState } from 'react';
import { Sidebar, statusLabel, type Page } from './Sidebar';
import { closedAs, runStatus } from './runStatus';
import type { Abilities, Connection, ConsoleLog, DocumentEntry, Launch, Limits, Panel, ThreadLog, Run, Settings, Summary, Timeline, Upload, Usage } from './api';
import { Overview } from './Overview';
import { AllRuns } from './AllRuns';
import { Capabilities } from './Capabilities';
import { ConfigView } from './ConfigView';
import { ConsoleView } from './ConsoleView';
import { Connections } from './Connections';
import { DocumentsView } from './DocumentsView';
import { PhaseTimeline } from './PhaseTimeline';
import { RunMenu, type RunActions } from './RunMenu';
import { RunPanel } from './RunPanel';
import { RunsTable } from './RunsTable';
import { StartRun } from './StartRun';
import { SETTINGS, TopBar } from './TopBar';

function savedPanel(): boolean {
  try {
    return localStorage.getItem('qr-panel') !== 'hidden';
  } catch {
    return true;
  }
}

interface ShellProps {
  runs: Run[];
  documents: DocumentEntry[];
  error: string;
  busy: boolean;
  live: boolean;
  /** The started run that is shown. */
  launch: Launch | null;
  /** All started runs. */
  launches: Launch[];
  onSelect: (key: string) => void;
  archived?: string[];
  onArchive?: (id: string, archived: boolean) => Promise<void>;
  onRemove?: (id: string) => Promise<void>;
  /** How many sessions the server runs at once. */
  parallel: number;
  /** The project's `gates.mode`. */
  gates: string;
  onStart: (args: string, notes: string, files: Upload[]) => Promise<void>;
  onStop: () => Promise<void>;
  onAnswer: (id: string, answer: string, files?: Upload[]) => Promise<void>;
  onDrop: (id: string) => Promise<void>;
  onNext: (id: string, message?: string, files?: Upload[]) => Promise<void>;
  onDecide: (id: string, request: string, allow: boolean, all?: boolean) => Promise<void>;
  onRefresh: () => void;
  readDocument: (path: string) => Promise<string>;
  readTimeline: (run: string) => Promise<Timeline>;
  readUsage: () => Promise<Usage>;
  readConnections: (id?: string) => Promise<Connection[]>;
  readSettings: () => Promise<Settings>;
  readAbilities: () => Promise<Abilities>;
  readOverview: () => Promise<Summary>;
  readLimits?: () => Promise<Limits>;
  readConsole: () => Promise<ConsoleLog | null>;
  readPanel: () => Promise<Panel | null>;
  readThread?: () => Promise<ThreadLog | null>;
}

export function Shell({ runs, documents, error, busy, live, launch, launches, onSelect, parallel, gates, onStart, onStop, onAnswer, onDrop, onNext, onDecide, onRefresh, readDocument, readTimeline, readUsage, readConnections, readSettings, readAbilities, readOverview, readLimits, readConsole, readPanel, readThread, archived = [], onArchive, onRemove }: ShellProps) {
  const [selectedId, setSelectedId] = useState('');
  const [page, setPage] = useState<Page>('run');
  /** The run from the list that was looked at last, '' for the started run. */
  const [lastId, setLastId] = useState('');
  /** The document the panel asked for. */
  const [document, setDocument] = useState('');
  const [panelShown, setPanelShown] = useState(savedPanel);
  const togglePanel = () => {
    setPanelShown(!panelShown);
    try {
      localStorage.setItem('qr-panel', panelShown ? 'hidden' : 'shown');
    } catch {
      // The choice then lasts as long as the page.
    }
  };
  const selected = runs.find((run) => run.id === selectedId);
  /** What the server knows a run by: its card's key when it was started here, else its journal. */
  const named = (run: string) => launches.find((other) => other.run === run)?.key ?? run;
  const actions = (id: string) => ({
    archived: archived.includes(id),
    onArchive: onArchive && ((put: boolean) => void onArchive(id, put)),
    onDelete: onRemove && (async () => {
      await onRemove(id);
      setSelectedId('');
    }),
  });
  const open = (next: Page) => {
    setSelectedId('');
    setDocument('');
    setPage(next);
  };
  const show = (id: string) => {
    setSelectedId(id);
    setLastId(id);
    setPage('run');
  };
  const showLaunch = (key: string) => {
    onSelect(key);
    setLastId('');
    open('run');
  };

  return (
    <>
      <TopBar
        page={page}
        launches={launches}
        busy={busy}
        live={live}
        onPage={open}
        onRuns={() => (runs.some((run) => run.id === lastId) ? show(lastId) : open('run'))}
        onRefresh={onRefresh}
        readLimits={readLimits}
      />
      {error ? (
        <p role="alert" className="note error">
          {error}
        </p>
      ) : null}
      <div className="shell">
        <Sidebar
          runs={runs}
          launches={launches}
          shownKey={launch?.key ?? launch?.id ?? ''}
          onLaunch={showLaunch}
          page={page}
          selectedId={selectedId}
          onPage={open}
          onRun={show}
          archived={archived}
          onArchive={onArchive && ((id, put) => void onArchive(id, put))}
        />
        <main className="main" data-view={page === 'console' && launch ? 'run' : page !== 'run' && page !== 'compose' ? 'document' : page === 'run' && (selected || launch) ? 'run' : undefined}>
          {SETTINGS.some(([value]) => value === page) ? (
            <nav className="tabs settings-tabs" aria-label="Settings">
              {SETTINGS.map(([value, label]) => (
                <button key={value} type="button" className="tab" aria-current={page === value} onClick={() => open(value)}>
                  {label}
                </button>
              ))}
            </nav>
          ) : null}
          {page === 'console' && launch ? (
            <ConsoleView key={launch.key} launch={launch} read={readConsole} onBack={() => open('run')} onStop={onStop} onSend={onAnswer} />
          ) : page === 'runs' ? (
            <AllRuns
              runs={runs}
              launches={launches}
              readUsage={readUsage}
              onOpen={show}
              onLaunch={showLaunch}
              archived={archived}
            />
          ) : page === 'usage' ? (
            <RunsTable runs={runs} read={readUsage} onOpen={show} />
          ) : page === 'overview' ? (
            <Overview
              runs={runs}
              launches={launches}
              parallel={parallel}
              read={readOverview}
              onOpen={show}
              onShowRun={showLaunch}
            />
          ) : page === 'capabilities' ? (
            <Capabilities read={readAbilities} />
          ) : page === 'config' ? (
            <ConfigView read={readSettings} />
          ) : page === 'connections' ? (
            <Connections read={readConnections} />
          ) : page === 'documents' ? (
            <DocumentsView documents={documents} read={readDocument} initial={document} />
          ) : selected ? (
            <RunFacts key={selected.id} run={selected} readTimeline={readTimeline} {...actions(named(selected.id))} />
          ) : (
            <StartRun
              key={launch?.key}
              busy={launches.filter((other) => other.state === 'running').length >= parallel}
              launch={launch}
              compose={page === 'compose'}
              onStarted={() => {
                setLastId('');
                open('run');
              }}
              gates={gates}
              over={closedAs(runs.find((run) => run.id === launch?.run))}
              readTimeline={readTimeline}
              readUsage={readUsage}
              onOpen={show}
              onConsole={() => open('console')}
              readPanel={readPanel}
              readThread={readThread}
              panel={{ shown: panelShown, toggle: togglePanel }}
              onOpenDocument={(path) => {
                open('documents');
                setDocument(path);
              }}
              onStart={onStart}
              onStop={onStop}
              onAnswer={onAnswer}
              onDrop={onDrop}
              onNext={onNext}
              onDecide={onDecide}
              actions={launch ? actions(launch.key ?? launch.id) : undefined}
            />
          )}
        </main>
        {panelShown && page === 'run' && !selected && launch ? (
          <RunPanel
            key={launch.key}
            launch={launch}
            read={readPanel}
            documents={documents.length}
            readTimeline={readTimeline}
            readLimits={readLimits}
            onOpen={(path) => {
              open('documents');
              setDocument(path);
            }}
          />
        ) : null}
      </div>
    </>
  );
}

function RunFacts({ run, readTimeline, ...actions }: { run: Run; readTimeline: ShellProps['readTimeline'] } & RunActions) {
  const facts: [string, string][] = [
    ['Status', statusLabel(run.status)],
    ['Date', run.date],
    ['Modules', run.modules.join(', ')],
    ['Platform', run.platform],
    ['Environment', run.env],
    ['Build', run.build],
  ];
  const status = runStatus(run, new Date());
  return (
    <>
      <header className="topbar run-header">
        <div className="crumbs">
          {run.repo ? (
            <>
              <span className="project-badge" aria-hidden="true">
                {run.repo.split('/').pop()?.charAt(0).toUpperCase()}
              </span>
              <span className="project-name" title={run.repo}>
                {run.repo}
              </span>
              <span className="muted" aria-hidden="true">
                /
              </span>
            </>
          ) : null}
          <h1 title={run.id}>{run.name || run.id}</h1>
        </div>
        <div className="header-actions">
          <RunMenu {...actions} going={status.group === 'working'} />
        </div>
      </header>
      <section className="thread" aria-label="Run">
        <article className="run-card" aria-label="Run status">
          <div className="run-head">
            <span className="run-key">{run.id}</span>
            <span className="run-state" data-tone={status.tone}>
              {status.label}
            </span>
          </div>
          <PhaseTimeline runId={run.id} stamp={run} read={readTimeline} />
        </article>
        <dl className="card report facts">
          {facts
            .filter(([, value]) => value)
            .map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
        </dl>
      </section>
    </>
  );
}
