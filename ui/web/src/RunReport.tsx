import { Markdown } from './components/Markdown';

/** The lines a script prints under a gate report: kept, but folded away. */
const TECHNICAL = /^(Context (freshness|gaps)|Tokens|Security):/;
/** Fixed lines that Markdown would otherwise run into the line above. */
const OWN_LINE = /^(Security backlog|Module matrix|Details):/;
/** A budget warning, or a security count above zero. */
const WARNING = /[⚠⛔]|(quarantined|code suspects|blocked hosts|blocked commands) [1-9]/i;

/** A label with a lower-case word after it. A word such as `iPhone` or `tc-file` is left as written. */
const AFTER_LABEL =
  /^(\s*(?:(?:[-*]|\d+\.)\s+)?(?:\*\*[^*]+:\*\*|(?:Details|Context freshness|Context gaps|Security backlog|Security|Module matrix|Tokens):)\s+)([a-z])(?=[a-z]*(?:[\s.,;:]|$))/;

export const capital = (line: string): string =>
  line.replace(AFTER_LABEL, (_, label: string, letter: string) => label + letter.toUpperCase());

/** `note §6` reads as `note, section 6`: earlier runs wrote the sign. */
export const spelled = (line: string): string =>
  line.replace(/\b([Nn]ote) §(?=\d)/g, '$1, section ').replace(/§(?=\d)/g, 'section ');

/** The `NEXT` line written for a terminal: the next phase and the command to type. */
const BY_HAND = /^\*\*NEXT:\*\*\s*(?:Next\s+)?([A-Z][a-z]+)\b.*\/quality-runner\b.*\bfresh session\b.*$/;

/** Here the next phase starts with a button, so a session that wrote the terminal's line is put right. */
export const byButton = (line: string): string => line.replace(BY_HAND, '**NEXT:** $1. Press **Start next phase** to go on.');

/** The report without the line that only asks `question`, which the decision card asks itself. A line that says more
 * than the question stays. */
export function unasked(message: string, question: string): string {
  const plain = (line: string) => line.replace(/\*\*/g, '').replace(/^\s*Decision:/i, '').trim().toLowerCase();
  const asked = plain(question);
  return message
    .split('\n')
    .filter((line) => !asked || plain(line) !== asked)
    .join('\n')
    .trim();
}

/** The message a session ended with. */
export function RunReport({ message }: { message: string }) {
  const lines = message.split('\n').map(spelled).map(byButton).map(capital).flatMap((line) => (OWN_LINE.test(line) ? ['', line] : [line]));
  const first = lines.findIndex((line) => TECHNICAL.test(line));
  if (first < 0) return <Markdown>{lines.join('\n')}</Markdown>;
  const technical = lines.filter((line) => TECHNICAL.test(line));
  const after = lines.slice(first).filter((line) => !TECHNICAL.test(line));
  return (
    <>
      <Markdown>{lines.slice(0, first).join('\n')}</Markdown>
      <details className="run-details">
        <summary>Run details{technical.some((line) => WARNING.test(line)) ? ' · ⚠ check' : ''}</summary>
        {technical.map((line, index) => (
          <p key={index}>{line}</p>
        ))}
      </details>
      <Markdown>{after.join('\n')}</Markdown>
    </>
  );
}
