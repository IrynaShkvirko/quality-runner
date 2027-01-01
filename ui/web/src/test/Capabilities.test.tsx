import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { Capabilities } from '../Capabilities';

afterEach(cleanup);

describe('Capabilities', () => {
  it('lists each kind with its facts, and says when there is none', async () => {
    render(
      <Capabilities
        read={async () => ({
          skills: [{ name: 'quality-runner', description: 'QA workflow', facts: [['Version', '0.5.1']] }],
          agents: [],
          guards: [],
        })}
      />,
    );

    expect(await screen.findByText('quality-runner')).toBeTruthy();
    expect(screen.getAllByRole('columnheader').map((name) => name.textContent)).toEqual(['Name', 'What it does', 'Version']);
    expect(screen.getByRole('row', { name: /quality-runner/ }).textContent).toBe('quality-runnerQA workflow0.5.1');
    expect(screen.getAllByText('None found.')).toHaveLength(2);
  });
});
