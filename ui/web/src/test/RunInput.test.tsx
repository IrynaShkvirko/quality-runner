import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { RunInput } from '../RunInput';

afterEach(cleanup);

const pick = (files: File[]) => fireEvent.change(screen.getByLabelText('Files'), { target: { files } });

describe('RunInput', () => {
  it('sends the first line as arguments, the rest as notes, with the files', async () => {
    const onSend = vi.fn(async () => true);
    render(<RunInput disabled={false} onSend={onSend} />);

    const box = screen.getByLabelText('Run arguments') as HTMLTextAreaElement;
    fireEvent.change(box, { target: { value: 'Promo web\nonly the discount field' } });
    pick([new File(['hi'], 'spec.txt'), new File(['x'], 'other.txt')]);
    fireEvent.click(screen.getByRole('button', { name: 'Remove other.txt' }));
    fireEvent.keyDown(box, { key: 'Enter' });

    await waitFor(() => expect(box.value).toBe(''));
    expect(onSend).toHaveBeenCalledWith('Promo web', 'only the discount field', [{ name: 'spec.txt', data: 'aGk=' }]);
    expect(screen.queryByText('spec.txt')).toBeNull();
  });

  it('sends a message into a started run whole', async () => {
    const onSend = vi.fn(async () => true);
    render(<RunInput reply disabled={false} onSend={onSend} />);

    fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'Keep the data\nand file BUG-1' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send' }));

    await waitFor(() => expect(onSend).toHaveBeenCalledWith('Keep the data\nand file BUG-1', '', []));
  });

  it('refuses too many files and keeps the text when the run does not start', async () => {
    const onSend = vi.fn(async () => false);
    render(<RunInput disabled={false} onSend={onSend} />);

    pick(Array.from({ length: 6 }, (_, number) => new File(['a'], `${number}.txt`)));
    expect(screen.getByRole('alert').textContent).toBe('At most 5 files.');
    const box = screen.getByLabelText('Run arguments') as HTMLTextAreaElement;
    fireEvent.change(box, { target: { value: 'Promo' } });
    fireEvent.click(screen.getByRole('button', { name: 'Start' }));

    await waitFor(() => expect(onSend).toHaveBeenCalled());
    expect(box.value).toBe('Promo');
  });
});
