import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { api, fmtTime } from '../api.js'
import { useT } from '../i18n.jsx'
import { Loading, useAction, useApi } from '../ui.jsx'
import { isFileTitle, PhonePreview, RejectModal, SocialHead, SocialTabs } from './Pipeline.jsx'
import GoogleCard from './GoogleCard.jsx'

const STEP_LABEL = { ig: 'Instagram reel', story: 'Instagram story', fb: 'Facebook reel', yt: 'YouTube Shorts' }
const stepState = (k, s) => (k === 'yt' && s.state === 'processing' && s.jobId ? 'removing music…' : s.state === 'blocked' ? 'blocked' : s.state)

export default function Compose() {
  const { id } = useParams()
  const nav = useNavigate()
  const { t } = useT()
  const reels = useApi('/reels')
  const cfg = useApi('/config')
  const [r, setR] = useState(null)
  const [src, setSrc] = useState(null)
  const [capInfo, setCapInfo] = useState(null)
  const [mode, setMode] = useState('auto')
  const [at, setAt] = useState('')
  const [rejecting, setRejecting] = useState(false)
  const [run, busy] = useAction()

  useEffect(() => {
    const found = (reels.data || []).find((x) => x.id === id)
    if (found) { setR(found); setMode(found.mode || 'auto'); if (found.fixedAt) setAt(found.fixedAt.slice(0, 16)) }
  }, [reels.data, id])
  useEffect(() => { api(`/reels/${id}/download`).then((d) => setSrc(d.stream)).catch(() => {}) }, [id])

  if (!r || !cfg.data) return <><SocialHead /><SocialTabs /><Loading error={reels.error || (reels.data && 'Reel not found')} /></>
  const social = cfg.data.social
  const set = (k, v) => setR({ ...r, [k]: v })
  const setP = (k, v) => setR({ ...r, platforms: { ...(r.platforms || {}), [k]: v } })
  const fields = ['title', 'code', 'link', 'price', 'notes', 'sizes', 'shades', 'storeOnly', 'coverOffsetMs', 'caption', 'firstComment', 'hashtagGroup', 'platforms', 'collaborators', 'ytTitle']
  const saveDetails = () => api('/reels/' + r.id, { method: 'PATCH', body: Object.fromEntries(fields.map((k) => [k, r[k]])) })
  const save = () => run(async () => { setR(await saveDetails()) }, 'Saved')
  const draft = (ai) => run(async () => {
    await saveDetails()
    const d = await api(`/reels/${r.id}/caption`, { method: 'POST', body: { ai } })
    setR((x) => ({ ...x, caption: d.caption })); setCapInfo(d)
  })
  const fetchProduct = () => run(async () => {
    if (!(r.link || '').trim()) return
    await saveDetails()
    const n = await api(`/reels/${r.id}/product`, { method: 'POST', body: { link: r.link } })
    setR((x) => ({ ...x, title: n.title, price: n.price, code: n.code, sizes: n.sizes, shades: n.shades, link: n.link, storeOnly: false }))
  }, 'Details filled from the website')
  const approve = () => run(async () => { await saveDetails(); setR(await api(`/reels/${r.id}/approve`, { method: 'POST' })); reels.reload() }, 'Approved')
  const schedule = () => run(async () => {
    await saveDetails()
    const body = { mode }
    if (mode === 'fixed') body.at = at ? at + ':00+05:30' : null
    setR(await api(`/reels/${r.id}/schedule`, { method: 'POST', body }))
    reels.reload()
  }, mode === 'now' ? 'Posting within 5 minutes' : 'Schedule saved')
  const lock = () => run(async () => setR(await api(`/reels/${r.id}/lock`, { method: 'POST' })), 'Time locked')
  const retry = () => run(async () => setR(await api(`/reels/${r.id}/retry`, { method: 'POST' })), 'Retrying within 5 minutes')
  const refresh = () => run(async () => { await api(`/reels/${r.id}/refresh`, { method: 'POST' }); nav('/social') }, 'Added to the stack as a Back in stock repost')
  const remove = () => { if (window.confirm('Delete this reel?')) run(async () => { await api('/reels/' + r.id, { method: 'DELETE' }); nav('/social') }, 'Deleted') }
  const back = () => run(async () => { setR(await api(`/reels/${r.id}/back-to-review`, { method: 'POST' })); reels.reload() })

  const editable = ['review', 'rejected', 'approved', 'failed'].includes(r.status)
  const p = r.platforms || {}
  const capLen = (r.caption || '').length

  return (
    <>
      <SocialHead sub={<>{r.title} · <span className="badge teal">{r.status}</span> · v{r.version || 1}</>} />
      <SocialTabs />
      <div className="grid" style={{ gridTemplateColumns: 'minmax(220px, 300px) minmax(0, 1fr) minmax(260px, 340px)', alignItems: 'start' }}>
        <section className="card">
          <PhonePreview src={src} caption={r.caption} firstComment={r.firstComment} />
          <div className="small muted">{r.size ? (r.size / 1048576).toFixed(1) + ' MB' : ''} · uploaded {fmtTime(r.createdAt)}</div>
          {r.status === 'review' && <div className="row"><button className="primary" disabled={busy} onClick={approve}>{t('approve')}</button><button onClick={() => setRejecting(true)}>{t('reject')}</button></div>}
        </section>

        <section className="card">
          <h2>Details from the team</h2>
          <label className="field">Product name<input disabled={!editable} value={r.title || ''} placeholder="Kaajal Ajrak StretchFit blouse" onChange={(e) => set('title', e.target.value)} />
            {isFileTitle(r.title) && <span className="small" style={{ color: 'var(--danger)' }}>This is still the file name. Type the product's name: it's needed to approve and is used for the YouTube title.</span>}</label>
          <label className="check"><input type="checkbox" disabled={!editable} checked={!!r.storeOnly} onChange={(e) => setR({ ...r, storeOnly: e.target.checked, link: e.target.checked ? '' : r.link })} />Store only (not on the website)</label>
          {!r.storeOnly && <label className="field">Website link (optional, fills the details)<span className="row" style={{ gap: 6, flexWrap: 'nowrap' }}>
            <input disabled={!editable} value={r.link || ''} placeholder="https://goaadya.com/products/…" onChange={(e) => set('link', e.target.value)} />
            <button className="sm" disabled={!editable || busy} onClick={fetchProduct}>Fetch</button></span></label>}
          <div className="row">
            <label className="field" style={{ flex: 1 }}>Price ₹<input disabled={!editable} inputMode="numeric" value={r.price || ''} onChange={(e) => set('price', e.target.value)} /></label>
            <label className="field" style={{ flex: 2 }}>Code<input disabled={!editable} value={r.code || ''} placeholder="SFB-BLK-AJR-038" onChange={(e) => set('code', e.target.value)} /></label>
          </div>
          <div className="row">
            <label className="field" style={{ flex: 1 }}>Sizes<input disabled={!editable} value={r.sizes || ''} placeholder="32–38" onChange={(e) => set('sizes', e.target.value)} /></label>
            <label className="field" style={{ flex: 1 }}>No. of shades<input disabled={!editable} value={r.shades || ''} placeholder="9" onChange={(e) => set('shades', e.target.value)} /></label>
          </div>
          <label className="field">About it (fabric, fit, colours, occasion)<input disabled={!editable} value={r.notes || ''} placeholder="Multicolour, traditional patterns, golden detailing, festive" onChange={(e) => set('notes', e.target.value)} /></label>
          <div className="row between"><h2>{t('caption')}</h2><span className="row">
            <button className="sm" disabled={!editable || busy} onClick={() => draft(false)}>Draft from details</button>
            <button className="sm" disabled={!editable || busy} onClick={() => draft(true)}>Write with AI</button></span></div>
          <textarea disabled={!editable} value={r.caption || ''} onChange={(e) => set('caption', e.target.value)} style={{ minHeight: 160 }} />
          <div className="small muted num">{capLen} / 2,200 characters{capInfo?.added?.length ? ` · added back: ${capInfo.added.join(', ')}` : ''}</div>
          {capInfo?.banned?.length > 0 && <div className="small" style={{ color: 'var(--danger)' }}>Remove: {capInfo.banned.join(', ')}</div>}
          <label className="field">Hashtag group<select disabled={!editable} value={r.hashtagGroup || ''} onChange={(e) => set('hashtagGroup', e.target.value)}>
            <option value="">None</option>{(social.hashtagGroups || []).map((g) => <option key={g.name} value={g.name}>{g.name}</option>)}</select></label>
          <label className="field">First comment (optional)<input disabled={!editable} value={r.firstComment || ''} onChange={(e) => set('firstComment', e.target.value)} /></label>
          <label className="field">Collaborators (up to 3 usernames, comma separated)<input disabled={!editable} value={(r.collaborators || []).join(', ')} onChange={(e) => set('collaborators', e.target.value.split(',').map((x) => x.trim().replace('@', '')).filter(Boolean).slice(0, 3))} /></label>
          {editable && <div><button disabled={busy} onClick={save}>{t('save')}</button></div>}
        </section>

        <aside className="stack">
          <section className="card">
            <h2>Where it goes</h2>
            <label className="check"><input type="checkbox" checked disabled />Instagram reel</label>
            <label className="check"><input type="checkbox" disabled={!editable} checked={p.shareToFeed !== false} onChange={(e) => setP('shareToFeed', e.target.checked)} />Show in main feed</label>
            <label className="check"><input type="checkbox" disabled={!editable} checked={!!p.story} onChange={(e) => setP('story', e.target.checked)} />Share to Story too</label>
            <label className="check"><input type="checkbox" disabled={!editable} checked={!!p.facebook} onChange={(e) => setP('facebook', e.target.checked)} />Facebook reel</label>
            <label className="check"><input type="checkbox" disabled={!editable} checked={!!p.youtube} onChange={(e) => setP('youtube', e.target.checked)} />YouTube Shorts</label>
            <label className="field">Thumbnail at (seconds into the reel)<input disabled={!editable} type="number" min={0} step={0.5}
              value={r.coverOffsetMs == null || r.coverOffsetMs === '' ? '' : Number(r.coverOffsetMs) / 1000} placeholder="2 (default)"
              onChange={(e) => set('coverOffsetMs', e.target.value === '' ? '' : Math.round(Number(e.target.value) * 1000))} /></label>
            {p.youtube && <label className="check"><input type="checkbox" disabled={!editable} checked={r.ytNoMusic !== false} onChange={(e) => set('ytNoMusic', e.target.checked)} />Post to YouTube without the music (film songs get Shorts blocked). Untick only for royalty-free music.</label>}
            {p.story && Number(r.durationSec) > 60 && <div className="small muted">Stories can be at most 60 seconds, so the Story uses this reel's 30-second Google clip.</div>}
            {p.youtube && <label className="field">YouTube title<input disabled={!editable} maxLength={100} value={r.ytTitle || ''} placeholder={(r.title || '') + ' · AADYA #Shorts'} onChange={(e) => set('ytTitle', e.target.value)} /></label>}
          </section>

          {['approved', 'publishing', 'published', 'failed'].includes(r.status) && <GoogleCard reel={r} onChange={(n) => setR(n)} />}

          {['approved', 'failed'].includes(r.status) && (
            <section className="card">
              <h2>When to post</h2>
              <div className="row" role="radiogroup">
                {[['now', t('publishNow')], ['fixed', t('fixedTime')], ['auto', t('autopilot')]].map(([k, l]) => (
                  <button key={k} role="radio" aria-checked={mode === k} className={'sm' + (mode === k ? ' primary' : '')} onClick={() => setMode(k)}>{l}</button>
                ))}
              </div>
              {mode === 'fixed' && <label className="field">Date and time (IST)<input type="datetime-local" value={at} onChange={(e) => setAt(e.target.value)} /></label>}
              {mode === 'auto' && (
                <div className="note teal">
                  {r.slotAt ? <>Predicted {fmtTime(r.slotAt)}{r.slotPct ? ` · ${r.slotPct}% of followers online` : ''}. {r.lockedAt ? 'Locked.' : `Locks at ${social.lockHour}:00 on the day.`}</> : 'Gets the next best slot after the reels above it in the stack.'}
                </div>
              )}
              <button className="primary" disabled={busy || (mode === 'fixed' && !at)} onClick={schedule}>{mode === 'now' ? t('publishNow') : t('save')}</button>
              {mode === 'auto' && r.slotAt && !r.lockedAt && <button disabled={busy} onClick={lock}>Lock this time now</button>}
              <button className="ghost" disabled={busy} onClick={back}>Move back to review</button>
            </section>
          )}

          {r.steps && (
            <section className="card">
              <h2>Posting</h2>
              {Object.entries(r.steps).map(([k, s]) => (
                <div key={k} className="stack" style={{ gap: 2 }}>
                  <div className="row between small"><span>{STEP_LABEL[k]}</span>
                    <span className={'badge ' + (s.state === 'done' ? 'teal' : ['failed', 'blocked'].includes(s.state) ? 'danger' : '')} title={s.error}>{stepState(k, s)}</span></div>
                  {s.error && s.state !== 'done' && <span className="small muted">{s.error}</span>}
                  {k === 'yt' && s.state === 'done' && s.file && <span className="small muted">Uploaded without music{s.checkedAt ? ' · checked, playing fine' : ''}</span>}
                  {k === 'yt' && s.state === 'done' && !s.file && s.checkedAt && <span className="small muted">Checked, playing fine</span>}
                  {k === 'yt' && s.replaced?.length > 0 && <span className="small muted">Replaced a blocked Short ({s.replaced.join(', ')}). Delete it in YouTube Studio.</span>}
                  {k === 'story' && s.file && s.file.includes('-google') && <span className="small muted">Posted the 30-second clip (reel is over 60 seconds)</span>}
                </div>
              ))}
              {r.lastError && <div className="note danger small">{r.lastError}</div>}
              {r.permalink && <a href={r.permalink} target="_blank" rel="noreferrer">View on Instagram ↗</a>}
              {r.status === 'published' && r.steps?.yt?.state !== 'done' && (
                <button disabled={busy} onClick={() => run(async () => { const n = await api(`/reels/${r.id}/youtube-now`, { method: 'POST' }); setR(n) }, 'Queued for YouTube (uploads within 5 minutes)')}>Post to YouTube now</button>)}
              {r.steps?.yt?.videoId && <a href={`https://studio.youtube.com/video/${r.steps.yt.videoId}/edit`} target="_blank" rel="noreferrer">Open in YouTube Studio ↗</a>}
              {r.status === 'failed' && <button className="primary" disabled={busy} onClick={retry}>Retry</button>}
            </section>
          )}
          {r.status === 'published' && (
            <section className="card">
              <h2>Bring it back</h2>
              <p className="small muted" style={{ margin: 0 }}>Quick refresh adds a "Back in stock" repost to the stack. Allowed 6 weeks after posting, twice at most.</p>
              <button disabled={busy} onClick={refresh}>Quick refresh repost</button>
            </section>
          )}
          {!['publishing', 'published'].includes(r.status) && <button className="danger" disabled={busy} onClick={remove}>{t('delete')}</button>}
        </aside>
      </div>
      {rejecting && <RejectModal reel={r} onClose={() => setRejecting(false)} onDone={() => { setRejecting(false); nav('/social') }} />}
    </>
  )
}
