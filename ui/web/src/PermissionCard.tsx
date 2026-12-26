/*
 * One tool call that waits for you: what it would do, shown whole, and Allow or Deny.
 *
 * Adapted from jarvis-agent, `web/src/features/chat/messages/PermissionCard.tsx` at commit 741cd75,
 * Copyright (c) 2026 Ivan Lapa, MIT License.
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
  disabled: boolean;
  onDecide: (allow: boolean) => void;
}

export function PermissionCard({ request, disabled, onDecide }: PermissionCardProps) {
  return (
    <article className="question" aria-label={`Permission request for ${request.tool}`}>
      <h2>Permission request · {request.tool}</h2>
      <dl className="asked">
        {Object.entries(request.input).map(([name, value]) => (
          <div key={name}>
            <dt>{shown(name)}</dt>
            <dd>{shown(value)}</dd>
          </div>
        ))}
      </dl>
      <div className="question-options">
        <button type="button" className="primary next" disabled={disabled} onClick={() => onDecide(true)}>
          Allow once
        </button>
        <button type="button" className="secondary" disabled={disabled} onClick={() => onDecide(false)}>
          Deny
        </button>
      </div>
    </article>
  );
}
