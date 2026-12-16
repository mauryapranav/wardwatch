import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import App from './App';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it('shows real service status and never pretends reports can be submitted', async () => {
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({
    stage: 'foundation', reporting_enabled: false, analysis_enabled: false,
  }) });
  vi.stubGlobal('fetch', fetchMock);
  render(<App />);
  expect(await screen.findByText('Service connected')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Report an issue' })).toBeDisabled();
  expect(screen.getByText(/reporting is not available yet/i)).toBeInTheDocument();
  expect(await screen.findByText('Sign-in is not configured for this preview.')).toBeInTheDocument();
  expect(fetchMock).toHaveBeenCalledTimes(2);
});

it('shows an accessible connection failure and can retry', async () => {
  const fetchMock = vi.fn().mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce({
    ok: true, json: async () => ({ stage: 'foundation', reporting_enabled: false, analysis_enabled: false }),
  }).mockResolvedValue({ ok: true, json: async () => ({ configured: false }) });
  vi.stubGlobal('fetch', fetchMock);
  render(<App />);
  expect(await screen.findByRole('alert')).toHaveTextContent('could not connect');
  await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
  expect(await screen.findByText('Service connected')).toBeInTheDocument();
});

it('rejects a malformed successful response instead of showing a false healthy state', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ status: 'healthy' }) }));
  render(<App />);
  expect(await screen.findByRole('alert')).toBeInTheDocument();
  expect(screen.queryByText('Service connected')).not.toBeInTheDocument();
});
