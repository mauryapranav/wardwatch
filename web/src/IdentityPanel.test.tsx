import { act, cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { Session } from '@supabase/supabase-js';
import { afterEach, expect, it, vi } from 'vitest';
import IdentityPanel from './IdentityPanel';

const auth = vi.hoisted(() => ({ session: null as Session | null, listener: undefined as undefined | ((event: string, session: Session | null) => void) }));
vi.mock('@supabase/supabase-js', () => ({ createClient: () => ({ auth: {
  getSession: async () => ({ data: { session: auth.session }, error: null }),
  onAuthStateChange: (listener: typeof auth.listener) => { auth.listener = listener; return { data: { subscription: { unsubscribe() {} } } }; },
  signOut: async () => ({ error: null }), signInWithOAuth: async () => ({ error: null }),
} }) }));
afterEach(() => { cleanup(); vi.unstubAllGlobals(); auth.session = null; auth.listener = undefined; });
const session = (id: string, token: string) => ({ user: { id }, access_token: token }) as Session;
const profile = (id: string) => ({ user_id: id, display_name: id, workspaces: [{ id: 'workspace-' + id, name: 'Workspace ' + id, is_demo: true, role: 'citizen' }] });
const response = (data: unknown) => ({ ok: true, json: async () => data });
const config = { configured: true, supabase_url: 'https://fixture.supabase.co', publishable_key: 'sb_publishable_fixture' };

it('token refresh preserves a pending report key and retries using the refreshed token', async () => {
  auth.session = session('one', 'TOKEN_ONE');
  const creates: RequestInit[] = [];
  const fetchMock = vi.fn(async (path: string, options: RequestInit = {}) => {
    if (path.endsWith('/client-config')) return response(config);
    if (path.endsWith('/me')) return response(profile('one'));
    if (path.includes('/photos?')) return response({ photo_id: 'photo-one', state: 'ready' });
    if (path.endsWith('/campaigns')) {
      creates.push(options);
      if (creates.length === 1) throw new Error('Connection lost');
      return response({ id: 'case', title: 'Broken road', description: 'Synthetic pothole', status: 'open', is_member: true, supporter_count: 1, permitted_actions: [], photo_ids: [] });
    }
    throw new Error('Unexpected request');
  });
  vi.stubGlobal('fetch', fetchMock);
  render(<IdentityPanel reportingEnabled />);
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText('Title'), 'Broken road');
  await user.type(screen.getByLabelText('Description'), 'Synthetic pothole');
  await user.type(screen.getByLabelText('Latitude', { exact: true }), '19.1');
  await user.type(screen.getByLabelText('Longitude', { exact: true }), '72.85');
  await user.upload(screen.getByLabelText('Evidence photo'), new File(['fixture'], 'test.png', { type: 'image/png' }));
  await user.click(screen.getByRole('button', { name: /^Save report$/ }));
  await screen.findByRole('alert');
  await act(async () => { auth.listener?.('TOKEN_REFRESHED', session('one', 'TOKEN_TWO')); });
  expect(screen.getByLabelText('Title')).toHaveValue('Broken road');
  await user.click(screen.getByRole('button', { name: 'Retry saving report' }));
  await screen.findByRole('article', { name: 'Report details' });
  expect(new Headers(creates[0].headers).get('Idempotency-Key')).toBe(new Headers(creates[1].headers).get('Idempotency-Key'));
  expect(new Headers(creates[1].headers).get('Authorization')).toBe('Bearer TOKEN_TWO');
  expect(fetchMock.mock.calls.filter(([path]) => path.includes('/photos?'))).toHaveLength(1);
});

it('switching accounts removes the previous account workspace immediately', async () => {
  auth.session = session('one', 'TOKEN_ONE');
  let finish!: (value: ReturnType<typeof response>) => void;
  const pending = new Promise<ReturnType<typeof response>>(resolve => { finish = resolve; });
  vi.stubGlobal('fetch', vi.fn((path: string, options: RequestInit = {}) => path.endsWith('/client-config') ? Promise.resolve(response(config)) :
    new Headers(options.headers).get('Authorization') === 'Bearer TOKEN_ONE' ? Promise.resolve(response(profile('one'))) : pending));
  render(<IdentityPanel reportingEnabled />);
  await screen.findByDisplayValue('Workspace one (demo)');
  await act(async () => { auth.listener?.('SIGNED_IN', session('two', 'TOKEN_TWO')); });
  expect(screen.queryByDisplayValue('Workspace one (demo)')).not.toBeInTheDocument();
  await act(async () => { finish(response(profile('two'))); });
  expect(await screen.findByDisplayValue('Workspace two (demo)')).toBeInTheDocument();
});

it('sign-out ignores a late profile response from the previous session', async () => {
  auth.session = session('one', 'TOKEN_ONE');
  let finish!: (value: ReturnType<typeof response>) => void;
  const pending = new Promise<ReturnType<typeof response>>(resolve => { finish = resolve; });
  vi.stubGlobal('fetch', vi.fn((path: string) => path.endsWith('/client-config') ? Promise.resolve(response(config)) : pending));
  render(<IdentityPanel reportingEnabled />);
  await userEvent.click(await screen.findByRole('button', { name: 'Sign out' }));
  await act(async () => { finish(response(profile('one'))); });
  await waitFor(() => expect(screen.getByRole('button', { name: 'Continue with Google' })).toBeInTheDocument());
  expect(screen.queryByLabelText('Workspace', { exact: true })).not.toBeInTheDocument();
});

it('selects local demo users and clears the previous user draft when switching', async () => {
  const residents = [{ label: 'Resident A', token: 'DEMO_A' }, { label: 'Resident B', token: 'DEMO_B' }];
  const calls: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (path: string, options: RequestInit = {}) => {
    if (path.endsWith('/client-config')) return response({ configured: false, demo: true, residents });
    const token = new Headers(options.headers).get('Authorization')?.replace('Bearer ', '') ?? '';
    calls.push(token);
    return response({ ...profile(token), workspaces: [{ id: `workspace-${token}`, name: `Workspace ${token}`, is_demo: true, role: 'citizen' }] });
  }));
  render(<IdentityPanel reportingEnabled />);
  const user = userEvent.setup();
  await user.selectOptions(await screen.findByLabelText('Local demo user'), 'DEMO_A');
  await user.type(await screen.findByLabelText('Title'), 'Unsaved draft');
  await user.selectOptions(screen.getByLabelText('Local demo user'), 'DEMO_B');
  expect(await screen.findByDisplayValue('Workspace DEMO_B (demo)')).toBeInTheDocument();
  expect(screen.queryByDisplayValue('Unsaved draft')).not.toBeInTheDocument();
  expect(calls).toEqual(['DEMO_A', 'DEMO_B']);
});

it('uses normal sign-in configuration when demo mode is absent', async () => {
  vi.stubGlobal('fetch', vi.fn(async (path: string) => path.endsWith('/client-config') ? response(config) : response(profile('one'))));
  render(<IdentityPanel reportingEnabled />);
  expect(await screen.findByRole('button', { name: 'Continue with Google' })).toBeInTheDocument();
  expect(screen.queryByLabelText('Local demo user')).not.toBeInTheDocument();
});
