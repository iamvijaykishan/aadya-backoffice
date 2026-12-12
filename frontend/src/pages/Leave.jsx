import { useState } from 'react'
import { api, fmtDay, isoDate, istDate } from '../api.js'
import { useT } from '../i18n.jsx'
import { Loading, useAction, useApi } from '../ui.jsx'
import { RosterTabs } from './RosterWeek.jsx'

export default function Leave() {
  const { t } = useT()
  const today = isoDate(istDate())
  const leaves = useApi('/leaves')
  const comps = useApi('/compoffs')
  const staff = useApi('/staff')
  const [run, busy] = useAction()
  const [f, setF] = useState({ staffId: '', from: today, to: today, type: 'leave', reason: '' })
  const [take, setTake] = useState({})

  if (!staff.data) return <><h1>{t('leave')}</h1><RosterTabs /><Loading error={staff.error} /></>
  const name = (id) => staff.data.find((s) => s.id === id)?.name || id
  const add = (e) => {
    e.preventDefault()
    run(async () => { await api('/leaves', { method: 'POST', body: f }); setF({ ...f, reason: '' }); leaves.reload() }, 'Leave added. The roster has been updated.')
  }

  return (
    <>
      <div className="head"><div><h1>{t('leave')}</h1><div className="sub">Add leave here and the roster finds cover automatically.</div></div></div>
      <RosterTabs />
      <div className="grid g2">
        <form className="card" onSubmit={add}>
          <h2>Add leave</h2>
          <label className="field">{t('leaveFor')}
            <select required value={f.staffId} onChange={(e) => setF({ ...f, staffId: e.target.value })}>
              <option value="">Choose a person</option>
              {staff.data.filter((s) => s.active !== false).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
          <div className="row">
            <label className="field" style={{ flex: 1 }}>{t('from')}<input type="date" required value={f.from} onChange={(e) => setF({ ...f, from: e.target.value, to: e.target.value > f.to ? e.target.value : f.to })} /></label>
            <label className="field" style={{ flex: 1 }}>{t('to')}<input type="date" required min={f.from} value={f.to} onChange={(e) => setF({ ...f, to: e.target.value })} /></label>
          </div>
          <label className="field">Type
            <select value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}>
              <option value="leave">Leave</option><option value="sick">Sick</option><option value="comp-off">Comp-off</option>
            </select>
          </label>
          <label className="field">{t('reason')} (optional)<input value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} /></label>
          <button className="primary" disabled={busy}>{t('add')}</button>
        </form>
        <section className="card">
          <h2>Comp-offs owed</h2>
          <p className="small muted" style={{ margin: 0 }}>Earned by working an open Sunday. Mark the day each person takes it.</p>
          {!comps.data ? <Loading error={comps.error} /> : comps.data.filter((c) => !c.takenOn).length === 0 ? <div className="empty">No comp-offs owed.</div> :
            comps.data.filter((c) => !c.takenOn).map((c) => {
              const late = c.dueBy < today
              return (
                <div key={c.id} className="row between">
                  <div><strong>{name(c.staffId)}</strong><div className="small muted">Worked {fmtDay(c.earnedOn)} · take by {fmtDay(c.dueBy)} {late && <span className="badge danger">Overdue</span>}</div></div>
                  <div className="row">
                    <input type="date" style={{ width: 150 }} aria-label="Day off" value={take[c.id] || ''} onChange={(e) => setTake({ ...take, [c.id]: e.target.value })} />
                    <button className="sm" disabled={!take[c.id] || busy} onClick={() => run(async () => { await api(`/compoffs/${c.id}/take`, { method: 'POST', body: { date: take[c.id] } }); comps.reload() }, 'Comp-off booked')}>Book</button>
                  </div>
                </div>
              )
            })}
        </section>
      </div>
      <section className="card">
        <h2>Leave</h2>
        {!leaves.data ? <Loading error={leaves.error} /> : leaves.data.length === 0 ? <div className="empty">No leave recorded yet.</div> : (
          <table className="t">
            <thead><tr><th>{t('leaveFor')}</th><th>Dates</th><th>Type</th><th>{t('reason')}</th><th /></tr></thead>
            <tbody>
              {leaves.data.map((l) => (
                <tr key={l.id}>
                  <td>{name(l.staffId)}</td>
                  <td>{fmtDay(l.from)}{l.to !== l.from && ' – ' + fmtDay(l.to)}</td>
                  <td>{l.type}</td><td className="muted">{l.reason}</td>
                  <td style={{ textAlign: 'right' }}><button className="sm danger" disabled={busy} onClick={() => run(async () => { await api('/leaves/' + l.id, { method: 'DELETE' }); leaves.reload() }, 'Leave removed')}>{t('delete')}</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </>
  )
}
