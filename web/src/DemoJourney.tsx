import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { createReport, getPhoto, getReport, joinReport, uploadPhoto, type Campaign, type Workspace } from './report-api';
import { sampleFile } from './demo-sample';
import Neighbourhood from './Neighbourhood';
import './DemoJourney.css';

interface Item { id: string; title: string; issue_type: string; status: string; created_at: string; latitude: number; longitude: number; distance_m: number; supporter_count: number; is_member: boolean; can_confirm: boolean }
interface Area { items: Item[]; matches: Item[]; active: number; resolved: number; mean_response_seconds: number | null }
interface Props { token: string; workspace: Workspace }
const CATEGORIES = ['pothole', 'garbage', 'streetlight', 'water_leak', 'drainage', 'other'];
const label = (s: string) => s === 'open' ? 'Reported' : s === 'repair_submitted' ? 'Awaiting confirmation' : s.replaceAll('_', ' ').replace(/^./, c => c.toUpperCase());

async function api<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers); headers.set('Authorization', `Bearer ${token}`); headers.set('Accept', 'application/json');
  const response = await fetch('/api/v1' + path, { ...init, headers, credentials: 'omit' });
  if (!response.ok) throw new Error(response.status === 409 ? 'This action is not available yet. Refresh the journey and try again.' : 'The request could not be completed.');
  return response.json() as Promise<T>;
}

