/*
 * The `⋯` actions of a run, and the question asked before it is deleted.
 */
import { useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { usePopover } from './popover';
import { Icon } from './Sidebar';

const MORE = 'M5 12h.01M12 12h.01M19 12h.01';

export interface RunActions {
  archived?: boolean;
  onArchive?: (archived: boolean) => void;
  onDelete?: () => Promise<void>;
}

interface RunMenuProps extends RunActions {
  /** A run that is going cannot be deleted. */
  going: boolean;
  /** The items above Archive and Delete; `choose` closes the menu first. */
  children?: (choose: (action: () => void) => () => void) => ReactNode;
}

export function RunMenu({ archived, onArchive, onDelete, going, children }: RunMenuProps) {
  const { open, setOpen, box } = usePopover<HTMLDivElement>();
  const [asking, setAsking] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState('');
  const choose = (action: () => void) => () => {
    setOpen(false);
    action();
  };

  const remove = async () => {
    setDeleting(true);
    setError('');
    try {
      await onDelete?.();
      setAsking(false);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : String(failure));
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="menu-anchor" ref={box}>
      <button type="button" className="icon-button" aria-label="More actions" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)}>
        <Icon path={MORE} />
      </button>
      {open ? (
        <div className="header-menu" role="menu">
          {children?.(choose)}
          {onArchive ? (
            <button type="button" role="menuitem" onClick={choose(() => onArchive(!archived))}>
              {archived ? 'Unarchive run' : 'Archive run'}
            </button>
          ) : null}
          {onDelete ? (
            <button
              type="button"
              role="menuitem"
              disabled={going}
              title={going ? 'Stop the run first' : undefined}
              onClick={choose(() => {
                setError('');
                setAsking(true);
              })}
            >
              Delete run
            </button>
          ) : null}
        </div>
      ) : null}
      {asking
        ? createPortal(
            <div className="confirm-back" onKeyDown={(event) => event.key === 'Escape' && setAsking(false)}>
              <div className="card confirm" role="alertdialog" aria-modal="true" aria-label="Delete this run?">
                <h2>Delete this run?</h2>
                <p>
                  This permanently removes its conversation, run journal and attached files. Test cases, bugs, reports,
                  branches and tickets stay.
                </p>
                {error ? (
                  <p role="alert" className="note error">
                    {error}
                  </p>
                ) : null}
                <div className="confirm-actions">
                  <button type="button" className="file" autoFocus onClick={() => setAsking(false)}>
                    Cancel
                  </button>
                  <button type="button" className="file danger" disabled={deleting} onClick={() => void remove()}>
                    Delete run
                  </button>
                </div>
              </div>
            </div>,
            document.body,
          )
        : null}
    </div>
  );
}
