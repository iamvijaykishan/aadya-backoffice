import { useEffect, useRef, useState } from 'react'
import { api, fmtTime } from '../api.js'
import { useAction } from '../ui.jsx'

const mmss = (x) => `${Math.floor(x / 60)}:${String(Math.floor(x % 60)).padStart(2, '0')}`

// Google profiles card on a reel's Details page: the 30-second clip, re-trim, and each store's result.
export default function GoogleCard({ reel, onChange }) {
  const [info, setInfo] = useState(null)
  const [start, setStart] = useState(reel.googleStart || 0)
  const [run, busy] = useAction()
  const timer = useRef(null)
  const load = async () => {
    try { const d = await api(`/reels/${reel.id}/google-clip`); setInfo(d); return d } catch (e) { return null }
  }
  useEffect(() => {
    let alive = true
    const tick = async () => { const d = await load(); if (alive && d && d.state === 'processing') timer.current = setTimeout(tick, 8000) }
    tick()
    return () => { alive = false; clearTimeout(timer.current) }
  }, [reel.id, reel.googleClip?.jobId])

  const on = reel.googleOn !== false
  const c = info || {}
  const stores = Object.values(c.google || {})
  const retrim = () => run(async () => { const n = await api(`/reels/${reel.id}/google-clip`, { method: 'POST', body: { start } }); onChange(n) }, 'Making the new clip (about a minute)')
  const toggle = (v) => run(async () => { const n = await api(`/reels/${reel.id}`, { method: 'PATCH', body: { googleOn: v } }); onChange(n) })
  const postNow = () => run(async () => { const n = await api(`/reels/${reel.id}/google-post`, { method: 'POST' }); onChange(n); load() }, 'Sent to Google')

  return (
    <section className="card">
      <div className="row between"><h2>Google profiles</h2>
        <span className={'badge ' + (c.googlePostedAt ? 'teal' : c.state === 'error' ? 'danger' : '')}>
          {c.googlePostedAt ? 'Posted' : c.state === 'ready' ? 'Clip ready' : c.state === 'processing' ? `Making clip${c.progress ? ` ${c.progress}%` : ''}` : c.state === 'error' ? 'Clip failed' : on ? 'Clip made on approval' : 'Off'}</span></div>
      <label className="check"><input type="checkbox" checked={on} disabled={busy} onChange={(e) => toggle(e.target.checked)} />Post a 30-second clip to the store profiles</label>
      {on && <>
        {c.state === 'ready' && c.video && (
          <div className="row" style={{ alignItems: 'flex-start', flexWrap: 'nowrap', gap: 10 }}>
            <video src={c.video} poster={c.cover} controls playsInline style={{ width: 120, aspectRatio: '9/16', background: '#000', borderRadius: 8 }} />
            <div className="small">Clip {mmss(c.start || 0)} – {mmss(c.end || 30)} of the reel.<br />The cover photo is used for the Update post.</div>
          </div>
        )}
        {c.state === 'error' && <div className="note danger small">{c.error}</div>}
        <div className="row" style={{ alignItems: 'flex-end', flexWrap: 'nowrap', gap: 8 }}>
          <label className="field" style={{ flex: 1 }}>Start at (seconds)<input type="number" min={0} value={start} onChange={(e) => setStart(Math.max(0, Number(e.target.value) || 0))} /></label>
          <button disabled={busy || c.state === 'processing'} onClick={retrim}>{c.state ? 'Re-trim' : 'Make clip'}</button>
        </div>
        {stores.length > 0 && stores.map((x) => (
          <div key={x.store} className="row between small"><span>{x.store}</span>
            <span className={'badge ' + (x.post && x.media ? 'teal' : x.error ? 'danger' : '')} title={x.error}>{x.post && x.media ? `Posted ${x.at ? fmtTime(x.at) : ''}` : x.error ? 'Failed' : 'Pending'}</span></div>
        ))}
        {stores.some((x) => x.error) && <div className="note danger small">{stores.find((x) => x.error).error}</div>}
        {c.state === 'ready' && !c.googlePostedAt && <button className="primary" disabled={busy} onClick={postNow}>Post to Google now</button>}
        {!c.googlePostedAt && <span className="small muted">Otherwise it goes out on the next Google posting day set in Settings.</span>}
      </>}
    </section>
  )
}