export default function DemoJourney({ token, workspace }: Props) {
  const [center, setCenter] = useState({ latitude: 12.9716, longitude: 77.5946 });
  const [category, setCategory] = useState('pothole');
  const [area, setArea] = useState<Area | null>(null);
  const [checking, setChecking] = useState(true);
  const [blocked, setBlocked] = useState(true);
  const [error, setError] = useState('');
  const [selected, setSelected] = useState<Item | null>(null);
  const [choice, setChoice] = useState<'separate' | null>(null);
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState<Campaign | null>(null);
  const [detail, setDetail] = useState<Campaign | null>(null);
  const [beforeUrl, setBeforeUrl] = useState<string | null>(null);
  const [afterUrl, setAfterUrl] = useState<string | null>(null);
  const [reportFile, setReportFile] = useState<File | null>(null);
  const [afterFile, setAfterFile] = useState<File | null>(null);
  const generation = useRef(0);
  const inspection = useRef(0);
  const pending = useRef<{ file: File; fields: string; key: string; photo?: string } | null>(null);
  const urls = useRef<string[]>([]);

  const clearImages = useCallback(() => { urls.current.forEach(URL.revokeObjectURL); urls.current = []; setBeforeUrl(null); setAfterUrl(null); }, []);
  useEffect(() => () => { inspection.current++; generation.current++; urls.current.forEach(URL.revokeObjectURL); }, []);
  const loadArea = useCallback(async (lat: number, lng: number, type: string): Promise<Area | null> => {
    const id = ++generation.current; setChecking(true); setBlocked(true); setError(''); setChoice(null);
    const q = new URLSearchParams({ latitude: String(lat), longitude: String(lng), issue_type: type });
    try { const next = await api<Area>('/demo/area?' + q, token); if (generation.current !== id) return null; setArea(next); setBlocked(false); return next; }
    catch { if (generation.current === id) { setArea(null); setError('Nearby duplicate check failed. Submission is paused until it succeeds.'); } return null; }
    finally { if (generation.current === id) setChecking(false); }
  }, [token]);
  useEffect(() => { void loadArea(center.latitude, center.longitude, category); }, [center, category, loadArea]);

  async function inspect(item: Item) {
    const seq = ++inspection.current; setAfterFile(null); setSelected(item); setDetail(null); clearImages(); setError('');
    try { const report = await getReport(token, item.id); if (seq !== inspection.current) return; setDetail(report); if (report.photo_ids[0]) { const blob = await getPhoto(token, report.photo_ids[0]); if (seq !== inspection.current) return; const url = URL.createObjectURL(blob); urls.current.push(url); setBeforeUrl(url); }
      if (report.photo_ids[1]) { const blob = await getPhoto(token, report.photo_ids[1]); if (seq !== inspection.current) return; const url = URL.createObjectURL(blob); urls.current.push(url); setAfterUrl(url); } }
    catch { setError('Report details or evidence could not be loaded.'); }
  }
  async function support(item: Item) {
    clearImages(); setDetail(null); setSelected(item); setBusy(true); setError(''); try { const report = await joinReport(token, item.id); setDetail(report); setChoice(null); const refreshed = await loadArea(center.latitude, center.longitude, category); const updated = refreshed?.items.find(x => x.id === item.id); if (updated) await inspect(updated); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not support this report.'); } finally { setBusy(false); }
  }
  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (blocked || checking || !area || (area.matches.length > 0 && choice !== 'separate')) return;
    const gen = generation.current; const form = new FormData(event.currentTarget); const file = reportFile; if (!file) { setError('Choose a synthetic sample or a photo before submitting.'); return; } setBusy(true); setError('');
    try {
      if (generation.current !== gen) throw new Error('The map or category changed. Check nearby reports again before submitting.');
      const fields = JSON.stringify([form.get('title'), form.get('description'), category, center]);
      if (!pending.current || pending.current.file !== file || pending.current.fields !== fields) {
        pending.current = { file, fields, key: crypto.randomUUID() };
      }
      const attempt = pending.current;
      const photoId = attempt.photo ??= await uploadPhoto(token, workspace.id, file);
      if (generation.current !== gen) throw new Error('The map or category changed. Check nearby reports again before submitting.');
      const result = await createReport(token, { workspace_id: workspace.id, title: String(form.get('title')), description: String(form.get('description')), issue_type: category,
        latitude: center.latitude, longitude: center.longitude, photo_id: photoId }, attempt.key);
      pending.current = null;
      if (generation.current === gen) { setReportFile(null); setCreated(result); setSelected(null); await inspect({ id: result.id, title: result.title, issue_type: result.issue_type, status: result.status, created_at: new Date().toISOString(), latitude: center.latitude, longitude: center.longitude, distance_m: 0, supporter_count: result.supporter_count, is_member: true, can_confirm: false }); await loadArea(center.latitude, center.longitude, category); }
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'The report could not be submitted.'); }
    finally { setBusy(false); }
  }
  async function advance(status: string) {
    if (!detail) return; setBusy(true); setError('');
    try {
      let photoId: string | undefined;
      if (status === 'repair_submitted') { if (!afterFile) throw new Error('Choose after-repair evidence first.'); photoId = await uploadPhoto(token, workspace.id, afterFile); }
      const next = await api<Campaign>(`/demo/${encodeURIComponent(detail.id)}/progress`, token, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ status, ...(photoId ? { photo_id: photoId } : {}) }) });
      setDetail(next); if (status === 'repair_submitted' && photoId) { setAfterFile(null); const blob = await getPhoto(token, photoId); const url = URL.createObjectURL(blob); urls.current.push(url); setAfterUrl(url); }
      await loadArea(center.latitude, center.longitude, category);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Progress could not be updated.'); }
    finally { setBusy(false); }
  }

  const nextState: Record<string, string> = { open: 'acknowledged', acknowledged: 'in_progress', in_progress: 'repair_submitted', repair_submitted: 'resolved' };
  return <div className="journey">
    <header className="journey-head"><div><p className="journey-kicker">WARDWATCH · LOCAL WALKTHROUGH</p><h1>Neighbourhood reports</h1><p>Pick a location to check for similar issues before you report.</p></div><span className="journey-live">Local demo</span></header>
    <section className="journey-metrics" aria-label="Neighbourhood summary"><article><span>Active reports</span><strong>{area?.active ?? '—'}</strong></article><article><span>Resolved</span><strong>{area?.resolved ?? '—'}</strong></article><article><span>Mean first response</span><strong>{area?.mean_response_seconds == null ? '—' : area.mean_response_seconds < 60 ? `${Math.round(area.mean_response_seconds)} sec` : `${Math.round(area.mean_response_seconds / 60)} min`}</strong></article></section>
    {error && <p role="alert" className="journey-error">{error} {blocked && <button onClick={() => void loadArea(center.latitude,center.longitude,category)}>Retry nearby search</button>}</p>}
    <div className="journey-grid"><section className="journey-map-card"><div className="journey-section-head"><div><p className="journey-kicker">01 · EXPLORE</p><h2>Reports around you</h2></div><label>Issue type<select disabled={busy} value={category} onChange={e => { setBlocked(true); setCreated(null); setCategory(e.target.value); setSelected(null); setChoice(null); }}>{CATEGORIES.map(c => <option key={c} value={c}>{label(c)}</option>)}</select></label></div>
      <Neighbourhood items={area?.items ?? []} latitude={center.latitude} longitude={center.longitude} onPick={(latitude, longitude) => { if (busy) return; setBlocked(true); setCenter({ latitude, longitude }); setSelected(null); setCreated(null); }} onOpen={id => { if (busy) return; const item = area?.items.find(x => x.id === id); if (item) void inspect(item); }} />
      <p className="journey-map-note">Map is schematic and for exploration only. Nearby matching uses the service’s distance check.</p>
      {checking && <p aria-live="polite">Checking for similar reports…</p>}{!checking && area && <p className="journey-check">Duplicate check complete · {area.matches.length} similar {area.matches.length === 1 ? 'report' : 'reports'} within 150 m</p>}
      {area?.matches.length ? <div className="journey-matches"><h3>Existing reports nearby</h3>{area.matches.map(item => <article key={item.id}><div><strong>{item.title}</strong><span>{Math.round(item.distance_m)} m · {item.supporter_count} supporting</span></div><div className="journey-actions"><button disabled={busy} onClick={() => void inspect(item)}>Open</button><button className="journey-primary" disabled={busy || checking || item.is_member} onClick={() => void support(item)}>{item.is_member ? 'Supported' : 'Support existing'}</button></div></article>)}</div> : null}
      <button className="journey-new" disabled={checking || blocked} onClick={() => { setSelected(null); setCreated(null); setChoice('separate'); }}>Report a separate issue</button>
    </section>
    <aside className="journey-side"><section className="journey-card"><p className="journey-kicker">02 · REPORT</p><h2>{created ? 'Report submitted' : 'Something needs attention?'}</h2>
      {created ? <div className="journey-success"><strong>{created.title}</strong><p>Your report is saved. It now appears in the neighbourhood list.</p><button onClick={() => setCreated(null)}>Start another report</button></div> : <>
        {area?.matches.length && choice !== 'separate' ? <><p>A similar issue exists <strong>{area.matches[0].distance_m} metres away</strong></p>
          <h3>{area.matches[0].title}</h3>
          <p>Reported {new Date(area.matches[0].created_at).toLocaleDateString('en-IN')} · {area.matches[0].supporter_count} supporting</p>
          <button className="journey-primary" disabled={busy || checking} onClick={() => void (area.matches[0].is_member ? inspect(area.matches[0]) : support(area.matches[0]))}>{area.matches[0].is_member ? 'View supported report' : 'Support existing complaint'}</button>
          <button disabled={checking || blocked} onClick={() => setChoice('separate')}>Report separately</button></> : null}
        {(!area?.matches.length || choice === 'separate') && <form onSubmit={event => void create(event)}><label>Short title<input name="title" required minLength={3} maxLength={160} defaultValue="Pothole near the park entrance" /></label><label>What did you notice?<textarea name="description" required maxLength={4000} defaultValue="Synthetic sample report for the local walkthrough." /></label><p>Location: {center.latitude.toFixed(5)}, {center.longitude.toFixed(5)}</p><label>Before photo<input type="file" accept="image/jpeg,image/png,image/webp" onChange={e => setReportFile(e.target.files?.[0] ?? null)} /></label><button type="button" onClick={() => setReportFile(sampleFile())}>Use synthetic sample photo</button><p className="journey-subtle">{reportFile ? 'Selected: ' + reportFile.name : 'Choose a photo or the sample above.'}</p><button className="journey-primary" disabled={busy || checking || blocked || !reportFile}>{busy ? 'Saving…' : 'Submit report'}</button></form>}
      </>}
    </section>
    {selected && <section className="journey-card focus-card"><p className="journey-kicker">03 · FOLLOW THROUGH</p><button onClick={() => { setSelected(null); setCreated(null); clearImages(); }} disabled={busy}>Back to reporting</button><h2>{detail?.title ?? selected.title}</h2><p>{label(detail?.status ?? selected.status)} · {detail?.supporter_count ?? selected.supporter_count} supporting · {Math.round(selected.distance_m)} m away</p><p>Reported {Math.max(0, Math.floor((Date.now() - Date.parse(selected.created_at)) / 60000))} min ago</p>
      {beforeUrl && <figure><img src={beforeUrl} alt="Before repair evidence"/><figcaption>Evidence before work</figcaption></figure>}
      {afterUrl && <figure><img src={afterUrl} alt="After repair evidence"/><figcaption>Evidence submitted after repair</figcaption></figure>}
      {detail && <>{!detail.is_member && detail.status !== 'resolved' && <button className="journey-primary" disabled={busy} onClick={() => void support(selected)}>Support this report</button>}{detail.is_member && <><div className="journey-progress">{['open','acknowledged','in_progress','repair_submitted','resolved'].map(s => <span key={s} className={['open','acknowledged','in_progress','repair_submitted','resolved'].indexOf(detail.status) >= ['open','acknowledged','in_progress','repair_submitted','resolved'].indexOf(s) ? 'done' : ''}>{label(s)}</span>)}</div>
      {detail.status !== 'resolved' && nextState[detail.status] && (detail.status !== 'repair_submitted' || selected.can_confirm) && <>{detail.status === 'in_progress' && <><label className="journey-file">After-repair photo<input type="file" accept="image/jpeg,image/png,image/webp" onChange={e => setAfterFile(e.target.files?.[0] ?? null)} /></label><button type="button" onClick={() => setAfterFile(sampleFile(true))}>Use synthetic after photo</button>{afterFile && <p>{afterFile.name}</p>}</>}<button className="journey-primary" disabled={busy || (detail.status === 'in_progress' && !afterFile) || (detail.status === 'repair_submitted' && (!beforeUrl || !afterUrl))} onClick={() => void advance(nextState[detail.status])}>{detail.status === 'repair_submitted' ? 'Confirm resolved' : `Simulate ${detail.status === 'open' ? 'acknowledgement' : detail.status === 'acknowledged' ? 'start of work' : 'repair submission'}`}</button></>}
      {detail.status === 'repair_submitted' && !selected.can_confirm && <p>Switch residents above and open this pin to confirm the repair. Join the report first if needed.</p>}</>}
      </>}
    </section>}
    </aside></div>
  </div>;
}
