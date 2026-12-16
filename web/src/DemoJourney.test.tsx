import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import DemoJourney from './DemoJourney';

const workspace = { id: 'w', name: 'Demo', is_demo: true, role: 'citizen' };
const item = { id: 'c', title: 'Test crossing', status: 'open', issue_type: 'pothole', created_at: new Date().toISOString(), latitude: 12.9716, longitude: 77.5946, supporter_count: 7, distance_m: 83, is_member: false, can_confirm: false };
const area = { items: [item], matches: [item], active: 1, resolved: 0, mean_response_seconds: null };
const reply = (value: unknown) => ({ ok: true, json: async () => value });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it('shows computed distance and requires a decision before uploading', async () => {
  const fetch = vi.fn(async () => reply(area));
  vi.stubGlobal('fetch', fetch);
  render(<DemoJourney token="demo" workspace={workspace} />);
  expect(await screen.findByText('83 metres away')).toBeInTheDocument();
  expect(screen.queryByLabelText('Before photo')).toBeNull();
  await userEvent.click(screen.getByText('Report separately'));
  expect(screen.getByLabelText('Before photo')).toBeInTheDocument();
  expect(fetch).toHaveBeenCalledTimes(1);
});

it('allows submission directly when there is no match', async () => {
  const paths: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (path: string) => {
    paths.push(path);
    if (path.includes('/area?')) return reply({ ...area, matches: [] });
    if (path.includes('/photos?')) return reply({ photo_id: 'photo', state: 'ready' });
    return reply({ ...item, photo_ids: [], is_member: true });
  }));
  render(<DemoJourney token="demo" workspace={workspace} />);
  await screen.findByText(/Duplicate check complete/);
  await userEvent.click(screen.getByText('Use synthetic sample photo'));
  await userEvent.click(screen.getByText('Submit report'));
  expect(await screen.findByText('Simulate acknowledgement')).toBeInTheDocument();
  expect(paths.filter(path => path === '/api/v1/campaigns')).toHaveLength(1);
});

it('pauses submission when the location query fails', async () => {
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')));
  render(<DemoJourney token="demo" workspace={workspace} />);
  expect(await screen.findByRole('alert')).toHaveTextContent('Submission is paused');
  await userEvent.click(screen.getByText('Use synthetic sample photo'));
  expect(screen.getByText('Submit report')).toBeDisabled();
});
