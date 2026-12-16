import { useEffect, useState } from 'react';
import { getWorkspaceStatus, type WorkspaceStatus } from './api';
import IdentityPanel from './IdentityPanel';

type Connection = 'checking' | 'connected' | 'failed';

export default function App() {
  const [connection, setConnection] = useState<Connection>('checking');
  const [attempt, setAttempt] = useState(0);
  const [workspaceStatus, setWorkspaceStatus] = useState<WorkspaceStatus | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setConnection('checking');
    getWorkspaceStatus(controller.signal)
      .then(status => { if (!controller.signal.aborted) { setWorkspaceStatus(status); setConnection('connected'); } })
      .catch(() => { if (!controller.signal.aborted) setConnection('failed'); });
    return () => controller.abort();
  }, [attempt]);

  const demo = workspaceStatus?.stage === 'demo';
  return (
    <div className="app-shell">
      <header className="header">
        <a className="brand" href="/" aria-label="WardWatch home"><span className="brand-mark">W</span>WardWatch</a>
        <span className="demo-label">{demo ? 'Local demo / Synthetic data only' : 'Personal project / Development preview'}</span>
      </header>
      <main>
        {!demo && <><section className="hero" aria-labelledby="hero-title">
          <p className="eyebrow">A clearer path from report to repair</p>
          <h1 id="hero-title">Local issues.<br /><span>Visible progress.</span></h1>
          <p className="intro">Report with evidence, find neighbours facing the same issue, and follow each repair through review.</p>
          {workspaceStatus?.reporting_enabled ? <a className="primary-button" href="#workspace">Report an issue</a> : <button className="primary-button" disabled>Report an issue</button>}
          <p className="availability">{workspaceStatus?.reporting_enabled ? 'Sign in to save a report with evidence in your workspace.' : 'Reporting is not available yet. Sign-in, database and private photo storage must be connected.'}</p>
        </section>
        <section className="workspace-status" aria-labelledby="status-title">
          <div><p className="eyebrow">Workspace status</p><h2 id="status-title">Building a reliable foundation</h2></div>
          <div aria-live="polite" className="connection">
            {connection === 'checking' && <p>Connecting to the service…</p>}
            {connection === 'connected' && <p className="connected">Service connected</p>}
            {connection === 'failed' && <div role="alert"><p>We could not connect to the service.</p><button onClick={() => setAttempt((value) => value + 1)}>Try again</button></div>}
          </div>
        </section>
        </>}
        {connection === 'connected' && <IdentityPanel reportingEnabled={workspaceStatus?.reporting_enabled ?? false} />}
        {!demo && <section className="feature-grid" aria-label="Planned reporting workflow">
          <article><span className="step-number">01</span><h2>Evidence first</h2><p>Attach a photo and a location so an issue can be understood and reviewed.</p><span className="planned">{workspaceStatus?.reporting_enabled ? 'Available after sign-in' : 'Requires configuration'}</span></article>
          <article><span className="step-number">02</span><h2>A shared local view</h2><p>Find related reports and support an existing issue instead of creating another copy.</p><span className="planned">{workspaceStatus?.reporting_enabled ? 'Available after sign-in' : 'Requires configuration'}</span></article>
          <article><span className="step-number">03</span><h2>People make the decision</h2><p>AI will help organise the evidence. A reviewer will confirm important actions.</p><span className="planned">In development</span></article>
        </section>}
      </main>
      <footer>WardWatch is a personal prototype. It is not an official municipal reporting service.</footer>
    </div>
  );
}
