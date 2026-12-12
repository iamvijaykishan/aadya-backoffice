import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, fmtTime } from '../api.js'
import { Loading, useAction, useApi } from '../ui.jsx'
import { ReviewMode, SocialHead, SocialTabs, WatchModal } from './Pipeline.jsx'

const FOLDERS = [['all', 'All'], ['inbox', '1 Inbox'], ['review', '2 Review'], ['rejected', '3 Rejected'], ['approved', '4 Approved'], ['published', '5 Published'], ['archive', '6 Archive']]

export default function Library() {
  const lib = useApi('/library')
  const [folder, setFolder] = useState('all')
  const [run] = useAction()
  const reels = useApi('/reels')
  const [reviewing, setReviewing] = useState(null)
  const [watching, setWatching] = useState(null)
  const toReview = (reels.data || []).filter((r) => r.status === 'review')
  const play = (i) => (i.status === 'review' && toReview.some((r) => r.id === i.id) ? setReviewing(i.id) : setWatching(i))
  const items = (lib.data || []).filter((i) => folder === 'all' || i.folder === folder)
  const dl = (id) => run(async () => { const d = await api(`/reels/${id}/download`); window.location.href = d.url })
  return (
    <>
      <SocialHead sub="Every reel in aadya-reels-pipeline (AWS Mumbai). Download links expire after an hour." />
      <SocialTabs />
      <div className="row">{toReview.length > 0 && <button className="sm primary" onClick={() => setReviewing(toReview[0].id)}>▶ Start review ({toReview.length})</button>}{FOLDERS.map(([k, l]) => (
        <button key={k} className={'sm' + (folder === k ? ' primary' : '')} onClick={() => setFolder(k)}>{l} {lib.data && <span className="muted">({k === 'all' ? lib.data.length : lib.data.filter((i) => i.folder === k).length})</span>}</button>
      ))}</div>
      {!lib.data ? <Loading error={lib.error} /> : items.length === 0 ? <div className="empty">No reels here yet.</div> : (
        <section className="card">
          <table className="t">
            <thead><tr><th>Reel</th><th>Folder</th><th>Version</th><th>Size</th><th>Checks</th><th>Uploaded</th><th /></tr></thead>
            <tbody>
              {items.map((i) => (
                <tr key={i.id}>
                  <td><span className="row" style={{ gap: 8, flexWrap: 'nowrap' }}><button className="sm" aria-label={'Play ' + i.title} onClick={() => play(i)}>▶</button><Link to={'/social/reel/' + i.id}>{i.title}</Link></span></td>
                  <td><span className="badge">{i.folder}</span></td>
                  <td>v{i.version || 1}</td>
                  <td className="num">{i.size ? (i.size / 1048576).toFixed(1) + ' MB' : '–'}</td>
                  <td>{i.tooBig || i.size > 300 * 1048576 ? <span className="badge danger">Over 300 MB</span> : <span className="badge teal">Ready</span>}</td>
                  <td className="small muted">{fmtTime(i.createdAt)}</td>
                  <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>{i.status === 'review' && <button className="sm primary" onClick={() => play(i)} style={{ marginRight: 6 }}>Review</button>}<button className="sm" onClick={() => dl(i.id)}>Download</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
      {reviewing && <ReviewMode reels={toReview} startId={reviewing} onClose={() => setReviewing(null)} onChanged={() => { reels.reload(); lib.reload() }} />}
      {watching && <WatchModal item={watching} onClose={() => setWatching(null)} />}
    </>
  )
}
