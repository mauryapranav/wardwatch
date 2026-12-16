import { useEffect, useState } from 'react';
import { createClient, type Session, type SupabaseClient } from '@supabase/supabase-js';
import { getProfile, type Profile } from './report-api';
import DemoJourney from './DemoJourney';
import ReportingPanel from './ReportingPanel';

interface DemoResident { label: string; token: string }

export default function IdentityPanel({ reportingEnabled }: { reportingEnabled: boolean }) {
  const [client, setClient] = useState<SupabaseClient | null>(null);
  const [session, setSession] = useState<Session | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [workspaceId, setWorkspaceId] = useState('');
  const [state, setState] = useState('Loading sign-in settings…');
  const [error, setError] = useState('');
  const [journey, setJourney] = useState(false);
  const [demoResidents, setDemoResidents] = useState<DemoResident[] | null>(null);
  const [demoResident, setDemoResident] = useState<DemoResident | null>(null);

  useEffect(() => {
    let cancelled = false;
    let unsubscribe: (() => void) | undefined;
    fetch('/api/v1/client-config', { credentials: 'omit' }).then(async response => {
      if (!response.ok) throw new Error();
      const config = await response.json();
      if (cancelled) return;
      if (config.demo === true && Array.isArray(config.residents) && config.residents.length >= 2 && config.residents.every((item: unknown) =>
        !!item && typeof item === 'object' && typeof (item as DemoResident).label === 'string' && typeof (item as DemoResident).token === 'string' && (item as DemoResident).token.length > 0)) {
        if (config.journey === true) {
          setJourney(true);
          setDemoResident(config.residents[0]);
        }
        setDemoResidents(config.residents.slice(0, 2)); setState(''); return;
      }
      if (!config.configured) { setState('Sign-in is not configured for this preview.'); return; }
      if (typeof config.supabase_url !== 'string' || typeof config.publishable_key !== 'string') throw new Error();
      const supabase = createClient(config.supabase_url, config.publishable_key, { auth: { flowType: 'pkce', persistSession: true, detectSessionInUrl: true } });
      setClient(supabase); setState('');
      const subscription = supabase.auth.onAuthStateChange((_event, next) => { if (!cancelled) setSession(next); });
      unsubscribe = () => subscription.data.subscription.unsubscribe();
      const { data, error: authError } = await supabase.auth.getSession();
      if (!cancelled) { if (authError) setError('Your sign-in session could not be restored.'); else setSession(data.session); }
    }).catch(() => { if (!cancelled) setError('Sign-in settings could not be loaded.'); });
    return () => { cancelled = true; unsubscribe?.(); };
  }, []);

  useEffect(() => {
    let cancelled = false;
    const identity = session ? { id: session.user.id, token: session.access_token } : demoResident ? { id: demoResident.label, token: demoResident.token } : null;
    if (!identity) { setProfile(null); setWorkspaceId(''); }
    else setProfile(previous => previous?.user_id === identity.id ? previous : null);
    if (identity) getProfile(identity.token).then(next => {
      if (!cancelled) { setProfile(next); setWorkspaceId(previous => next.workspaces.some(item => item.id === previous) ? previous : next.workspaces[0]?.id ?? ''); setError(''); }
    }).catch(() => { if (!cancelled) setError('Your workspace access could not be loaded. Sign out and try again.'); });
    return () => { cancelled = true; };
  }, [session, demoResident]);

  async function signIn() {
    if (!client) return;
    setError('');
    try {
      const { error: authError } = await client.auth.signInWithOAuth({ provider: 'google', options: { redirectTo: window.location.origin + '/' } });
      if (authError) setError('Google sign-in could not be started.');
    } catch { setError('Google sign-in could not be started.'); }
  }
  async function signOut() {
    if (!client) return;
    try {
      const { error: authError } = await client.auth.signOut({ scope: 'local' });
      if (authError) setError('Sign-out could not be completed.');
      else { setSession(null); setProfile(null); setError(''); }
    } catch { setError('Sign-out could not be completed.'); }
  }
  const activeIdentity = session ? { id: session.user.id, token: session.access_token } : demoResident ? { id: demoResident.label, token: demoResident.token } : null;
  const activeProfile = demoResident ? profile : profile?.user_id === activeIdentity?.id ? profile : null;
  const workspace = activeProfile?.workspaces.find(item => item.id === workspaceId);
  return <section id="workspace" className={journey ? 'identity-panel demo-shell' : 'identity-panel'} aria-label="Sign-in and workspace">
    {!journey && <h2>Your workspace</h2>}
    {state && <p>{state}</p>}{error && <p role="alert">{error}</p>}
    {demoResidents && <label>Local demo user<select aria-label="Local demo user" value={demoResident?.token ?? ''} onChange={event => { const next = demoResidents.find(item => item.token === event.target.value) ?? null; setDemoResident(next); setProfile(null); setWorkspaceId(''); setError(''); }}><option value="">Choose a local user</option>{demoResidents.map(item => <option key={item.token} value={item.token}>{item.label}</option>)}</select></label>}
    {client && !session && <button className="primary-button" onClick={() => void signIn()}>Continue with Google</button>}
    {activeIdentity && <><div className="account-row" hidden={journey}><p>{demoResident ? 'Local demo user' : 'Signed in'}{activeProfile ? ` as ${activeProfile.display_name}` : ' · Loading your profile…'}</p>{session && <button onClick={() => void signOut()}>Sign out</button>}</div>
      {activeProfile && activeProfile.workspaces.length === 0 && <p>Your account has no workspace access. A workspace administrator must add you.</p>}
      {!journey && activeProfile && activeProfile.workspaces.length > 0 && <label>Workspace<select value={workspaceId} onChange={event => setWorkspaceId(event.target.value)}>{activeProfile.workspaces.map(item => <option key={item.id} value={item.id}>{item.name}{item.is_demo ? ' (demo)' : ''}</option>)}</select></label>}
      {workspace && journey && demoResident && <DemoJourney key={demoResident.label} workspace={workspace} token={demoResident.token} />}
      {workspace && !journey && <ReportingPanel key={`${activeIdentity?.id}-${workspace.id}`} workspace={workspace} token={activeIdentity?.token ?? ''} reportingEnabled={reportingEnabled} demo={!!demoResidents} />}
    </>}
  </section>;
}
