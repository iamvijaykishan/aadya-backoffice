import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, fmtTime, putFile } from '../api.js'
import { useT } from '../i18n.jsx'
import { Loading, Modal, Tabs, useAction, useApi } from '../ui.jsx'

export function SocialTabs() {
  const { t } = useT()
  return <Tabs items={[['/social', t('pipeline')], ['/social/calendar', t('socialCalendar')], ['/social/queue', t('queue')], ['/social/library', t('library')], ['/social/settings', t('settings')]]} />
}

export function Followers() {
  const st = useApi('/igstats')
  const d = st.data
  if (!d || d.followers == null) return null
  return (
    <a className="followers" href={'https://instagram.com/' + (d.username || 'gotoaadya')} target="_blank" rel="noreferrer" title={d.checkedAt ? 'Updated ' + fmtTime(d.checkedAt) : ''}>
      <strong className="num">{Number(d.followers).toLocaleString('en-IN')}</strong> followers <span className="muted">· @{d.username || 'gotoaadya'}</span>
    </a>
  )
}

export function PhonePreview({ src, caption, firstComment, vidRef, autoPlay }) {
  const [more, setMore] = useState(false)
  const lines = (caption || '').split('\n')
  const short = lines.slice(0, 2).join(' ').slice(0, 125)
  const cut = !more && ((caption || '').length > short.length)
  return (
    <div className="phone" aria-label="Instagram preview">
      <div className="phone-head"><span className="phone-av">A</span><strong>gotoaadya</strong></div>
      <div className="phone-video">{src ? <video ref={vidRef} key={src} src={src} controls autoPlay={autoPlay} playsInline preload="auto" /> : <div className="small" style={{ color: '#aaa' }}>Loading video…</div>}</div>
      <div className="phone-cap">
        <strong>gotoaadya</strong>{' '}
        {cut ? <>{short}… <button className="linkish" onClick={() => setMore(true)}>more</button></> : <span style={{ whiteSpace: 'pre-wrap' }}>{caption || <em className="muted">No caption yet</em>}</span>}
        {firstComment && <div className="phone-cmt"><strong>gotoaadya</strong> {firstComment}</div>}
      </div>
    </div>
  )
}

export function SocialHead({ sub, onUpload, extra }) {
  const { t } = useT()
  return (
    <div className="head">
      <div><h1>Social Media Publisher</h1>{sub && <div className="sub">{sub}</div>}</div>
      <div className="row"><Followers />{extra}{onUpload && <button className="primary" onClick={onUpload}>{t('upload')}</button>}</div>
    </div>
  )
}

function InboxCheck({ onAdded }) {
  const st = useApi('/reels/inbox-status')
  const [run, busy] = useAction()
  const check = () => run(async () => {
    const r = await api('/reels/check-inbox', { method: 'POST' })
    st.reload(); onAdded()
    return r
  }).then((r) => r && r.added === 0 && st.reload())
  const d = st.data
  return (
    <span className="row small muted">
      {d && <span>{d.waiting ? <strong style={{ color: 'var(--brand)' }}>{d.waiting} new in inbox · </strong> : null}Checked {d.lastCheck ? fmtTime(d.lastCheck) : 'not yet'} · daily at {d.hour}:00</span>}
      <button disabled={busy} onClick={check}>{busy ? 'Checking…' : 'Check inbox now'}</button>
    </span>
  )
}

export const REASONS = ['Audio or music', 'Cut or pacing', 'Text or spelling', 'Colour or lighting', 'Wrong product', 'Too long', 'Cover frame']

export function RejectModal({ reel, onClose, onDone }) {
  const { t } = useT()
  const [reasons, setReasons] = useState([])
  const [note, setNote] = useState('')
  const [err, setErr] = useState('')
  const [run, busy] = useAction()
  const send = () => {
    if (!reasons.length && !note.trim()) { setErr('Pick a reason or write a note for the editor'); return }
    run(async () => { await api(`/reels/${reel.id}/reject`, { method: 'POST', body: { reasons, note } }); onDone() }, 'Sent back to the editor')
  }
  return (
    <Modal title={`${t('reject')}: ${reel.title}`} onClose={onClose}>
      <div className="row">{REASONS.map((r) => (
        <button key={r} type="button" className={'sm' + (reasons.includes(r) ? ' primary' : '')} aria-pressed={reasons.includes(r)}
          onClick={() => { setErr(''); setReasons(reasons.includes(r) ? reasons.filter((x) => x !== r) : [...reasons, r]) }}>{r}</button>
      ))}</div>
      <label className="field">Note for the editor<textarea value={note} placeholder="Music is too loud over the price at 0:08" onChange={(e) => { setErr(''); setNote(e.target.value) }} /></label>
      {err && <div className="small" style={{ color: 'var(--danger)' }}>{err}</div>}
      <div className="row" style={{ justifyContent: 'flex-end' }}><button onClick={onClose}>{t('cancel')}</button><button className="primary" disabled={busy} onClick={send}>Send to editor</button></div>
    </Modal>
  )
}

