import { useRef, useState, type ClipboardEvent, type DragEvent, type FormEvent, type KeyboardEvent } from 'react';
import type { Upload } from './api';

const MAX_FILES = 5;
const MAX_FILE = 5 * 1024 * 1024;
const MAX_TOTAL = 10 * 1024 * 1024;
const ACCEPT = '.png,.jpg,.jpeg,.gif,.webp,.pdf,.md,.txt,.json,.csv,.log,.yaml,.yml';

const read = (file: File): Promise<Upload> =>
  new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve({ name: file.name, data: String(reader.result).replace(/^[^,]*,/, '') });
    reader.onerror = () => reject(new Error(`${file.name} cannot be read.`));
    reader.readAsDataURL(file);
  });

interface RunInputProps {
  disabled: boolean;
  /** A message into a started run: the whole text goes as it is, and nothing is split into notes. */
  reply?: boolean;
  /** What the empty box of a reply says. */
  placeholder?: string;
  /** Only text can be sent now: no files are taken. */
  noFiles?: boolean;
  /** Rejects when the run did not start: the text and the files then stay. */
  onSend: (args: string, notes: string, files: Upload[]) => Promise<boolean>;
}

export function RunInput({ disabled, reply = false, placeholder = 'Write a message…', noFiles = false, onSend }: RunInputProps) {
  const action = reply ? 'Send' : 'Start';
  const [draft, setDraft] = useState('');
  const [files, setFiles] = useState<File[]>([]);
  const [problem, setProblem] = useState('');
  const picker = useRef<HTMLInputElement>(null);
  const ready = !disabled && draft.trim() !== '';

  const add = (given: File[]) => {
    if (noFiles) {
      setProblem('Files can be attached when the phase has ended.');
      return;
    }
    const all = [...files, ...given];
    if (all.length > MAX_FILES) setProblem(`At most ${MAX_FILES} files.`);
    else if (all.some((file) => file.size > MAX_FILE)) setProblem('A file can be 5 MB at most.');
    else if (all.reduce((sum, file) => sum + file.size, 0) > MAX_TOTAL) setProblem('The files can be 10 MB together.');
    else {
      setProblem('');
      setFiles(all);
    }
  };

  const send = async () => {
    if (!ready) return;
    // The first line is the command's arguments; what follows is notes for the run.
    const [args = '', ...rest] = reply ? [draft.trim()] : draft.trim().split('\n');
    let uploads: Upload[];
    try {
      uploads = await Promise.all(files.map(read));
    } catch (failure) {
      setProblem((failure as Error).message);
      return;
    }
    if (await onSend(args.trim(), rest.join('\n').trim(), uploads)) {
      setDraft('');
      setFiles([]);
    }
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void send();
  };

  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    void send();
  };

  const onPaste = (event: ClipboardEvent) => {
    const pasted = [...event.clipboardData.files];
    if (pasted.length === 0) return;
    event.preventDefault();
    add(pasted);
  };

  const onDrop = (event: DragEvent) => {
    event.preventDefault();
    add([...event.dataTransfer.files]);
  };

  return (
    <form className="composer" onSubmit={submit} onDrop={onDrop} onDragOver={(event) => event.preventDefault()}>
      <textarea
        aria-label={reply ? 'Message' : 'Run arguments'}
        placeholder={reply ? placeholder : 'Test PROJ-12 on local in web, the change is in <pull request link>'}
        rows={reply ? 2 : 4}
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
        onKeyDown={onKeyDown}
        onPaste={onPaste}
      />
      {files.length > 0 ? (
        <ul aria-label="Attached files">
          {files.map((file, index) => (
            <li key={`${file.name} ${index}`}>
              <span>{file.name}</span>
              <button
                type="button"
                aria-label={`Remove ${file.name}`}
                onClick={() => setFiles(files.filter((_, other) => other !== index))}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      {problem ? (
        <p role="alert" className="problem">
          {problem}
        </p>
      ) : null}
      <div className="bar">
        <p>{reply ? 'Enter — send, Shift+Enter — new line' : 'Enter — start, Shift+Enter — new line for notes'}</p>
        <input
          ref={picker}
          type="file"
          hidden
          multiple
          accept={ACCEPT}
          aria-label="Files"
          onChange={(event) => {
            add([...(event.target.files ?? [])]);
            event.target.value = '';
          }}
        />
        <button type="button" className="attach" aria-label="Attach files" disabled={noFiles} onClick={() => picker.current?.click()}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M14 3H6v18h12V7zM14 3v4h4M12 11v6M9 14h6" />
          </svg>
        </button>
        <button className="primary send" aria-label={action} title={action} disabled={!ready}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M12 20V5M6 11l6-6 6 6" />
          </svg>
        </button>
      </div>
    </form>
  );
}
