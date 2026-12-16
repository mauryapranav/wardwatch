export interface WorkspaceStatus {
  stage: string;
  reporting_enabled: boolean;
  analysis_enabled: boolean;
}

export async function getWorkspaceStatus(signal: AbortSignal): Promise<WorkspaceStatus> {
  const response = await fetch('/api/v1/status', { signal, headers: { Accept: 'application/json' } });
  if (!response.ok) throw new Error('Workspace unavailable');
  const data: unknown = await response.json();
  if (typeof data !== 'object' || data === null ||
      !('stage' in data) || typeof data.stage !== 'string' ||
      !('reporting_enabled' in data) || typeof data.reporting_enabled !== 'boolean' ||
      !('analysis_enabled' in data) || typeof data.analysis_enabled !== 'boolean') {
    throw new Error('Unexpected workspace response');
  }
  return data as WorkspaceStatus;
}
