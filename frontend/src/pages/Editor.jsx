import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api, fmtTime } from '../api.js'
import { LANGS, useT } from '../i18n.jsx'
import { UploadModal } from './Pipeline.jsx'

// Public page for the video editor: no login, protected by the link token.
export default function Editor() {
  const { token } = useParams()
  const { t, lang, setLang } = useT()
  const [d, setD] = useState(null)
  const [err, setErr] = useState('')
  const [upload, setUpload] = useState(null)
  const [done, setDone] = useState({})
  const load = useCallback(() => api('/editor/' + token).then(setD).catch((e) => setErr(e.message)), [token])
  useEffect(() => { load() }, [load])

  const days = d ? Math.max(0, Math.ceil((new Date(d.expires) - new Date()) / 86400000)) : 0
  return (
    <div style={{ maxWidth: 760, margin: '0 auto', padding: '24px 16px 60px', display: 'flex', flexDirection: 'column', gap: 18 }}>
      <header className="row between">
        <img src={d?.logoUrl || '/brand/logo.png'} alt="AADYA" style={{ height: 44 }} />
        <div className="langs" role="group" aria-label="Language">{LANGS.map(([k, l]) => <button key={k} className={lang === k ? 'on' : ''} onClick={() => setLang(k)}>{l}</button>)}</div>
      </header>
      {err ? <div className="note danger">{err}</div> : !d ? <div className="muted">Loading…</div> : <>
        <div className="row between">
          <div><h1>{t('reworkTitle')}</h1><div className="small muted">Link expires in {days} days</div></div>
          <button className="primary" onClick={() => setUpload({})}>{t('uploadNew')}</button>
        </div>
        {d.rework.length === 0 && <div className="empty">Nothing to fix right now. Thank you!</div>}
        {d.rework.map((r) => (
          <section key={r.id} className="card">
            <div className="row between"><h2>{r.title}</h2><span className="badge">v{r.version}</span></div>
            <div className="row">{r.reasons.map((x) => <span key={x} className="badge warn">{x}</span>)}</div>
            {r.note && <div className="note">{r.note}</div>}
            <div className="small muted">Sent back {fmtTime(r.rejectedAt)}</div>
            {done[r.id] ? <div className="note teal">Version {r.version + 1} uploaded. AADYA will review it.</div> : (
              <div className="row">
                <a className="btn" href={r.download}>{t('download')}</a>
                <button className="primary" onClick={() => setUpload({ reelId: r.id })}>{t('uploadFixed')}</button>
              </div>
            )}
          </section>
        ))}
        {d.recent.length > 0 && (
          <section className="card">
            <h2>Recently sent</h2>
            {d.recent.map((r) => <div key={r.id} className="row between small"><span>{r.title} · v{r.version}</span><span className="badge">{r.status === 'review' ? 'In review' : r.status === 'approved' ? 'Approved' : 'Posted'}</span></div>)}
          </section>
        )}
      </>}
      {upload && (
        <UploadModal reelId={upload.reelId} endpoint={`/editor/${token}/upload-url`} confirm={() => `/editor/${token}/confirm`}
          onClose={() => setUpload(null)} onDone={() => { if (upload.reelId) setDone({ ...done, [upload.reelId]: true }); setUpload(null); load() }} />
      )}
    </div>
  )
}
