import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Launch } from '../api';
import { RunHeader } from '../RunHeader';

const launch: Launch = {
  id: 'a', command: 'run', state: 'running', message: '', resume: 'claude --resume a', run: 'r1',
  name: 'KEY-4 · Dashboard', project: 'test-blog',
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('RunHeader', () => {
  it('names the project and run, and has the console, panel switch and menu', () => {
    const open = vi.fn();
    const console = vi.fn();
    const stop = vi.fn();
    const toggle = vi.fn();
    render(<RunHeader launch={launch} panel={{ shown: true, toggle }} onOpen={open} onConsole={console} onStop={stop} />);

    expect(screen.getByText('test-blog')).toBeTruthy();
    expect(screen.getByRole('heading').textContent).toBe('KEY-4 · Dashboard');
    fireEvent.click(screen.getByRole('button', { name: 'KEY-4 →' }));
    fireEvent.click(screen.getByRole('button', { name: 'Open console' }));
    fireEvent.click(screen.getByRole('button', { name: 'Side panel' }));
    fireEvent.click(screen.getByRole('button', { name: 'More actions' }));
    fireEvent.click(screen.getByRole('menuitem', { name: 'Stop run' }));

    expect(open).toHaveBeenCalledWith('r1');
    expect([console, toggle, stop].map((call) => call.mock.calls.length)).toEqual([1, 1, 1]);
    expect(screen.queryByRole('menu')).toBeNull();
  });

  it('copies the terminal command, or says that the browser did not allow it', async () => {
    const writeText = vi.fn().mockResolvedValueOnce(undefined).mockRejectedValueOnce(new Error('denied'));
    vi.stubGlobal('navigator', { clipboard: { writeText } });
    render(<RunHeader launch={launch} onStop={vi.fn()} />);
    const copy = () => {
      fireEvent.click(screen.getByRole('button', { name: 'More actions' }));
      fireEvent.click(screen.getByRole('menuitem', { name: 'Copy terminal command' }));
    };

    copy();
    expect(await screen.findByText('Command copied')).toBeTruthy();
    expect(writeText).toHaveBeenCalledWith('claude --resume a');
    copy();
    expect(await screen.findByText('The browser did not allow copying')).toBeTruthy();
  });
});

describe('RunMenu actions', () => {
  it('archives, and deletes only after the question is answered', async () => {
    const archive = vi.fn();
    const remove = vi.fn().mockRejectedValueOnce(new Error('stop the run first')).mockResolvedValue(undefined);
    render(<RunHeader launch={{ ...launch, state: 'finished' }} onStop={vi.fn()} onArchive={archive} onDelete={remove} />);
    const more = () => fireEvent.click(screen.getByRole('button', { name: 'More actions' }));

    more();
    fireEvent.click(screen.getByRole('menuitem', { name: 'Archive run' }));
    expect(archive).toHaveBeenCalledWith(true);

    more();
    fireEvent.click(screen.getByRole('menuitem', { name: 'Delete run' }));
    expect(remove).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Delete run' }));
    expect((await screen.findByRole('alert')).textContent).toBe('stop the run first');
    fireEvent.click(screen.getByRole('button', { name: 'Delete run' }));
    await vi.waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull());
  });

  it('does not offer to delete a run that is going', () => {
    render(<RunHeader launch={launch} onStop={vi.fn()} onDelete={vi.fn()} />);
    fireEvent.click(screen.getByRole('button', { name: 'More actions' }));

    expect((screen.getByRole('menuitem', { name: 'Delete run' }) as HTMLButtonElement).disabled).toBe(true);
  });
});
