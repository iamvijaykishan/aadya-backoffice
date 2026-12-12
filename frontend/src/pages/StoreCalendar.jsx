import { useState } from 'react'
import { addDays, api, DAYS, fmtDay, isoDate, istDate, mondayOf, SITE_SHORT } from '../api.js'
import { useT } from '../i18n.jsx'
import { Loading, useAction, useApi } from '../ui.jsx'
import { RosterTabs } from './RosterWeek.jsx'

const TYPES = [['busy', 'Busy day'], ['festive', 'Festive season'], ['sale', 'Sale'], ['quiet', 'Quiet day'], ['openSunday', 'Open Sunday'], ['closed', 'Closed (holiday)'], ['normal', 'Normal']]

export default function StoreCalendar() {
  const { t } = useT()
  const today = isoDate(istDate())
  const [start, setStart] = useState(mondayOf(today.slice(0, 8) + '01'))
  const end = addDays(start, 41)
  const marks = useApi(`/days?from=${start}&to=${end}`)
  const rules = useApi('/config')
  const [run, busy] = useAction()
  const [f, setF] = useState({ date: today, to: today, site: 'ALL', type: 'busy', note: '' })

  const save = (e) => {
    e.preventDefault()
    run(async () => { await api('/days', { method: 'PUT', body: f }); marks.reload() }, 'Calendar updated')
  }
  const byDate = {}
  for (const m of marks.data || []) (byDate[m.date] ||= []).push(m)
  const quiet = rules.data?.rules?.quietWeekdays || []
  const cells = Array.from({ length: 42 }, (_, i) => addDays(start, i))

  return (
    <>
      <div className="head">
        <div><h1>{t('calendar')}</h1><div className="sub">Mark busy days, festive seasons, sales, holidays and Sundays you'll open. Minimum staff for each type is set in Rules and sites.</div></div>
        <div className="row"><button onClick={() => setStart(addDays(start, -28))}>←</button><button onClick={() => setStart(addDays(start, 28))}>→</button></div>
      </div>
      <RosterTabs />
      <div className="grid" style={{ gridTemplateColumns: 'minmax(0, 3fr) minmax(260px, 1fr)' }}>
        <section className="card">
          {!marks.data ? <Loading error={marks.error} /> : (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(7, 1fr)', gap: 6 }}>
              {DAYS.map((d) => <div key={d} className="small muted" style={{ fontWeight: 600 }}>{d}</div>)}
              {cells.map((ds, i) => {
                const wd = DAYS[i % 7].toLowerCase()
                const ms = byDate[ds] || []
                return (
                  <button key={ds} onClick={() => setF({ ...f, date: ds, to: ds })}
                    style={{ minHeight: 78, flexDirection: 'column', alignItems: 'flex-start', justifyContent: 'flex-start', padding: 6, gap: 4, fontWeight: 500,
                      borderColor: ds === today ? 'var(--brand)' : f.date <= ds && ds <= f.to ? 'var(--brand-mid)' : 'var(--line)', background: ds === today ? 'var(--brand-soft)' : '#fff' }}>
                    <span className="small">{Number(ds.slice(8))} {ds.slice(8) === '01' && new Date(ds).toLocaleString('en', { month: 'short' })}</span>
                    {ms.map((m) => <span key={m.sk} className={'badge ' + (m.type === 'closed' ? '' : 'teal')} title={m.note}>{TYPES.find((x) => x[0] === m.type)?.[1]}{m.site !== 'ALL' && ' · ' + (SITE_SHORT[m.site] || m.site)}</span>)}
                    {!ms.length && wd === 'sun' && <span className="small muted">Off</span>}
                    {!ms.length && quiet.includes(wd) && <span className="small muted">Quiet</span>}
                  </button>
                )
              })}
            </div>
          )}
        </section>
        <aside className="stack">
          <form className="card" onSubmit={save}>
            <h2>Mark days</h2>
            <div className="row">
              <label className="field" style={{ flex: 1 }}>{t('from')}<input type="date" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value, to: e.target.value > f.to ? e.target.value : f.to })} /></label>
              <label className="field" style={{ flex: 1 }}>{t('to')}<input type="date" min={f.date} value={f.to} onChange={(e) => setF({ ...f, to: e.target.value })} /></label>
            </div>
            <label className="field">{t('dayType')}<select value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}>{TYPES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
            <label className="field">{t('site')}<select value={f.site} onChange={(e) => setF({ ...f, site: e.target.value })}><option value="ALL">{t('allSites')}</option>{Object.entries(SITE_SHORT).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
            <label className="field">Note (optional)<input value={f.note} placeholder="Onam week" onChange={(e) => setF({ ...f, note: e.target.value })} /></label>
            <button className="primary" disabled={busy}>{t('save')}</button>
          </form>
          <div className="card">
            <h2>Marked in view</h2>
            {(marks.data || []).length === 0 ? <span className="small muted">Nothing marked.</span> : (marks.data || []).map((m) => (
              <div key={m.sk} className="row between small">
                <span>{fmtDay(m.date)} · {TYPES.find((x) => x[0] === m.type)?.[1]}{m.site !== 'ALL' && ' · ' + (SITE_SHORT[m.site] || m.site)}</span>
                <button className="ghost sm" aria-label="Remove" disabled={busy} onClick={() => run(async () => { await api(`/days/${m.date}/${m.site}`, { method: 'DELETE' }); marks.reload() })}>✕</button>
              </div>
            ))}
          </div>
        </aside>
      </div>
    </>
  )
}
