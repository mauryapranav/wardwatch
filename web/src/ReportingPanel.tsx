import { useEffect, useRef, useState, type FormEvent } from 'react';
import { ApiError, createReport, findReports, getPhoto, getReport, joinReport, uploadPhoto, type Campaign, type ReportInput, type Summary, type Workspace } from './report-api';

interface Props { token: string; workspace: Workspace; reportingEnabled: boolean; demo?: boolean }
interface Attempt { key: string; fields: Omit<ReportInput, 'photo_id'>; file: File; photoId?: string }

const samplePng = 'iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAEklEQVR4nGPM60lhYGBgYgADABCcAWLkkcJSAAAAAElFTkSuQmCC';
function sampleFile(): File { return new File([Uint8Array.from(atob(samplePng), c => c.charCodeAt(0))], 'synthetic-evidence.png', { type: 'image/png' }); }

export default function ReportingPanel({ token, workspace, reportingEnabled, demo = false }: Props) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState<Campaign | null>(null);
  const [locked, setLocked] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(() => demo ? sampleFile() : null);
  const [evidenceUrl, setEvidenceUrl] = useState<string | null>(null);
  const [results, setResults] = useState<Summary[]>([]);
  const [searched, setSearched] = useState(false);
  const [cursor, setCursor] = useState<string | null>(null);
  const [search, setSearch] = useState<{ latitude: number; longitude: number } | null>(null);
  const attempt = useRef<Attempt | null>(null);
  const uploaded = useRef<{ file: File; photoId: string } | null>(null);
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => () => { if (evidenceUrl) URL.revokeObjectURL(evidenceUrl); }, [evidenceUrl]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError('');
    try {
      if (!attempt.current) {
        const fields = new FormData(event.currentTarget);
        const file = selectedFile;
        if (!file || !file.size) throw new Error('Choose an evidence photo.');
        if (file.size > 6 * 1024 * 1024) throw new Error('Choose a photo smaller than 6 MiB.');
        const title = String(fields.get('title')).trim(), description = String(fields.get('description')).trim();
        if (title.length < 3 || !description) throw new Error('Enter a title of at least 3 characters and a description.');
        attempt.current = { key: crypto.randomUUID(), file,
          photoId: uploaded.current?.file === file ? uploaded.current.photoId : undefined, fields: {
          workspace_id: workspace.id, title, description,
          issue_type: String(fields.get('issue_type')), latitude: Number(fields.get('latitude')), longitude: Number(fields.get('longitude')),
        } };
        setLocked(true);
      }
      const current = attempt.current;
      if (!current.photoId) {
        current.photoId = await uploadPhoto(token, workspace.id, current.file);
        uploaded.current = { file: current.file, photoId: current.photoId };
      }
      const report = await createReport(token, { ...current.fields, photo_id: current.photoId }, current.key);
      setSaved(report);
    } catch (cause) {
      if (!attempt.current?.photoId || (cause instanceof ApiError && [400, 413, 422].includes(cause.status))) {
        attempt.current = null; setLocked(false);
      }
      setError(cause instanceof Error ? cause.message : 'Could not save the report.');
    }
    finally { setBusy(false); }
  }

  function startAgain() {
    attempt.current = null; uploaded.current = null; setLocked(false); setSelectedFile(demo ? sampleFile() : null); setError(''); setSaved(null); setEvidenceUrl(null); form.current?.reset();
  }

  async function lookup(event?: FormEvent<HTMLFormElement>, next?: string) {
    event?.preventDefault(); setBusy(true); setError('');
    try {
      const values = event ? new FormData(event.currentTarget) : null;
      const center = values ? { latitude: Number(values.get('search_latitude')), longitude: Number(values.get('search_longitude')) } : search;
      if (!center) return;
      const page = await findReports(token, workspace.id, center.latitude, center.longitude, next);
      setSearch(center); setResults(previous => next ? [...previous, ...page.items] : page.items);
      setCursor(page.next_cursor); setSearched(true);
    } catch { setError('Nearby reports could not be loaded.'); }
    finally { setBusy(false); }
  }

  async function open(id: string, join = false) {
    setBusy(true); setError('');
    try { setEvidenceUrl(null); setSaved(await (join ? joinReport(token, id) : getReport(token, id))); }
    catch { setError('This report could not be loaded or updated.'); }
    finally { setBusy(false); }
  }

  async function viewEvidence(id: string) {
    setBusy(true); setError('');
    try { const blob = await getPhoto(token, id); if (evidenceUrl) URL.revokeObjectURL(evidenceUrl); setEvidenceUrl(URL.createObjectURL(blob)); }
    catch { setError('Evidence could not be loaded.'); }
    finally { setBusy(false); }
  }

  return <section className="reporting-panel" aria-label="Workspace reporting">
    <p className="workspace-note">{workspace.is_demo ? 'Synthetic-data demo workspace' : 'Workspace'} · {workspace.name}</p>
    {error && <p role="alert" className="form-error">{error}</p>}
    {saved && <article className="saved-report" aria-label="Report details">
      <p className="eyebrow">Saved report · {saved.status.replaceAll('_', ' ')}</p><h2>{saved.title}</h2>
      <p>{saved.description}</p><p>{saved.supporter_count} supporter{saved.supporter_count === 1 ? '' : 's'}</p>
      {saved.is_member ? <p>You are following this report.</p> : saved.permitted_actions.includes('join') &&
        <button disabled={busy} onClick={() => void open(saved.id, true)}>Support this report</button>}
      {saved.is_member && saved.photo_ids[0] && <button disabled={busy} onClick={() => void viewEvidence(saved.photo_ids[0])}>Open saved evidence</button>}
      {evidenceUrl && <img aria-label="Saved report evidence" src={evidenceUrl} />}
      <button disabled={busy} onClick={startAgain}>Start a new report</button>
    </article>}
    {!saved && reportingEnabled && <form ref={form} onSubmit={submit} aria-label="Create report">
      <h2>Report an issue</h2>
      <p>Use synthetic evidence in a demo workspace. Do not include faces, phone numbers or private addresses.</p>
      <fieldset disabled={busy || locked}>
        <label>Title<input name="title" required minLength={3} maxLength={160} /></label>
        <label>Description<textarea name="description" required maxLength={4000} /></label>
        <label>Category<select name="issue_type"><option value="pothole">Pothole</option><option value="garbage">Garbage</option><option value="streetlight">Streetlight</option><option value="water_leak">Water leak</option><option value="drainage">Drainage</option><option value="other">Other</option></select></label>
        <div className="coordinate-fields"><label>Latitude<input name="latitude" defaultValue={demo ? '12.9716' : undefined} type="number" step="any" min={-90} max={90} required /></label><label>Longitude<input name="longitude" defaultValue={demo ? '77.5946' : undefined} type="number" step="any" min={-180} max={180} required /></label></div>
        <p className="field-hint">{demo ? 'Demo coordinates are prefilled; you can edit them.' : 'Enter coordinates manually for now. A map picker is still being built.'}</p>
        <label>Evidence photo<input name="photo" type="file" accept="image/jpeg,image/png,image/webp" required={!selectedFile} onChange={event => setSelectedFile(event.target.files?.[0] ?? null)} /></label>
        {demo && <><p className="field-hint">{selectedFile?.name === 'synthetic-evidence.png' ? 'A tiny synthetic sample image is selected. Choose a file to replace it.' : 'Choose a photo or use the synthetic sample image.'}</p><button type="button" onClick={() => setSelectedFile(sampleFile())}>Use sample evidence</button></>}
        <p className="field-hint">One still JPEG, PNG or WebP; up to 6 MiB and 12 megapixels. Metadata is removed; visible personal details are not.</p>
      </fieldset>
      <button className="primary-button" disabled={busy} type="submit">{busy ? 'Saving…' : locked ? 'Retry saving report' : 'Save report'}</button>
      {locked && <><p className="field-hint">Retry keeps the same request so it cannot create another copy. Your report may already have been saved if the connection failed.</p><button type="button" disabled={busy} onClick={startAgain}>Start again</button></>}
    </form>}
    {!reportingEnabled && <p>Report submission is unavailable until sign-in, database and private photo storage are connected.</p>}
    <form onSubmit={event => void lookup(event)} className="nearby-search" aria-label="Find nearby reports">
      <h2>Find nearby reports</h2><p>Search within 1 km. Results contain no exact coordinates or private evidence.</p>
      <div className="coordinate-fields"><label>Search latitude<input name="search_latitude" defaultValue={demo ? '12.9716' : undefined} type="number" step="any" min={-90} max={90} required /></label><label>Search longitude<input name="search_longitude" defaultValue={demo ? '77.5946' : undefined} type="number" step="any" min={-180} max={180} required /></label></div>
      <button disabled={busy}>Find reports</button>
    </form>
    {searched && results.length === 0 && <p>No reports found within 1 km.</p>}
    <ul className="report-list">{results.map(item => <li key={item.id}><div><strong>{item.title}</strong><p>{item.status.replaceAll('_', ' ')} · {item.supporter_count} supporters</p></div><button disabled={busy} onClick={() => void open(item.id)}>View report</button></li>)}</ul>
    {cursor && <button disabled={busy} onClick={() => void lookup(undefined, cursor)}>Load more reports</button>}
  </section>;
}