export function UploadModal({ onClose, onDone, endpoint = '/reels/upload-url', confirm = (id) => `/reels/${id}/confirm`, reelId, raw = api }) {
  const [file, setFile] = useState(null)
  const [title, setTitle] = useState('')
  const [pct, setPct] = useState(0)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const go = async () => {
    if (!file) { setErr('Choose a video first'); return }
    if (file.size > 300 * 1024 * 1024) { setErr('Instagram reels must be under 300 MB'); return }
    setBusy(true); setErr('')
    try {
      const u = await raw(endpoint, { method: 'POST', body: { filename: file.name, size: file.size, contentType: file.type || 'video/mp4', title: title || undefined, reelId } })
      await putFile(u.url, file, setPct)
      await raw(confirm(u.id), { method: 'POST', body: { id: u.id, key: u.key, version: u.version } })
      onDone()
    } catch (e) { setErr(e.message) }
    setBusy(false)
  }
  return (
    <Modal title={reelId ? 'Upload fixed version' : 'Upload a reel'} onClose={busy ? () => {} : onClose}>
      <label className="field">Video (MP4, vertical 9:16, under 300 MB)<input type="file" accept="video/mp4,video/quicktime" onChange={(e) => { setErr(''); setFile(e.target.files[0]) }} /></label>
      {!reelId && <label className="field">Product name (optional)<input value={title} placeholder="Kaajal Ajrak StretchFit blouse" onChange={(e) => setTitle(e.target.value)} /></label>}
      {busy && <div className="bar" aria-label={`Uploading ${pct}%`}><span style={{ width: pct + '%' }} /></div>}
      {err && <div className="small" style={{ color: 'var(--danger)' }}>{err}</div>}
      <div className="row" style={{ justifyContent: 'flex-end' }}><button disabled={busy} onClick={onClose}>Cancel</button><button className="primary" disabled={busy} onClick={go}>{busy ? `Uploading ${pct}%` : 'Upload'}</button></div>
    </Modal>
  )
}


// a file name such as '2026 11 21 reel 01' or 'IMG_4432' must never be posted as the product name
export const isFileTitle = (t) => {
  t = (t || '').trim()
  if (t.replace(/[^A-Za-z]/g, '').length < 3) return true
  return [/\breel\s*\d+\b/i, /^\d{4}[\s_.-]\d{1,2}[\s_.-]\d{1,2}\b/, /\bv\d+\s*$/i, /^(img|vid|mov|dsc|pxl|video|clip|final|export|untitled|copy|whatsapp)(?=[\s_\-\d]|$)/i].some((re) => re.test(t))
}

const mmss = (x) => `${Math.floor(x / 60)}:${String(Math.floor(x % 60)).padStart(2, '0')}`

// Picks the Instagram thumbnail: the frame showing in the player when the button is pressed.
export function CoverPicker({ vidRef, coverMs, onChange }) {
  const ms = coverMs === '' || coverMs == null ? 2000 : Number(coverMs)
  const take = () => { const v = vidRef.current; if (v) onChange({ coverOffsetMs: Math.round(v.currentTime * 1000) }) }
  const show = () => { const v = vidRef.current; if (v) { v.pause(); v.currentTime = ms / 1000 } }
  return (
    <div className="gclip">
      <div className="row between"><strong className="small">Thumbnail (cover)</strong>
        <span className="small num">{mmss(ms / 1000)}{coverMs === '' || coverMs == null ? ' (default)' : ''}</span></div>
      <div className="row" style={{ gap: 6 }}>
        <button type="button" className="sm primary" onClick={take}>Use this frame as thumbnail</button>
        <button type="button" className="sm" onClick={show}>Show thumbnail</button>
      </div>
      <span className="small muted">Pause on the best frame, then press the button. Without a choice, the frame at 0:02 is used, because these reels start black.</span>
    </div>
  )
}

