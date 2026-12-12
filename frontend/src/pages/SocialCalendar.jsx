import { useState } from 'react'
import { Link } from 'react-router-dom'
import { addDays, fmtDay, isoDate, istDate, mondayOf } from '../api.js'
import { Loading, useApi } from '../ui.jsx'
import { SocialHead, SocialTabs } from './Pipeline.jsx'

const where = (p = {}) => ['IG', p.facebook && 'FB', p.youtube && 'YT', p.story && 'Story'].filter(Boolean).join(' · ')
const hm = (iso) => new Date(iso).toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour: 'numeric', minute: '2-digit' })

export default function SocialCalendar() {
  const today = isoDate(istDate())
  const [week, setWeek] = useState(mondayOf(today))
  const cal = useApi(`/calendar?from=${week}&to=${addDays(week, 6)}`)
  const ins = useApi('/insights')
  const days = Array.from({ length: 7 }, (_, i) => addDays(week, i))
  const wd = (istDate().getDay() + 6) % 7
  const todayRow = ins.data?.grid?.[wd] || []
  const best = todayRow.map((v, h) => [h, v]).filter(([h]) => h >= 9).sort((a, b) => b[1] - a[1]).slice(0, 2)
  const counts = { published: 0, fixed: 0, auto: 0 }
  for (const p of cal.data || []) {
    if (p.status === 'published') counts.published++
    else if (p.mode === 'fixed') counts.fixed++
    else counts.auto++
  }

  return (
    <>
      <SocialHead sub={`Week of ${fmtDay(week)}`} />
      <SocialTabs />
      <div className="row between">
        <div className="row small">
          <span className="badge teal">Posted {counts.published}</span><span className="badge solid">Fixed {counts.fixed}</span><span className="badge">Autopilot {counts.auto}</span>
        </div>
        <div className="row"><button onClick={() => setWeek(addDays(week, -7))} aria-label="Previous week">←</button><button onClick={() => setWeek(mondayOf(today))}>This week</button><button onClick={() => setWeek(addDays(week, 7))} aria-label="Next week">→</button></div>
      </div>
      <div className="grid" style={{ gridTemplateColumns: 'minmax(0, 1fr) 260px', alignItems: 'start' }}>
        {!cal.data ? <Loading error={cal.error} /> : (
          <div className="week" style={{ overflowX: 'auto' }}>
            {days.map((ds) => (
              <div key={ds} className={'day' + (ds === today ? ' today' : '')}>
                <div className="small" style={{ fontWeight: 600 }}>{fmtDay(ds)}</div>
                {(cal.data || []).filter((p) => p.at.slice(0, 10) === ds).map((p) => (
                  <Link key={p.id} to={'/social/reel/' + p.id} className={'post ' + (p.status === 'published' ? 'published' : p.status === 'failed' ? 'failed' : p.mode === 'auto' ? 'auto' : '')} style={{ textDecoration: 'none', color: 'inherit' }}>
                    <strong>{hm(p.at)}</strong>
                    <span>{p.title}</span>
                    <span className="muted">{where(p.platforms)}</span>
                    <span className="muted">{p.status === 'published' ? 'Posted' : p.status === 'failed' ? 'Failed' : p.mode === 'fixed' ? 'Fixed' : p.locked ? 'Auto · locked' : `Auto · predicted${p.pct ? ' ' + p.pct + '%' : ''}`}</span>
                  </Link>
                ))}
              </div>
            ))}
          </div>
        )}
        <aside className="card">
          <h2>Best time today</h2>
          {best.length ? <>
            <div style={{ fontSize: 26, fontWeight: 600 }}>{best[0][0] > 12 ? best[0][0] - 12 : best[0][0]}:00 {best[0][0] >= 12 ? 'PM' : 'AM'}</div>
            <div className="small muted">{best[0][1]}% of followers online{best[1] ? ` · next best ${best[1][0] > 12 ? best[1][0] - 12 : best[1][0]} ${best[1][0] >= 12 ? 'PM' : 'AM'} (${best[1][1]}%)` : ''}</div>
          </> : <span className="small muted">No data yet.</span>}
          {ins.data?.usingDefault && <div className="note warn small">Using a typical evening pattern until Instagram data builds up (collected nightly).</div>}
        </aside>
      </div>
    </>
  )
}
