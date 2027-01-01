/*
 * The live feed, `GET /api/stream`. Read with `fetch`, not `EventSource`: the token goes in a header, never in a URL.
 */
export interface FeedHandlers {
  /** Connected, also after a break: what changed meanwhile was not reported. */
  onLive: () => void;
  onChange: () => void;
  /** Only the started run moved on: no file changed. */
  onLaunch: () => void;
  onLost: () => void;
  /** The token is no longer accepted: the server was started again. The feed stops. */
  onRefused: () => void;
}

const FIRST_RETRY = 1_000;
const LAST_RETRY = 10_000;
/** The server writes every 15 seconds, so a longer silence means the connection is dead. */
const SILENCE = 40_000;

function onlyLaunch(message: string): boolean {
  const data = message.split('\ndata: ')[1] ?? '{}';
  const change = JSON.parse(data) as { launch?: boolean; documents?: boolean; runs?: string[] };
  return change.launch === true && !change.documents && !change.runs?.length;
}

/** Follows the feed until the returned function is called. */
export function followChanges(token: string, handlers: FeedHandlers): () => void {
  let stopped = false;
  let connection = new AbortController();

  const listen = async (body: ReadableStream<Uint8Array>, heard: () => void) => {
    const reader = body.getReader();
    const decoder = new TextDecoder();
    let text = '';
    for (;;) {
      const { done, value } = await reader.read();
      if (done || stopped) return;
      heard();
      const messages = (text + decoder.decode(value, { stream: true })).split('\n\n');
      text = messages.pop()!;
      const changes = messages.filter((message) => message.startsWith('event: change'));
      if (!changes.length) continue;
      if (changes.every(onlyLaunch)) handlers.onLaunch();
      else handlers.onChange();
    }
  };

  const follow = async () => {
    let wait = FIRST_RETRY;
    while (!stopped) {
      connection = new AbortController();
      const { signal } = connection;
      let watchdog: ReturnType<typeof setTimeout> | undefined;
      const heard = () => {
        clearTimeout(watchdog);
        watchdog = setTimeout(() => connection.abort(), SILENCE);
      };
      try {
        heard();
        const response = await fetch('/api/stream', { headers: { Authorization: `Bearer ${token}` }, signal });
        if (stopped) return;
        if (response.status === 401) {
          handlers.onRefused();
          return;
        }
        if (response.ok && response.body) {
          wait = FIRST_RETRY;
          handlers.onLive();
          await listen(response.body, heard);
        }
      } catch {
        // The server is down or the connection broke: try again below.
      } finally {
        clearTimeout(watchdog);
      }
      if (stopped) return;
      handlers.onLost();
      await new Promise((resolve) => setTimeout(resolve, wait));
      wait = Math.min(wait * 2, LAST_RETRY);
    }
  };

  void follow();
  return () => {
    stopped = true;
    connection.abort();
  };
}