// Picks the 30-second window for the Google profiles clip, using the player above it.
export function GoogleClipPicker({ vidRef, start, on, onChange }) {
  const [dur, setDur] = useState(0)
  const stopAt = useRef(null)
  useEffect(() => {
    const t = setInterval(() => {
      const v = vidRef.current
      if (v && v.duration && isFinite(v.duration) && Math.abs(v.duration - dur) > 0.5) { setDur(v.duration); onChange({ durationSec: Math.round(v.duration * 10) / 10 }) }
      if (v && stopAt.current != null && v.currentTime >= stopAt.current) { v.pause(); stopAt.current = null }
    }, 250)
    return () => clearInterval(t)
  })
  const max = Math.max(0, Math.floor(dur - 30))
  const s = Math.min(start || 0, max)
  const end = dur ? Math.min(s + 30, dur) : s + 30
  const preview = () => { const v = vidRef.current; if (!v) return; v.currentTime = s; stopAt.current = end; v.play() }
  return (
    <div className="gclip">
      <label className="check"><input type="checkbox" checked={on} onChange={(e) => onChange({ googleOn: e.target.checked })} />Google profiles clip (30 sec)</label>
      {on && <>
        <input type="range" min={0} max={max} step={1} value={s} disabled={!dur || max === 0} aria-label="Clip start"
          onChange={(e) => onChange({ googleStart: Number(e.target.value) })} />
        <div className="row between small"><span className="num">{mmss(s)} – {mmss(end)}{dur ? ` of ${mmss(dur)}` : ''}</span>
          <button type="button" className="sm" disabled={!dur} onClick={preview}>▶ Preview clip</button></div>
        <span className="small muted">{!dur ? 'Loading the video…' : max === 0 ? 'The reel is 30 seconds or shorter, so all of it is used.' : 'Drag to choose the best 30 seconds. Made automatically when you approve.'}</span>
      </>}
    </div>
  )
}

const CAP_FIELDS = ['title', 'price', 'link', 'code', 'hashtagGroup', 'notes', 'sizes', 'shades', 'storeOnly']

