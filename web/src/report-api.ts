export interface Workspace { id: string; name: string; is_demo: boolean; role: string }
export interface Profile { user_id: string; display_name: string; workspaces: Workspace[] }
export interface Campaign {
  id: string; title: string; description: string; issue_type: string; status: string;
  supporter_count: number; is_member: boolean; photo_ids: string[]; latitude: number | null;
  longitude: number | null; permitted_actions: string[];
}
export interface Summary { id: string; title: string; status: string; supporter_count: number }
export interface ReportInput {
  workspace_id: string; title: string; description: string; issue_type: string;
  latitude: number; longitude: number; photo_id: string;
}

export class ApiError extends Error {
  constructor(public status: number) {
    super(status === 401 ? 'Your session expired. Sign in again.' : status === 403 ?
      'You do not have access to this workspace.' : status === 409 ?
      'This request conflicts with a saved report. Retry the original request or start again.' :
      'The request could not be completed. Your unsaved fields have been kept.');
  }
}

async function request<T>(path: string, token: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set('Authorization', `Bearer ${token}`);
  headers.set('Accept', 'application/json');
  const response = await fetch('/api/v1' + path, { ...options, headers, credentials: 'omit' });
  if (!response.ok) throw new ApiError(response.status);
  return response.json() as Promise<T>;
}

export function getProfile(token: string): Promise<Profile> { return request('/me', token); }
export async function uploadPhoto(token: string, workspaceId: string, file: File): Promise<string> {
  const body = new FormData(); body.append('file', file);
  const photo = await request<{ photo_id: string; state: string }>(
    '/photos?workspace_id=' + encodeURIComponent(workspaceId), token, { method: 'POST', body });
  if (typeof photo.photo_id !== 'string' || photo.state !== 'ready') throw new Error('Photo is not ready.');
  return photo.photo_id;
}
export function createReport(token: string, report: ReportInput, key: string): Promise<Campaign> {
  return request('/campaigns', token, { method: 'POST', headers: { 'Content-Type': 'application/json', 'Idempotency-Key': key }, body: JSON.stringify(report) });
}
export function getReport(token: string, id: string): Promise<Campaign> {
  return request('/campaigns/' + encodeURIComponent(id), token);
}
export async function getPhoto(token: string, id: string): Promise<Blob> {
  const response = await fetch('/api/v1/photos/' + encodeURIComponent(id), {
    headers: { Authorization: `Bearer ${token}`, Accept: 'image/jpeg' }, credentials: 'omit',
  });
  if (!response.ok) throw new ApiError(response.status);
  return response.blob();
}
export function joinReport(token: string, id: string): Promise<Campaign> {
  return request('/campaigns/' + encodeURIComponent(id) + '/join', token, { method: 'POST' });
}
export function findReports(token: string, workspaceId: string, latitude: number, longitude: number, cursor?: string): Promise<{ items: Summary[]; next_cursor: string | null }> {
  const query = new URLSearchParams({ workspace_id: workspaceId, latitude: String(latitude), longitude: String(longitude), radius: '1000' });
  if (cursor) query.set('cursor', cursor);
  return request('/campaigns/nearby?' + query, token);
}
