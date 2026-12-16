import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import ReportingPanel from './ReportingPanel';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const workspace = { id: 'demo-workspace', name: 'Demo', is_demo: true, role: 'citizen' };
const saved = { id: 'saved-id', title: 'Broken road', description: 'Synthetic pothole', status: 'open', supporter_count: 1, is_member: true, photo_ids: [], permitted_actions: [] };

async function fillReport() {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText('Title'), 'Broken road');
  await user.type(screen.getByLabelText('Description'), 'Synthetic pothole');
  await user.type(screen.getByLabelText('Latitude', { exact: true }), '19.1');
  await user.type(screen.getByLabelText('Longitude', { exact: true }), '72.85');
  await user.upload(screen.getByLabelText('Evidence photo'), new File(['fixture'], 'test.png', { type: 'image/png' }));
  expect((screen.getByRole('form', { name: 'Create report' }) as HTMLFormElement).checkValidity()).toBe(true);
  return user;
}

it('retries the same saved request and reuses its uploaded photo after a lost response', async () => {
  let creates = 0;
  const sent: RequestInit[] = [];
  const fetchMock = vi.fn(async (path: string, options: RequestInit) => {
    if (path.startsWith('/api/v1/photos?')) return { ok: true, json: async () => ({ photo_id: 'photo-id', state: 'ready' }) };
    if (path === '/api/v1/campaigns') {
      sent.push(options); creates++;
      if (creates === 1) throw new Error('Connection lost');
      return { ok: true, json: async () => saved };
    }
    throw new Error('Unexpected path');
  });
  vi.stubGlobal('fetch', fetchMock);
  render(<ReportingPanel token="TEST_TOKEN" workspace={workspace} reportingEnabled />);
  const user = await fillReport();
  await user.click(screen.getByRole('button', { name: /^Save report$/ }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Connection lost');
  expect(screen.getByLabelText('Title')).toBeDisabled();
  await user.click(screen.getByRole('button', { name: 'Retry saving report' }));
  expect(await screen.findByRole('article', { name: 'Report details' })).toHaveTextContent('Broken road');
  expect(new Headers(sent[0].headers).get('Idempotency-Key')).toBe(new Headers(sent[1].headers).get('Idempotency-Key'));
  expect(sent[0].body).toBe(sent[1].body);
  expect(fetchMock.mock.calls.filter(([path]) => path.startsWith('/api/v1/photos?'))).toHaveLength(1);
});

it('keeps a failed form and never displays a false saved report', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 403 }));
  render(<ReportingPanel token="TEST_TOKEN" workspace={workspace} reportingEnabled />);
  const user = await fillReport();
  await user.click(screen.getByRole('button', { name: /^Save report$/ }));
  expect(await screen.findByRole('alert')).toHaveTextContent('do not have access');
  expect(screen.getByLabelText('Title')).toHaveValue('Broken road');
  expect(screen.getByLabelText('Title')).toBeEnabled();
  expect(screen.queryByRole('article', { name: 'Report details' })).not.toBeInTheDocument();
});

it('allows correction after a definitive image rejection without discarding the draft', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 422 }));
  render(<ReportingPanel token="TEST_TOKEN" workspace={workspace} reportingEnabled />);
  const user = await fillReport();
  await user.click(screen.getByRole('button', { name: /^Save report$/ }));
  await screen.findByRole('alert');
  expect(screen.getByLabelText('Title')).toBeEnabled();
  expect(screen.getByLabelText('Title')).toHaveValue('Broken road');
  expect(screen.getByLabelText('Description')).toHaveValue('Synthetic pothole');
  expect(screen.getByLabelText('Evidence photo')).toBeEnabled();
});

it('can search and support an actual returned report', async () => {
  const fetchMock = vi.fn(async (path: string) => ({ ok: true, json: async () => path.includes('/nearby?') ?
    { items: [{ ...saved, supporter_count: 2 }], next_cursor: null } : path.endsWith('/join') ?
      { ...saved, supporter_count: 3 } : { ...saved, is_member: false, supporter_count: 2, permitted_actions: ['join'] } }));
  vi.stubGlobal('fetch', fetchMock);
  render(<ReportingPanel token="TEST_TOKEN" workspace={workspace} reportingEnabled={false} />);
  const user = userEvent.setup();
  await user.type(screen.getByLabelText('Search latitude'), '19.1');
  await user.type(screen.getByLabelText('Search longitude'), '72.85');
  await user.click(screen.getByRole('button', { name: 'Find reports' }));
  await user.click(await screen.findByRole('button', { name: 'View report' }));
  await user.click(await screen.findByRole('button', { name: 'Support this report' }));
  await waitFor(() => expect(screen.getByRole('article', { name: 'Report details' })).toHaveTextContent('3 supporters'));
  expect(screen.getByText('You are following this report.')).toBeInTheDocument();
});

it('submits the demo sample with the documented coordinates', async () => {
  const calls: RequestInit[] = [];
  vi.stubGlobal('fetch', vi.fn(async (path: string, options: RequestInit) => {
    if (path.startsWith('/api/v1/photos?')) return { ok: true, json: async () => ({ photo_id: 'synthetic-photo', state: 'ready' }) };
    calls.push(options); return { ok: true, json: async () => saved };
  }));
  render(<ReportingPanel token="TEST_TOKEN" workspace={workspace} reportingEnabled demo />);
  const user = userEvent.setup();
  await user.type(screen.getByLabelText('Title'), 'Demo pothole');
  await user.type(screen.getByLabelText('Description'), 'Synthetic road damage');
  await user.click(screen.getByRole('button', { name: 'Save report' }));
  await screen.findByRole('article', { name: 'Report details' });
  const payload = JSON.parse(String(calls[0].body));
  expect(payload.latitude).toBe(12.9716);
  expect(payload.longitude).toBe(77.5946);
  expect(payload.photo_id).toBe('synthetic-photo');
});
