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
    expect(screen.getByText('Version: 0.5.1')).toBeTruthy();
    expect(screen.getAllByText('None found.')).toHaveLength(2);
  });
});
