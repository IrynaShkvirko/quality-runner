/*
 * One tool call that waits for you: what it would do, shown whole, and Allow once, Allow all or Deny.
 */
import type { PermissionRequest } from './api';

/** Characters that hide or reorder text would let a command read as another one, so they are spelled out. */
const UNSEEN = /[\u0000-\u0008\u000b-\u001f\u007f-\u009f\u00ad\u061c\u200b-\u200f\u2028-\u202e\u2060-\u2069\ufeff]/g;

const shown = (value: unknown): string =>
  (typeof value === 'string' ? value : JSON.stringify(value, null, 2)).replace(
    UNSEEN,
    (character) => `\\u${character.charCodeAt(0).toString(16).padStart(4, '0')}`,
  );

interface PermissionCardProps {
  request: PermissionRequest;
  /** The phase that asks, '' or missing when the run has none. */
  phase?: string;
  disabled: boolean;
  onDecide: (allow: boolean, all?: boolean) => void;
}

export function PermissionCard({ request, phase, disabled, onDecide }: PermissionCardProps) {
  return (
    <article className="question decision" aria-label={`Permission request for ${request.tool}`}>
      <p className="decision-head">
        <strong>
          <span aria-hidden="true">● </span>Needs your permission
        </strong>
        {phase ? <span>· {phase}</span> : null}
      </p>
      <h2>Allow this {request.tool} call?</h2>
      <dl className="asked">
        {Object.entries(request.input).map(([name, value]) => (
          <div key={name}>
            <dt>{shown(name)}</dt>
            <dd>{shown(value)}</dd>
          </div>
        ))}
      </dl>
      <div className="decision-actions">
        <button type="button" className="approve" disabled={disabled} onClick={() => onDecide(true)}>
          Allow once
        </button>
        <button type="button" className="secondary" disabled={disabled} onClick={() => onDecide(true, true)}>
          Allow all until {phase ? `${phase} ends` : 'it stops'}
        </button>
        <button type="button" className="secondary" disabled={disabled} onClick={() => onDecide(false)}>
          Deny
        </button>
      </div>
      <p className="muted hint">Allow all covers this and every later request, without asking you.</p>
    </article>
  );
}
