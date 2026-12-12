import { useState } from 'react'
import { addDays, api, fmtDay, inr, isoDate, istDate, mondayOf, SITE_SHORT } from '../api.js'
import { useT } from '../i18n.jsx'
import { Loading, Modal, Tabs, useAction, useApi } from '../ui.jsx'

export function RosterTabs() {
  const { t } = useT()
  return <Tabs items={[['/roster', t('week')], ['/roster/leave', t('leave')], ['/roster/calendar', t('calendar')], ['/roster/staff', t('staff')], ['/roster/rules', t('rules')]]} />
}

const TYPE_LABEL = { quiet: 'Quiet', busy: 'Busy', festive: 'Festive', sale: 'Sale', openSunday: 'Open Sunday', closed: 'Closed', normal: '' }

export default function RosterWeek() {
  const { t } = useT()
  const [week, setWeek] = useState(() => mondayOf(isoDate(istDate())))
  const { data: plan, setData, error, reload } = useApi('/roster/' + week)
  const { data: staff } = useApi('/staff')
  const { data: sites } = useApi('/sites')
  const [run, busy] = useAction()
  const [msgs, setMsgs] = useState(false)

  if (!plan || !staff || !sites) return <><Head week={week} setWeek={setWeek} /><RosterTabs /><Loading error={error} /></>

  const dates = Object.keys(plan.days)
  const siteOf = (ds, pid) => Object.entries(plan.days[ds].sites).find(([, ppl]) => ppl.includes(pid))?.[0]
  const pin = (ds, pid, site) => run(async () => setData(await api(`/roster/${week}/pin`, { method: 'PUT', body: { date: ds, staffId: pid, site } })))
  const publish = () => run(async () => { await api(`/roster/${week}/publish`, { method: 'POST', body: { sendWhatsApp: true } }); await reload(); setMsgs(true) }, 'Roster published')
  const reset = () => run(async () => setData(await api(`/roster/${week}/reset`, { method: 'POST' })), 'Rebuilt from rules')
  const status = plan.status
  const active = staff.filter((s) => s.active !== false)
  const latest = plan.latest
  const changedAfterPublish = status === 'published' && latest && JSON.stringify(latest.days) !== JSON.stringify(plan.days)

  return (
    <>
      <Head week={week} setWeek={setWeek} status={status} />
      <RosterTabs />
      {changedAfterPublish && <div className="note warn">Leave or calendar changes since publishing affect this week. Rebuild and publish the changes so staff get the update.</div>}
      <div className="grid" style={{ gridTemplateColumns: 'minmax(0, 3fr) minmax(260px, 1fr)' }}>
        <section className="card" style={{ overflowX: 'auto' }} aria-label="Roster">
          <table className="roster">
            <thead>
              <tr>
                <th>{t('staff')}</th>
                {dates.map((ds) => {
                  const d = plan.days[ds]
                  const types = [...new Set(Object.values(d.dayTypes))].filter((x) => TYPE_LABEL[x])
                  return <th key={ds}>{fmtDay(ds)}{types.map((x) => <div key={x}><span className={'badge ' + (x === 'closed' ? '' : 'teal')}>{TYPE_LABEL[x]}</span></div>)}</th>
                })}
              </tr>
            </thead>
            <tbody>
              {active.map((p) => (
                <tr key={p.id}>
                  <td><strong>{p.name}</strong><div className="small muted">{SITE_SHORT[p.home] || p.home}{p.fixedSite ? ' · fixed' : ''}</div></td>
                  {dates.map((ds) => {
                    const d = plan.days[ds]
                    const s = siteOf(ds, p.id)
                    const offReason = d.off[p.id]
                    const pinned = plan.pinned?.[ds]?.[p.id]
                    const openSites = Object.keys(d.sites)
                    if (!openSites.length && !offReason) return <td key={ds} className="cell muted small">{t('closed')}</td>
                    const cls = 'cell' + (s && s !== p.home ? ' moved' : '') + (!s ? ' offc' : '') + (pinned ? ' pinned' : '')
                    return (
                      <td key={ds} className={cls}>
                        <select aria-label={`${p.name} on ${fmtDay(ds)}`} value={s || 'off'} disabled={busy || ['leave', 'comp-off', 'sick'].includes(offReason)}
                          onChange={(e) => pin(ds, p.id, e.target.value)}>
                          {openSites.map((sid) => <option key={sid} value={sid}>{SITE_SHORT[sid] || sid}</option>)}
                          <option value="off">{offReason && offReason !== 'off' ? offReason.replace('-', ' ') : t('off')}</option>
                        </select>
                        {pinned && <button className="ghost sm" title="Undo manual change" onClick={() => pin(ds, p.id, null)}>↺</button>}
                      </td>
                    )
                  })}
                </tr>
              ))}
              <tr>
                <td className="small muted">Staffed / needed</td>
                {dates.map((ds) => {
                  const d = plan.days[ds]
                  return <td key={ds} className="small num">{Object.entries(d.need).map(([sid, n]) => {
                    const have = d.sites[sid]?.length || 0
                    return <div key={sid} style={{ color: have < n ? 'var(--danger)' : 'var(--grey)', fontWeight: have < n ? 600 : 400 }}>{SITE_SHORT[sid] || sid} {have}/{n}</div>
                  })}</td>
                })}
              </tr>
            </tbody>
          </table>
        </section>
        <aside className="stack">
          <div className="card">
            <h2>{t('shortages')}</h2>
            {plan.warnings.length ? plan.warnings.map((w, i) => <div key={i} className="note danger">{fmtDay(w.date)}: {SITE_SHORT[w.site] || w.site} needs {w.need}, has {w.have}</div>)
              : <div className="note teal">Every site meets its minimum this week.</div>}
          </div>
          <div className="card">
            <div className="row between"><h2>{t('travel')}</h2><strong className="num">{inr(plan.travelCost)}</strong></div>
            {plan.moves.length ? plan.moves.map((m, i) => (
              <div key={i} className="row between small"><span>{fmtDay(m.date)} · {staff.find((s) => s.id === m.staffId)?.name} → {SITE_SHORT[m.to]}</span><span className="num">{inr(m.cost)}</span></div>
            )) : <span className="small muted">No one needs to travel.</span>}
          </div>
          <div className="card">
            <button className="primary" disabled={busy} onClick={publish}>{status === 'published' ? t('republish') : t('publish')}</button>
            <button disabled={busy} onClick={() => setMsgs(true)}>{t('preview')} WhatsApp</button>
            <button className="ghost" disabled={busy} onClick={reset}>{t('generate')}</button>
            <p className="small muted" style={{ margin: 0 }}>Publishing sends Manju the week's roster on WhatsApp and records comp-offs for anyone working an open Sunday. Each person's own schedule is under Preview, ready to forward.</p>
          </div>
        </aside>
      </div>
      {msgs && (
        <Modal title="Messages for staff" onClose={() => setMsgs(false)} width={640}>
          {active.map((p) => (
            <div key={p.id} className="stack">
              <div className="row between"><strong>{p.name}</strong>
                <span className="row">{plan.whatsapp?.[p.id]?.sent ? <span className="badge teal">Sent</span> : <span className="badge">{p.phone ? 'Not sent' : 'No number'}</span>}
                  <button className="sm" onClick={() => navigator.clipboard.writeText((plan.messages || plan.latest?.messages || {})[p.id] || '')}>Copy</button></span></div>
              <pre className="note" style={{ whiteSpace: 'pre-wrap', margin: 0, fontFamily: 'inherit' }}>{(plan.messages || {})[p.id]}</pre>
            </div>
          ))}
        </Modal>
      )}
    </>
  )
}

function Head({ week, setWeek, status }) {
  const { t } = useT()
  return (
    <div className="head">
      <div>
        <h1>{t('roster')}</h1>
        <div className="sub">Week of {fmtDay(week)} – {fmtDay(addDays(week, 6))} {status && <span className={'badge ' + (status === 'published' ? 'solid' : status === 'changed' ? 'warn' : '')}>{status === 'published' ? 'Published' : status === 'changed' ? 'Changed since publishing' : 'Draft'}</span>}</div>
      </div>
      <div className="row">
        <button onClick={() => setWeek(addDays(week, -7))} aria-label="Previous week">←</button>
        <button onClick={() => setWeek(mondayOf(isoDate(istDate())))}>{t('today')}</button>
        <button onClick={() => setWeek(addDays(week, 7))} aria-label="Next week">→</button>
      </div>
    </div>
  )
}