export function ReviewMode({ reels, startId, onClose, onChanged }) {
  const cfg = useApi('/config')
  const groups = cfg.data?.social?.hashtagGroups || []
  const [ids] = useState(() => reels.map((r) => r.id))
  const [idx, setIdx] = useState(() => Math.max(0, reels.findIndex((r) => r.id === startId)))
  const [done, setDone] = useState({})
  const [urls, setUrls] = useState({})
  const [form, setForm] = useState({})
  const [rejectOpen, setRejectOpen] = useState(false)
  const [reasons, setReasons] = useState([])
  const [note, setNote] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)
  const vid = useRef(null)
  const [capTouched, setCapTouched] = useState(false)
  const [capInfo, setCapInfo] = useState(null)
  const [aiBusy, setAiBusy] = useState(false)
  const byId = Object.fromEntries(reels.map((r) => [r.id, r]))
  const id = ids[idx]
  const r = byId[id] || {}
  const left = ids.filter((x) => !done[x]).length
  const capBody = () => Object.fromEntries(CAP_FIELDS.map((k) => [k, form[k]]))
  // keep the caption in step with the product details until it is edited by hand (no AI cost here)
  useEffect(() => {
    if (capTouched || !id) return
    const t = setTimeout(async () => {
      try {
        const d = await api(`/reels/${id}/caption`, { method: 'POST', body: capBody() })
        setForm((f) => ({ ...f, caption: d.caption })); setCapInfo(d)
      } catch (e) { /* keep what we have */ }
    }, 400)
    return () => clearTimeout(t)
  }, [id, capTouched, ...CAP_FIELDS.map((k) => form[k])])
  const writeAi = async () => {
    setAiBusy(true); setMsg('')
    try {
      const d = await api(`/reels/${id}/caption`, { method: 'POST', body: { ...capBody(), ai: true } })
      setCapTouched(true); setForm((f) => ({ ...f, caption: d.caption })); setCapInfo(d)
    } catch (e) { setMsg(e.message) }
    setAiBusy(false)
  }
  const fetchProduct = async () => {
    if (!(form.link || '').trim()) return
    setMsg('')
    try {
      const n = await api(`/reels/${id}/product`, { method: 'POST', body: { link: form.link } })
      setForm((f) => ({ ...f, title: n.title || f.title, price: n.price || f.price, code: n.code || f.code, sizes: n.sizes || f.sizes, shades: n.shades || f.shades, link: n.link, storeOnly: false }))
      setCapTouched(false)
    } catch (e) { setMsg(e.message) }
  }

  const loadUrl = async (rid) => {
    if (!rid || urls[rid]) return
    try { const d = await api(`/reels/${rid}/download`); setUrls((u) => ({ ...u, [rid]: d.stream })) } catch (e) { /* shown on retry */ }
  }
  useEffect(() => {
    loadUrl(id); loadUrl(ids[idx + 1])
    const f0 = { title: isFileTitle(r.title) ? '' : (r.title || ''), code: r.code || '', price: r.price || '', link: r.link || '', hashtagGroup: r.hashtagGroup || '', caption: r.caption || '',
      notes: r.notes || '', sizes: r.sizes || '', shades: r.shades || '', storeOnly: !!r.storeOnly,
      googleOn: r.googleOn !== false, googleStart: r.googleStart || 0, durationSec: r.durationSec || '',
      coverOffsetMs: r.coverOffsetMs ?? '' }
    setCapInfo(null)
    setForm(f0)
    setCapTouched(!!r.caption)
    setRejectOpen(false); setReasons([]); setNote(''); setMsg('')
  }, [id])

  const next = () => {
    const after = ids.findIndex((x, i) => i > idx && !done[x])
    const before = ids.findIndex((x) => !done[x] && x !== id)
    const n = after >= 0 ? after : before
    if (n < 0) { onClose(); return }
    setIdx(n)
  }
  const saveDetails = async () => {
    const changed = Object.keys(form).filter((k) => String(form[k] || '') !== String(r[k] || '') && !(k === 'title' && !String(form.title || '').trim()))
    if (changed.length) await api(`/reels/${id}`, { method: 'PATCH', body: Object.fromEntries(changed.map((k) => [k, form[k]])) })
  }
  const act = async (kind) => {
    if (busy || done[id]) return
    if (kind === 'reject' && !reasons.length && !note.trim()) { setMsg('Pick a reason or write a note for the editor'); return }
    if (kind === 'approve' && isFileTitle(form.title)) { setMsg('Type the product name first (e.g. Banarasi Silk Stripe Blouse). The file name is never posted.'); return }
    setBusy(true); setMsg('')
    try {
      await saveDetails()
      if (kind === 'approve') await api(`/reels/${id}/approve`, { method: 'POST' })
      else if (kind === 'posted') await api(`/reels/${id}/mark-posted`, { method: 'POST', body: {} })
      else await api(`/reels/${id}/reject`, { method: 'POST', body: { reasons, note } })
      setDone((d) => ({ ...d, [id]: kind })); onChanged()
      setBusy(false); next()
    } catch (e) { setMsg(e.message); setBusy(false) }
  }

  useEffect(() => {
    const onKey = (e) => {
      if (['INPUT', 'TEXTAREA'].includes(e.target.tagName)) return
      const v = vid.current
      if (e.key === 'Escape') onClose()
      else if (e.key === 'ArrowRight') next()
      else if (e.key === 'ArrowLeft') setIdx((i) => Math.max(0, i - 1))
      else if (e.key === 'a' || e.key === 'A') act('approve')
      else if (e.key === 'r' || e.key === 'R') setRejectOpen(true)
      else if (e.key === 'p' || e.key === 'P') act('posted')
      else if (e.key === ' ' && v) { e.preventDefault(); v.paused ? v.play() : v.pause() }
      else if (e.key === 'm' && v) v.muted = !v.muted
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  const f = (k, label, ph) => <label className="field">{label}<input value={form[k] || ''} placeholder={ph} onChange={(e) => setForm({ ...form, [k]: e.target.value })} /></label>
  return (
    <div className="review-mode" role="dialog" aria-label="Review reels">
      <div className="rm-top">
        <strong>Review · {idx + 1} of {ids.length}</strong><span className="small muted">{left} left</span>
        <span className="small muted rm-keys">A approve · R reject · P already posted · → next · ← back · Space play/pause · M mute</span>
        <button className="ghost" onClick={onClose} aria-label="Close review">✕ Close</button>
      </div>
      <div className="rm-body">
        <div className="rm-video">
          <PhonePreview src={urls[id]} caption={form.caption} vidRef={vid} autoPlay />
        </div>
        <div className="rm-side">
          <div className="row between"><h2 style={{ margin: 0, fontSize: 18 }}>{isFileTitle(form.title) ? 'Needs a product name' : form.title}</h2><span className="badge">v{r.version || 1}</span></div>
          {done[id] && <span className={'badge ' + (done[id] === 'approve' ? 'teal' : 'warn')}>{done[id] === 'approve' ? 'Approved' : done[id] === 'posted' ? 'Filed as already posted' : 'Sent to editor'}</span>}
          {r.tooBig && <span className="badge danger">Over 300 MB: Instagram will refuse it</span>}
          {f('title', 'Product name (needed to approve)', 'Kaajal Ajrak StretchFit blouse')}
          {isFileTitle(r.title) && <span className="small muted" style={{ marginTop: -8 }}>File: {r.title}</span>}
          {form.title && isFileTitle(form.title) && <span className="small" style={{ color: 'var(--danger)', marginTop: -8 }}>That looks like a file name. Use the product's name.</span>}
          <label className="check"><input type="checkbox" checked={!!form.storeOnly} onChange={(e) => setForm({ ...form, storeOnly: e.target.checked, link: e.target.checked ? '' : form.link })} />Store only (not on the website)</label>
          {!form.storeOnly && <label className="field">Website link (optional, fills the details)<span className="row" style={{ gap: 6, flexWrap: 'nowrap' }}>
            <input value={form.link || ''} placeholder="https://goaadya.com/products/…" onChange={(e) => setForm({ ...form, link: e.target.value })} onBlur={fetchProduct} />
            <button type="button" className="sm" onClick={fetchProduct}>Fetch</button></span></label>}
          <div className="row" style={{ gap: 8 }}>{f('price', 'Price (₹)', '1299')}{f('code', 'Product code', 'AB-1042')}</div>
          <div className="row" style={{ gap: 8 }}>{f('sizes', 'Sizes', '32–38')}{f('shades', 'No. of shades', '9')}</div>
          {f('notes', 'About it (fabric, fit, occasion)', 'Banarasi silk stripe, front buttons, for weddings')}
          <CoverPicker vidRef={vid} coverMs={form.coverOffsetMs} onChange={(ch) => setForm((f) => ({ ...f, ...ch }))} />
          <GoogleClipPicker vidRef={vid} start={form.googleStart} on={form.googleOn !== false} onChange={(ch) => setForm((f) => ({ ...f, ...ch }))} />
          <label className="field">Hashtags<select value={form.hashtagGroup || ''} onChange={(e) => setForm({ ...form, hashtagGroup: e.target.value })}>
            <option value="">None</option>{groups.map((g) => <option key={g.name} value={g.name}>{g.name}</option>)}</select></label>
          <label className="field">
            <span className="row between">Caption (what gets posted)<span className="row" style={{ gap: 10 }}>
              {capTouched && <button type="button" className="linkish small" onClick={() => setCapTouched(false)}>Rebuild from details</button>}
              <button type="button" className="sm" disabled={aiBusy || !form.title} onClick={writeAi}>{aiBusy ? 'Writing…' : '✨ Write with AI'}</button></span></span>
            <textarea value={form.caption || ''} style={{ minHeight: 130 }} onChange={(e) => { setCapTouched(true); setForm({ ...form, caption: e.target.value }) }} />
            <span className="small muted">{(form.caption || '').length} / 2,200 · {capTouched ? 'your edits or the AI version are kept' : 'fills in from the details above until you edit it'}{capInfo?.added?.length ? ` · added back: ${capInfo.added.join(', ')}` : ''}{capInfo && !capInfo.offerActive ? ' · offer has ended, so it is left out' : ''}</span>
            {capInfo?.banned?.length > 0 && <span className="small" style={{ color: 'var(--danger)' }}>Remove: {capInfo.banned.join(', ')}</span>}
          </label>
          {!rejectOpen ? (
            <div className="row">
              <button className="primary" disabled={busy || !!done[id]} onClick={() => act('approve')}>✓ Approve (A)</button>
              <button disabled={busy || !!done[id]} onClick={() => setRejectOpen(true)}>✕ Reject (R)</button>
              <button disabled={busy || !!done[id]} onClick={() => act('posted')} title="Already on Instagram: file it under Published without posting again">Already posted (P)</button>
              <button className="ghost" onClick={next}>Skip →</button>
            </div>
          ) : (
            <div className="rm-reject">
              <div className="small"><strong>What needs fixing?</strong></div>
              <div className="row">{REASONS.map((x) => (
                <button key={x} type="button" className={'sm' + (reasons.includes(x) ? ' primary' : '')} aria-pressed={reasons.includes(x)}
                  onClick={() => { setMsg(''); setReasons(reasons.includes(x) ? reasons.filter((y) => y !== x) : [...reasons, x]) }}>{x}</button>
              ))}</div>
              <textarea value={note} placeholder="Music is too loud over the price at 0:08" onChange={(e) => { setMsg(''); setNote(e.target.value) }} />
              <div className="row">
                <button className="primary" disabled={busy} onClick={() => act('reject')}>Send to editor</button>
                <button className="ghost" onClick={() => setRejectOpen(false)}>Cancel</button>
              </div>
            </div>
          )}
          {msg && <div className="small" style={{ color: 'var(--danger)' }}>{msg}</div>}
          <Link className="small" to={'/social/reel/' + id} onClick={onClose}>Open full details (caption, platforms, schedule)</Link>
        </div>
      </div>
    </div>
  )
}

export function WatchModal({ item, onClose }) {
  const [src, setSrc] = useState(null)
  useEffect(() => { api(`/reels/${item.id}/download`).then((d) => setSrc(d.stream)).catch(() => {}) }, [item.id])
  useEffect(() => { const k = (e) => e.key === 'Escape' && onClose(); window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k) }, [])
  return (
    <div className="review-mode" role="dialog" aria-label={'Watch ' + item.title}>
      <div className="rm-top"><strong>{item.title}</strong><span className="small muted">{item.folder} · v{item.version || 1}</span>
        <button className="ghost" style={{ marginLeft: 'auto' }} onClick={onClose}>✕ Close</button></div>
      <div className="rm-video" style={{ flex: 1 }}>{src ? <video src={src} controls autoPlay playsInline /> : <div className="small muted">Loading video…</div>}</div>
    </div>
  )
}

function Player({ id }) {
  const [src, setSrc] = useState(null)
  if (!src) return <button className="sm" onClick={async () => setSrc((await api(`/reels/${id}/download`)).stream)}>▶ Play</button>
  return <video src={src} controls playsInline autoPlay muted />
}

export default function Pipeline() {
  const { t } = useT()
  const nav = useNavigate()
  const reels = useApi('/reels')
  const [run, busy] = useAction()
  const [upload, setUpload] = useState(false)
  const [rejecting, setRejecting] = useState(null)
  const [reviewing, setReviewing] = useState(null)

  const list = reels.data || []
  const by = (s) => list.filter((r) => s.includes(r.status))
  const stack = by(['approved']).sort((a, b) => (a.order || 0) - (b.order || 0))
  const move = (i, d) => {
    const ids = stack.map((r) => r.id)
    const j = i + d
    if (j < 0 || j >= ids.length) return
    ;[ids[i], ids[j]] = [ids[j], ids[i]]
    run(async () => { await api('/reels/reorder', { method: 'POST', body: { ids } }); reels.reload() })
  }
  const approve = (r) => run(async () => { await api(`/reels/${r.id}/approve`, { method: 'POST' }); reels.reload() }, 'Approved and added to the stack')

  const published = by(['published', 'publishing', 'failed']).sort((a, b) => (b.publishedAt || b.updatedAt || '').localeCompare(a.publishedAt || a.updatedAt || '')).slice(0, 12)
  return (
    <>
      <SocialHead sub={`${by(['review']).length} to review · ${stack.length} approved · ${by(['rejected']).length} with editor`} onUpload={() => setUpload(true)} extra={<InboxCheck onAdded={reels.reload} />} />
      <SocialTabs />
      {!reels.data ? <Loading error={reels.error} /> : (
        <div className="kanban">
          <section className="col" aria-label={t('inReview')}>
            <div className="ch"><span>{t('inReview')}</span><span className="row" style={{ gap: 6 }}><span className="badge">{by(['review']).length}</span>{by(['review']).length > 0 && <button className="sm primary" onClick={() => setReviewing(by(['review'])[0].id)}>▶ Start review</button>}</span></div>
            {by(['review']).map((r) => (
              <div key={r.id} className="reel">
                <div className="row between"><strong>{r.title}</strong><span className="badge">v{r.version || 1}</span></div>
                {r.tooBig && <span className="badge danger">Over 300 MB: Instagram will refuse it</span>}
                <button className="rm-thumb" onClick={() => setReviewing(r.id)} aria-label={'Watch ' + r.title}>▶ Watch &amp; review</button>
                <div className="small muted">{[r.code, r.price && '₹' + r.price].filter(Boolean).join(' · ') || 'No details yet'}</div>
                <div className="row">
                  <button className="sm primary" disabled={busy} onClick={() => approve(r)}>{t('approve')}</button>
                  <button className="sm" onClick={() => setRejecting(r)}>{t('reject')}</button>
                  <Link className="btn sm" style={{ minHeight: 30, fontSize: 12 }} to={'/social/reel/' + r.id}>Details</Link>
                </div>
              </div>
            ))}
            {!by(['review']).length && <div className="small muted" style={{ padding: 6 }}>Nothing waiting.</div>}
          </section>
          <section className="col" aria-label={t('rejected')}>
            <div className="ch"><span>{t('rejected')}</span><span className="badge">{by(['rejected']).length}</span></div>
            {by(['rejected']).map((r) => (
              <div key={r.id} className="reel">
                <strong>{r.title}</strong>
                <div className="row">{(r.rejectReasons || []).map((x) => <span key={x} className="badge warn">{x}</span>)}</div>
                {r.rejectNote && <div className="small">{r.rejectNote}</div>}
                <div className="small muted">Sent {fmtTime(r.rejectedAt)}</div>
              </div>
            ))}
          </section>
          <section className="col" aria-label={t('approved')}>
            <div className="ch"><span>{t('approved')}</span><span className="badge">{stack.length}</span></div>
            {stack.map((r, i) => (
              <div key={r.id} className="reel" style={{ cursor: 'pointer' }} onClick={() => nav('/social/reel/' + r.id)}>
                <div className="row between"><strong>#{i + 1} {r.title}</strong>
                  <span className="row" onClick={(e) => e.stopPropagation()}>
                    <button className="ghost sm" aria-label="Move up" disabled={busy || i === 0} onClick={() => move(i, -1)}>↑</button>
                    <button className="ghost sm" aria-label="Move down" disabled={busy || i === stack.length - 1} onClick={() => move(i, 1)}>↓</button>
                  </span></div>
                <div className="small">
                  {r.mode === 'fixed' ? <span className="badge solid">Fixed · {fmtTime(r.fixedAt)}</span>
                    : r.mode === 'now' ? <span className="badge solid">Posting now</span>
                    : r.slotAt ? <span className="badge teal">{r.lockedAt ? 'Locked' : 'Auto'} · {fmtTime(r.slotAt)}{r.slotPct ? ` · ${r.slotPct}%` : ''}</span>
                    : <span className="badge">Waiting for a slot</span>}
                </div>
              </div>
            ))}
            {!stack.length && <div className="small muted" style={{ padding: 6 }}>Approve reels to fill the stack.</div>}
          </section>
          <section className="col" aria-label={t('published')}>
            <div className="ch"><span>{t('published')}</span><span className="badge">{by(['published']).length}</span></div>
            {published.map((r) => (
              <Link key={r.id} to={'/social/reel/' + r.id} className="reel" style={{ textDecoration: 'none', color: 'inherit' }}>
                <div className="row between"><strong>{r.title}</strong>
                  <span className={'badge ' + (r.status === 'published' ? 'teal' : r.status === 'failed' ? 'danger' : 'warn')}>{r.status === 'published' ? 'Done' : r.status === 'failed' ? 'Failed' : 'Posting…'}</span></div>
                <div className="small muted">{r.postedOutside ? 'Posted earlier, outside the app' : fmtTime(r.publishedAt || r.updatedAt)}</div>
                {r.stats && <div className="small num">{r.stats.views ?? '–'} views · {r.stats.likes ?? '–'} likes · {r.stats.saved ?? '–'} saves</div>}
              </Link>
            ))}
          </section>
        </div>
      )}
      {upload && <UploadModal onClose={() => setUpload(false)} onDone={() => { setUpload(false); reels.reload() }} />}
      {reviewing && <ReviewMode reels={by(['review'])} startId={reviewing} onClose={() => setReviewing(null)} onChanged={reels.reload} />}
      {rejecting && <RejectModal reel={rejecting} onClose={() => setRejecting(null)} onDone={() => { setRejecting(null); reels.reload() }} />}
    </>
  )
}
