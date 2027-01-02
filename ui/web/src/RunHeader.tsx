/*
 * The bar over a started run: project / run, the link to the run, the console, the side panel's switch and a menu.
 */
import { useState } from 'react';
import type { Launch } from './api';
import { RunMenu, type RunActions } from './RunMenu';
import { Icon } from './Sidebar';

const TERMINAL = 'M5 7l5 5-5 5M12 17h7';
const PANEL = 'M4 5h16v14H4zM14 5v14';

export interface PanelSwitch {
  shown: boolean;
  toggle: () => void;
}

interface RunHeaderProps extends RunActions {
  launch: Launch;
  panel?: PanelSwitch;
  onOpen?: (run: string) => void;
  onConsole?: () => void;
  onStop: () => void;
}

export function RunHeader({ launch, panel, onOpen, onConsole, onStop, ...actions }: RunHeaderProps) {
  const [copied, setCopied] = useState('');
  const run = launch.run ?? '';
  const key = launch.name?.split(' · ')[0] || 'Run';

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(launch.resume);
      setCopied('Command copied');
    } catch {
      setCopied('The browser did not allow copying');
    }
  };

  return (
    <header className="topbar run-header">
      <div className="crumbs">
        {launch.project ? (
          <>
            <span className="project-badge" aria-hidden="true">
              {launch.project.charAt(0).toUpperCase()}
            </span>
            <span className="project-name" title={launch.project}>
              {launch.project}
            </span>
            <span className="muted" aria-hidden="true">
              /
            </span>
          </>
        ) : null}
        <h1 title={launch.name}>{launch.name || 'Current run'}</h1>
        {run && onOpen ? (
          <button type="button" className="run-chip" title="Open the run" onClick={() => onOpen(run)}>
            {key} →
          </button>
        ) : null}
      </div>
      <div className="header-actions">
        <span className="muted" role="status">
          {copied}
        </span>
        {onConsole ? (
          <button type="button" className="icon-button" aria-label="Open console" title="Open console" onClick={onConsole}>
            <Icon path={TERMINAL} />
          </button>
        ) : null}
        {panel ? (
          <button
            type="button"
            className="icon-button panel-switch"
            aria-label="Side panel"
            title={panel.shown ? 'Hide the panel' : 'Show the panel'}
            aria-expanded={panel.shown}
            onClick={panel.toggle}
          >
            <Icon path={PANEL} />
          </button>
        ) : null}
        <RunMenu {...actions} going={launch.state === 'running' || launch.state === 'queued'}>
          {(choose) => (
            <>
              {run && onOpen ? (
                <button type="button" role="menuitem" onClick={choose(() => onOpen(run))}>
                  Open run
                </button>
              ) : null}
              <button type="button" role="menuitem" onClick={choose(() => void copy())}>
                Copy terminal command
              </button>
              <button type="button" role="menuitem" disabled={launch.state !== 'running' && launch.state !== 'queued'} onClick={choose(onStop)}>
                Stop run
              </button>
            </>
          )}
        </RunMenu>
      </div>
    </header>
  );
}
