import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, fmtTime } from '../api.js'
import { Loading, useAction, useApi } from '../ui.jsx'
import { SocialHead, SocialTabs } from './Pipeline.jsx'

const AWS = 'https://ap-south-1.console.aws.amazon.com/secretsmanager/secret?region=ap-south-1&name='
const Status = ({ ok, children }) => <span className={'badge ' + (ok ? 'teal' : 'warn')}>{children}</span>

export default function SocialSettings() {
  const [params] = useSearchParams()
  const cfg = useApi('/config')
  const conn = useApi('/connections')
  const link = useApi('/editor-link')
  const [app, setApp] = useState(null)
  const [social, setSocial] = useState(null)
  const [run, busy] = useAction()
  useEffect(() => { if (cfg.data) { setApp(cfg.data.app); setSocial(cfg.data.social) } }, [cfg.data])

  if (!app || !social) return <><SocialHead /><SocialTabs /><Loading error={cfg.error} /></>
  const c = conn.data
  const secretLink = (name) => <a href={AWS + encodeURIComponent(name)} target="_blank" rel="noreferrer">Open in AWS ↗</a>
  const saveAll = () => run(async () => {
    await api('/config/app', { method: 'PUT', body: app })
    await api('/config/social', { method: 'PUT', body: social })
    conn.reload()
  }, 'Settings saved')
  const list = (v) => v.split(',').map((x) => x.trim()).filter(Boolean)
  const connectYt = () => run(async () => { const d = await api('/youtube/connect'); window.location.href = d.url })
  const connectGbp = () => run(async () => { const d = await api('/gbp/connect'); window.location.href = d.url })
  const g = social.google || { enabled: true, days: ['Mon', 'Wed', 'Fri'], hour: 11, locations: [] }
  const setG = (ch) => setSocial({ ...social, google: { ...g, ...ch } })
  const setLoc = (name, ch) => setG({ locations: g.locations.map((l) => (l.name === name ? { ...l, ...ch } : l)) })
  const loadStores = () => run(async () => {
    const found = await api('/gbp/locations')
    const keep = Object.fromEntries((g.locations || []).map((l) => [l.name, l]))
    setG({ locations: found.map((f) => ({ ...f, enabled: true, label: f.title, storeLine: `Visit AADYA – ${f.address || f.title}`, ...(keep[f.name] || {}) })) })
  }, 'Store profiles loaded. Check them, then Save settings.')
  const setGroup = (i, k, v) => setSocial({ ...social, hashtagGroups: social.hashtagGroups.map((g, j) => (j === i ? { ...g, [k]: v } : g)) })

  return (
    <>
      <SocialHead sub="Connections and posting rules. Secret keys live only in AWS Secrets Manager and are never shown here." />
      <SocialTabs />
      {params.get('yt') === 'connected' && <div className="note teal">YouTube connected.</div>}
      {params.get('gbp') === 'connected' && <div className="note teal">Google Business Profile connected. Click "Load my store profiles" below.</div>}
      {params.get('yt') && params.get('yt') !== 'connected' && <div className="note warn">YouTube wasn't connected. Try again.</div>}
      <div className="row" style={{ justifyContent: 'flex-end' }}><button className="primary" disabled={busy} onClick={saveAll}>Save settings</button></div>

      <h2>Connections</h2>
      {!c ? <Loading error={conn.error} /> : (
        <div className="grid g2">
          <section className="card">
            <div className="row between"><h3>Instagram + Facebook</h3><Status ok={c.meta.ok}>{c.meta.ok ? 'Connected' : 'Problem'}</Status></div>
            {c.meta.ok ? <div className="small">@{c.meta.username} · {c.meta.followers?.toLocaleString('en-IN')} followers · {c.meta.permissions.length} permissions · {c.meta.quotaUsed ?? 0} of {c.meta.quotaTotal ?? 100} posts used in 24 h</div>
              : <div className="note danger small">{c.meta.error}</div>}
            <div className="row">
              <label className="field" style={{ flex: 1 }}>Instagram account ID<input value={app.meta.igUserId} onChange={(e) => setApp({ ...app, meta: { ...app.meta, igUserId: e.target.value } })} /></label>
              <label className="field" style={{ flex: 1 }}>Facebook Page ID<input value={app.meta.pageId} onChange={(e) => setApp({ ...app, meta: { ...app.meta, pageId: e.target.value } })} /></label>
            </div>
            <div className="small muted">Token: AADYA Publisher Bot system user (never expires) · {secretLink(c.secrets.meta)}</div>
          </section>
          <section className="card">
            <div className="row between"><h3>Google sign-in</h3><Status ok={c.google.signIn}>{c.google.signIn ? 'On' : 'Not set'}</Status></div>
            <label className="field">OAuth client ID<input value={app.googleClientId} placeholder="1234-abc.apps.googleusercontent.com" onChange={(e) => setApp({ ...app, googleClientId: e.target.value.trim() })} /></label>
            <label className="field">Who can sign in (emails, comma separated)<input value={app.allowedEmails.join(', ')} onChange={(e) => setApp({ ...app, allowedEmails: list(e.target.value) })} /></label>
          </section>
          <section className="card">
            <div className="row between"><h3>YouTube Shorts</h3><Status ok={c.youtube.connected}>{c.youtube.connected ? 'Connected' : c.youtube.configured ? 'Ready to connect' : 'Needs client secret'}</Status></div>
            {c.youtube.channel && <div className="small">Channel: {c.youtube.channel}</div>}
            {!c.google.clientSecret && <div className="small">Add <code>client_secret</code> to {secretLink(c.secrets.google)}</div>}
            <button disabled={busy || !c.youtube.configured} onClick={connectYt}>{c.youtube.connected ? 'Reconnect YouTube' : 'Connect YouTube'}</button>
            <label className="field">Visibility<select value={social.youtubePrivacy} onChange={(e) => setSocial({ ...social, youtubePrivacy: e.target.value })}><option value="public">Public</option><option value="unlisted">Unlisted</option><option value="private">Private</option></select></label>
            <label className="check"><input type="checkbox" checked={social.youtubeNoMusic !== false} onChange={(e) => setSocial({ ...social, youtubeNoMusic: e.target.checked })} />Remove the music from Shorts by default (film songs get them blocked). Each reel can override this.</label>
            <div className="small muted">About an hour after each upload the app checks the Short is playing. If YouTube blocked it, the app re-uploads it without music and sends a WhatsApp alert.</div>
          </section>
          <section className="card">
            <div className="row between"><h3>Google Business Profile</h3><Status ok={c.google.business}>{c.google.business ? 'Connected' : 'Not connected'}</Status></div>
            <div className="small">Each approved reel gets a 30-second clip. On the days below, one reel goes to each store: the clip into Photos &amp; Videos, plus an Update post with its cover photo and a Shop or Call button.</div>
            {!c.trim?.configured && <div className="note warn small">Video trimming isn't switched on on the server yet.</div>}
            <div className="row">
              <button disabled={busy || !c.google.clientSecret} onClick={connectGbp}>{c.google.business ? 'Reconnect Google' : 'Connect Google (the account that manages both stores)'}</button>
              {c.google.business && <button disabled={busy} onClick={loadStores}>Load my store profiles</button>}
            </div>
            {(g.locations || []).map((l) => (
              <div key={l.name} className="gstore">
                <label className="check"><input type="checkbox" checked={l.enabled !== false} onChange={(e) => setLoc(l.name, { enabled: e.target.checked })} />{l.title}</label>
                <label className="field">Short name<input value={l.label || ''} placeholder="Temple Street" onChange={(e) => setLoc(l.name, { label: e.target.value })} /></label>
                <label className="field">Line added to its posts<input value={l.storeLine || ''} onChange={(e) => setLoc(l.name, { storeLine: e.target.value })} /></label>
              </div>
            ))}
            <label className="check"><input type="checkbox" checked={g.enabled !== false} onChange={(e) => setG({ enabled: e.target.checked })} />Post to Google automatically</label>
            <div className="row" role="group" aria-label="Google posting days">
              {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((d) => (
                <button key={d} type="button" className={'sm' + (g.days.includes(d) ? ' primary' : '')} aria-pressed={g.days.includes(d)}
                  onClick={() => setG({ days: g.days.includes(d) ? g.days.filter((x) => x !== d) : [...g.days, d] })}>{d}</button>
              ))}
            </div>
            <label className="field">Post at<select value={g.hour} onChange={(e) => setG({ hour: Number(e.target.value) })}>
              {[9, 10, 11, 12, 13, 14, 15, 16, 17, 18].map((h) => <option key={h} value={h}>{h > 12 ? h - 12 : h}:00 {h >= 12 ? 'PM' : 'AM'}</option>)}</select></label>
            <div className="note warn small">Google has to approve this app's access to Business Profiles once (a free form). Until then, connecting works but posts will fail.</div>
          </section>
          <section className="card">
            <div className="row between"><h3>WhatsApp alerts (Wati)</h3><Status ok={c.wati.configured}>{c.wati.configured ? 'Connected' : 'Not set'}</Status></div>
            {!c.wati.configured && <div className="small">Add <code>endpoint</code> and <code>token</code> to {secretLink(c.secrets.wati)}</div>}
            <label className="field">Alert numbers (Vijay, Manju)<input value={app.alertNumbers.join(', ')} placeholder="98470 12345, 98470 67890" onChange={(e) => setApp({ ...app, alertNumbers: list(e.target.value) })} /></label>
            <label className="field">Editor's number (rework requests)<input value={app.editorNumber} onChange={(e) => setApp({ ...app, editorNumber: e.target.value })} /></label>
            <label className="field">Weekly roster goes to<input value={(app.rosterNumbers || []).join(', ')} onChange={(e) => setApp({ ...app, rosterNumbers: list(e.target.value) })} /></label>
            <div className="small muted">Approved Wati template names:</div>
            {[['rosterTemplate', 'Weekly roster to Manju'], ['alertTemplate', 'Alerts to you'], ['editorTemplate', 'Rework request to editor']].map(([k, l]) => (
              <label key={k} className="field">{l}<input value={app.wati[k]} onChange={(e) => setApp({ ...app, wati: { ...app.wati, [k]: e.target.value } })} /></label>
            ))}
          </section>
          <section className="card">
            <div className="row between"><h3>Write with AI</h3><Status ok={c.ai.configured}>{c.ai.configured ? 'On' : 'Off'}</Status></div>
            <div className="small">Optional. Only runs when you click Write with AI, using Claude Haiku (a few paise per caption). Add <code>api_key</code> to {secretLink(c.secrets.ai)}</div>
          </section>
          <section className="card">
            <div className="row between"><h3>Editor link</h3><span className="small muted">{link.data && 'Expires ' + fmtTime(link.data.expires)}</span></div>
            <div className="small">No login needed. The editor uploads new reels and fixes rejected ones here.</div>
            {link.data && <input readOnly value={link.data.url} onFocus={(e) => e.target.select()} />}
            <div className="row">
              <button className="sm" onClick={() => navigator.clipboard.writeText(link.data?.url || '')}>Copy link</button>
              <button className="sm" disabled={busy} onClick={() => run(async () => { link.setData(await api('/editor-link/renew', { method: 'POST' })) }, 'New link made; the old one stops working')}>Make a new link</button>
            </div>
            <label className="field">Link lasts (days)<input type="number" min="1" max="90" value={social.editorLinkDays} onChange={(e) => setSocial({ ...social, editorLinkDays: Number(e.target.value) })} /></label>
          </section>
        </div>
      )}

      <h2>Captions and posting</h2>
      <div className="grid g2">
        <section className="card">
          <h3>Hashtag groups</h3>
          {social.hashtagGroups.map((g, i) => (
            <div key={i} className="row">
              <input style={{ width: 130 }} value={g.name} aria-label="Group name" onChange={(e) => setGroup(i, 'name', e.target.value)} />
              <input style={{ flex: 1 }} value={g.tags} aria-label="Hashtags" onChange={(e) => setGroup(i, 'tags', e.target.value)} />
              <button className="ghost sm" aria-label="Remove group" onClick={() => setSocial({ ...social, hashtagGroups: social.hashtagGroups.filter((_, j) => j !== i) })}>✕</button>
            </div>
          ))}
          <div><button className="sm" onClick={() => setSocial({ ...social, hashtagGroups: [...social.hashtagGroups, { name: 'New group', tags: '#aadya' }] })}>Add group</button></div>
        </section>
        <section className="card">
          <h3>Caption: fixed parts</h3>
          <p className="small muted" style={{ margin: 0 }}>Added to every caption under the product part, in this order.</p>
          {(() => {
            const b = social.captionBlocks || {}
            const setB = (k, v) => setSocial({ ...social, captionBlocks: { ...b, [k]: v } })
            const today = new Date().toISOString().slice(0, 10)
            return <>
              <label className="field">Current offer (leave empty when there's none)<textarea value={b.offer || ''} style={{ minHeight: 90 }} onChange={(e) => setB('offer', e.target.value)} /></label>
              <label className="field">Offer ends on (left out of posts after this date)<input type="date" value={b.offerUntil || ''} onChange={(e) => setB('offerUntil', e.target.value)} />
                {b.offerUntil && b.offerUntil < today && <span className="small" style={{ color: 'var(--danger)' }}>This offer has ended and is no longer added.</span>}</label>
              <label className="field">Website line<input value={b.online || ''} onChange={(e) => setB('online', e.target.value)} /></label>
              <label className="field">Store-only line (used instead of the website line)<input value={b.storeOnly || ''} onChange={(e) => setB('storeOnly', e.target.value)} /></label>
              <label className="field">WhatsApp and stores<textarea value={b.contact || ''} style={{ minHeight: 90 }} onChange={(e) => setB('contact', e.target.value)} /></label>
              <label className="field">Sign-off line<input value={b.tagline || ''} onChange={(e) => setB('tagline', e.target.value)} /></label>
              <label className="field">Hashtags on every post<input value={b.baseTags || ''} onChange={(e) => setB('baseTags', e.target.value)} /></label>
            </>
          })()}
          <h3 style={{ marginTop: 10 }}>Caption style examples for Write with AI</h3>
          <p className="small muted" style={{ margin: 0 }}>Paste 2–5 captions you like. The AI copies their voice and layout, but takes prices, sizes, the offer, contact and hashtags only from the reel and the fields above.</p>
          {(social.captionExamples || []).map((ex, i) => (
            <div key={i} className="row" style={{ alignItems: 'flex-start', flexWrap: 'nowrap' }}>
              <textarea value={ex} style={{ minHeight: 140, flex: 1 }} aria-label={'Example ' + (i + 1)} onChange={(e) => setSocial({ ...social, captionExamples: social.captionExamples.map((x, j) => (j === i ? e.target.value : x)) })} />
              <button className="ghost sm" aria-label="Remove example" onClick={() => setSocial({ ...social, captionExamples: social.captionExamples.filter((_, j) => j !== i) })}>✕</button>
            </div>
          ))}
          {(social.captionExamples || []).length < 5 && <div><button className="sm" onClick={() => setSocial({ ...social, captionExamples: [...(social.captionExamples || []), ''] })}>Add example</button></div>}
          <label className="field">Sign-off lines (one per line, the AI picks one)<textarea value={(social.taglines || []).join('\n')} style={{ minHeight: 60 }} onChange={(e) => setSocial({ ...social, taglines: e.target.value.split('\n') })} /></label>
          <label className="field">Also always mention (optional)<input value={social.captionAlways || ''} onChange={(e) => setSocial({ ...social, captionAlways: e.target.value })} /></label>
          <label className="field">Never say (comma separated)<input value={social.captionNever.join(', ')} onChange={(e) => setSocial({ ...social, captionNever: list(e.target.value) })} /></label>
        </section>
        <section className="card">
          <h3>Defaults for new reels</h3>
          {[['facebook', 'Post to Facebook too'], ['shareToFeed', 'Show in main feed'], ['story', 'Share to Story'], ['youtube', 'Post to YouTube Shorts']].map(([k, l]) => (
            <label key={k} className="check"><input type="checkbox" checked={!!social.defaults[k]} onChange={(e) => setSocial({ ...social, defaults: { ...social.defaults, [k]: e.target.checked } })} />{l}</label>
          ))}
        </section>
        <section className="card">
          <h3>Branding</h3>
          <label className="field">App name<input value={app.appName} onChange={(e) => setApp({ ...app, appName: e.target.value })} /></label>
          <label className="field">Logo address<input value={app.logoUrl} onChange={(e) => setApp({ ...app, logoUrl: e.target.value })} /></label>
          <label className="field">Instagram hour shift to IST (minutes)<input type="number" value={social.tzShiftMinutes ?? 810} onChange={(e) => setSocial({ ...social, tzShiftMinutes: Number(e.target.value) })} /></label>
          <div className="small muted">Instagram reports follower hours in US Pacific time; 810 converts to IST (750 during US summer time).</div>
        </section>
      </div>
    </>
  )
}
