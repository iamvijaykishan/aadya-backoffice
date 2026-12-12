import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, fmtTime } from '../api.js'
import { Loading, useAction, useApi } from '../ui.jsx'
import { SocialHead, SocialTabs } from './Pipeline.jsx'

const FOLDERS = [['all', 'All'], ['raw', 'Raw'], ['rejected', 'Rejected'], ['approved', 'Approved'], ['published', 'Published']]

export default function Library() {
  const lib = useApi('/library')
  const [folder, setFolder] = useState('all')
  const [run] = useAction()
  const items = (lib.data || []).filter((i) => folder === 'all' || i.folder === folder)
  const dl = (id) => run(async () => { const d = await api(`/reels/${id}/download`); window.location.href = d.url })
  return (
    <>
      <SocialHead sub="Every reel stored in AWS Mumbai. Links to files expire after an hour for safety." />
      <SocialTabs />
      <div className="row">{FOLDERS.map(([k, l]) => (
        <button key={k} className={'sm' + (folder === k ? ' primary' : '')} onClick={() => setFolder(k)}>{l} {lib.data && <span className="muted">({k === 'all' ? lib.data.length : lib.data.filter((i) => i.folder === k).length})</span>}</button>
      ))}</div>
      {!lib.data ? <Loading error={lib.error} /> : items.length === 0 ? <div className="empty">No reels here yet.</div> : (
        <section className="card">
          <table className="t">
            <thead><tr><th>Reel</th><th>Folder</th><th>Version</th><th>Size</th><th>Checks</th><th>Uploaded</th><th /></tr></thead>
            <tbody>
              {items.map((i) => (
                <tr key={i.id}>
                  <td><Link to={'/social/reel/' + i.id}>{i.title}</Link></td>
                  <td><span className="badge">{i.folder}</span></td>
                  <td>v{i.version || 1}</td>
                  <td className="num">{i.size ? (i.size / 1048576).toFixed(1) + ' MB' : '–'}</td>
                  <td>{i.size > 300 * 1048576 ? <span className="badge danger">Over 300 MB</span> : <span className="badge teal">Ready</span>}</td>
                  <td className="small muted">{fmtTime(i.createdAt)}</td>
                  <td style={{ textAlign: 'right' }}><button className="sm" onClick={() => dl(i.id)}>Download</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </>
  )
}
