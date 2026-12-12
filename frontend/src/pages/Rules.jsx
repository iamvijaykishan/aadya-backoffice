import { useEffect, useState } from 'react'
import { api, DAYS, SITE_SHORT } from '../api.js'
import { useT } from '../i18n.jsx'
import { Loading, useAction, useApi } from '../ui.jsx'
import { RosterTabs } from './RosterWeek.jsx'

const WD = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']

export default function Rules() {
  const { t } = useT()
  const cfg = useApi('/config')
  const sitesApi = useApi('/sites')
  const [rules, setRules] = useState(null)
  const [sites, setSites] = useState(null)
  const [run, busy] = useAction()
  useEffect(() => { if (cfg.data) setRules(cfg.data.rules) }, [cfg.data])
  useEffect(() => { if (sitesApi.data) setSites(sitesApi.data) }, [sitesApi.data])

  if (!rules || !sites) return <><h1>{t('rules')}</h1><RosterTabs /><Loading error={cfg.error || sitesApi.error} /></>

  const setMin = (type, sid, v) => setRules({ ...rules, dayTypes: { ...rules.dayTypes, [type]: { ...rules.dayTypes[type], min: { ...rules.dayTypes[type].min, [sid]: Number(v) } } } })
  const setRoute = (i, v) => setRules({ ...rules, travel: rules.travel.map((r, j) => (j === i ? { ...r, cost: Number(v) } : r)) })
  const setHours = (si, wd, idx, v) => setSites(sites.map((s, j) => {
    if (j !== si) return s
    const h = { ...(s.hours || {}) }
    const cur = h[wd] || ['09:30', '19:30']
    h[wd] = idx === null ? (v ? cur : undefined) : cur.map((x, k) => (k === idx ? v : x))
    if (!h[wd]) delete h[wd]
    return { ...s, hours: h }
  }))
  const save = () => run(async () => {
    await api('/config/rules', { method: 'PUT', body: rules })
    for (const s of sites) await api('/sites/' + s.id, { method: 'PUT', body: s })
  }, 'Rules saved. Rosters use them from now on.')

  return (
    <>
      <div className="head">
        <div><h1>{t('rules')}</h1><div className="sub">Everything the roster uses to decide who goes where.</div></div>
        <button className="primary" disabled={busy} onClick={save}>{t('save')}</button>
      </div>
      <RosterTabs />
      <div className="grid g2">
        <section className="card">
          <h2>Minimum staff per day type</h2>
          <table className="t">
            <thead><tr><th>Day type</th>{sites.map((s) => <th key={s.id}>{SITE_SHORT[s.id] || s.short || s.id}</th>)}</tr></thead>
            <tbody>
              {Object.entries(rules.dayTypes).filter(([k]) => k !== 'closed').map(([k, dtp]) => (
                <tr key={k}><td>{dtp.label}</td>{sites.map((s) => (
                  <td key={s.id}><input type="number" min="0" max="9" style={{ width: 64 }} aria-label={`${dtp.label} ${s.id}`} value={dtp.min[s.id] ?? 0} onChange={(e) => setMin(k, s.id, e.target.value)} /></td>
                ))}</tr>
              ))}
            </tbody>
          </table>
        </section>
        <section className="card">
          <h2>Auto charges between sites</h2>
          <p className="small muted" style={{ margin: 0 }}>Paid per day when someone works away from their home site.</p>
          {rules.travel.map((r, i) => (
            <div key={i} className="row between">
              <span>{SITE_SHORT[r.a] || r.a} ↔ {SITE_SHORT[r.b] || r.b}</span>
              <span className="row">₹<input type="number" min="0" step="50" style={{ width: 100 }} value={r.cost} onChange={(e) => setRoute(i, e.target.value)} /></span>
            </div>
          ))}
          <div className="row between"><span>Any other route</span><span className="row">₹<input type="number" min="0" step="50" style={{ width: 100 }} value={rules.defaultTravelCost} onChange={(e) => setRules({ ...rules, defaultTravelCost: Number(e.target.value) })} /></span></div>
        </section>
        <section className="card">
          <h2>Week pattern</h2>
          <label className="check"><input type="checkbox" checked={rules.sundayOff} onChange={(e) => setRules({ ...rules, sundayOff: e.target.checked })} />Sunday is off (open specific Sundays in the store calendar)</label>
          <div className="small" style={{ fontWeight: 500 }}>Quiet days (good for leave and comp-offs, not in festive times)</div>
          <div className="row">{WD.slice(0, 6).map((d, i) => (
            <label key={d} className="check"><input type="checkbox" checked={rules.quietWeekdays.includes(d)} onChange={(e) => setRules({ ...rules, quietWeekdays: e.target.checked ? [...rules.quietWeekdays, d] : rules.quietWeekdays.filter((x) => x !== d) })} />{DAYS[i]}</label>
          ))}</div>
          <label className="field">Comp-off must be taken within (days)<input type="number" min="1" max="60" style={{ width: 100 }} value={rules.compOffWithinDays} onChange={(e) => setRules({ ...rules, compOffWithinDays: Number(e.target.value) })} /></label>
        </section>
        <section className="card">
          <h2>Opening hours</h2>
          {sites.map((s, si) => (
            <div key={s.id} className="stack">
              <strong>{s.name}</strong>
              <div className="row small">{WD.map((wd, i) => (
                <span key={wd} className="row" style={{ gap: 4 }}>
                  <label className="check"><input type="checkbox" checked={!!s.hours?.[wd]} onChange={(e) => setHours(si, wd, null, e.target.checked)} />{DAYS[i]}</label>
                </span>
              ))}</div>
              {Object.keys(s.hours || {}).length > 0 && (
                <div className="row small">Opens <input type="time" style={{ width: 120 }} value={Object.values(s.hours)[0][0]} onChange={(e) => Object.keys(s.hours).forEach((wd) => setHours(si, wd, 0, e.target.value))} />
                  closes <input type="time" style={{ width: 120 }} value={Object.values(s.hours)[0][1]} onChange={(e) => Object.keys(s.hours).forEach((wd) => setHours(si, wd, 1, e.target.value))} /></div>
              )}
            </div>
          ))}
        </section>
      </div>
    </>
  )
}
