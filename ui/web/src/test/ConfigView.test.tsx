import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import type { Settings } from '../api';
import { ConfigView } from '../ConfigView';

afterEach(cleanup);

const settings: Settings = {
  path: '/work/quality-runner.toml',
  error: '',
  problems: ['pricing.as_of is not a date'],
  limits: [['pricing.budget_per_run', '5 USD', 'Allowed for one run']],
  web: [['Runs at once', '1']],
  sections: [{ name: 'project', rows: [{ key: 'language', value: 'en', set: false }] }],
};

describe('ConfigView', () => {
  it('shows the limits, the problems and which values are defaults', async () => {
    render(<ConfigView read={async () => settings} />);

    expect(await screen.findByText('5 USD')).toBeTruthy();
    expect(screen.getByRole('alert').textContent).toContain('pricing.as_of');
    expect(screen.getByText('default')).toBeTruthy();
    expect(screen.getByRole('row', { name: /Runs at once/ }).textContent).toBe('Runs at once1');
  });

  it('says why the file cannot be read', async () => {
    render(<ConfigView read={async () => ({ ...settings, error: 'cannot parse', problems: [] })} />);

    expect((await screen.findByRole('alert')).textContent).toBe('cannot parse');
    expect(screen.queryByRole('table')).toBeNull();
  });
});
