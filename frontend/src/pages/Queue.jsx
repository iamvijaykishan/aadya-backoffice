import { useEffect, useState } from 'react'
import { api, DAYS, fmtTime } from '../api.js'
import { Loading, useAction, useApi } from '../ui.jsx'
import { SocialHead, SocialTabs } from './Pipeline.jsx'

const RAMP = ['#F7FAFA', '#EEF6F5', '#CFE4E2', '#9CC7C3', '#4F9590', '#0E5E5B']
const WD = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
const hl = (h) => (h === 0 ? '12a' : h < 12 ? h + 'a' : h === 12 ? '12p' : h - 12 + 'p')

export default function Queue() {
  const ins = useApi('/insights')
  const cfg = useApi('/config')
  const [s, setS] = useState(null)
  const [run, busy] = useAction()
  useEffect(() => { if (cfg.data) setS(cfg.data.social) }, [cfg.data])

  const max = Math.max(1, ...(ins.data?.grid || []).flat())
  const color = (v) => RAMP[Math.min(RAMP.length - 1, Math.floor((v / max) * (RAMP.length - 0.01)))]
  const save = () => run(() => api('/config/social', { method: 'PUT', body: s }), 'Autopilot settings saved. Upcoming times updated tonight or on the next change.')

  return (
    <>
      <SocialHead sub="Autopilot picks the hour inside your window when most followers are online." />
      <SocialTabs />
      <div className="grid" style={{ gridTemplateColumns: 'minmax(0, 2fr) minmax(280px, 1fr)', alignItems: 'start' }}>
        <section className="card">
          <div className="row between"><h2>When your followers are online</h2><span className="small muted">{ins.data ? (ins.data.usingDefault ? 'Typical pattern (no data yet)' : `${ins.data.days} days of data · ${ins.data.followers?.toLocaleString('en-IN')} followers`) : ''}</span></div>
          {!ins.data ? <Loading error={ins.error} /> : (
            <div className="heat" role="img" aria-label="Heatmap of followers online by day and hour">
              <div />{Array.from({ length: 24 }, (_, h) => <div key={h} className="lab" style={{ justifyContent: 'center' }}>{h % 3 === 0 ? hl(h) : ''}</div>)}
              {ins.data.grid.map((row, wd) => [
                <div key={'l' + wd} className="lab">{DAYS[wd]}</div>,
                ...row.map((v, h) => <div key={wd + '-' + h} title={`${DAYS[wd]} ${hl(h)}: ${v}%`} style={{ background: color(v), color: v / max > 0.6 ? '#fff' : 'var(--grey)' }}>{v / max > 0.75 ? v : ''}</div>)
              ])}
            </div>
          )}
          {ins.data && (
            <div className="stack">
              <h3>Top 5 times</h3>
              {ins.data.top.map((x, i) => (
                <div key={i} className="row small" style={{ gap: 12 }}>
                  <span style={{ width: 90 }}>{DAYS[x.weekday]} {hl(x.hour)}</span>
                  <div className="bar" style={{ flex: 1 }}><span style={{ width: (x.pct / max) * 100 + '%' }} /></div>
                  <span className="num" style={{ width: 40, textAlign: 'right' }}>{x.pct}%</span>
                </div>
              ))}
            </div>
          )}
        </section>
        <section className="card">
          <h2>Autopilot</h2>
          {!s ? <Loading error={cfg.error} /> : <>
            <div className="row">
              <label className="field" style={{ flex: 1 }}>Window from<select value={s.windowStart} onChange={(e) => setS({ ...s, windowStart: Number(e.target.value) })}>{Array.from({ length: 24 }, (_, h) => <option key={h} value={h}>{hl(h)}</option>)}</select></label>
              <label className="field" style={{ flex: 1 }}>to<select value={s.windowEnd} onChange={(e) => setS({ ...s, windowEnd: Number(e.target.value) })}>{Array.from({ length: 24 }, (_, h) => <option key={h} value={h + 1}>{hl((h + 1) % 24)}</option>)}</select></label>
            </div>
            <label className="field">Reels per day<select value={s.reelsPerDay} onChange={(e) => setS({ ...s, reelsPerDay: Number(e.target.value) })}>{[1, 2, 3].map((n) => <option key={n}>{n}</option>)}</select></label>
            <label className="field">Minimum gap between posts (hours)<input type="number" min="1" max="12" value={s.minGapHours} onChange={(e) => setS({ ...s, minGapHours: Number(e.target.value) })} /></label>
            <label className="field">Lock the day's time at<select value={s.lockHour} onChange={(e) => setS({ ...s, lockHour: Number(e.target.value) })}>{[9, 10, 11, 12, 13, 14, 15, 16].map((h) => <option key={h} value={h}>{hl(h)}</option>)}</select></label>
            <div className="small" style={{ fontWeight: 500 }}>Post on</div>
            <div className="row">{WD.map((d, i) => (
              <label key={d} className="check"><input type="checkbox" checked={s.autopilotDays.includes(d)} onChange={(e) => setS({ ...s, autopilotDays: e.target.checked ? [...s.autopilotDays, d] : s.autopilotDays.filter((x) => x !== d) })} />{DAYS[i]}</label>
            ))}</div>
            <label className="field">Check the inbox folder daily at<select value={s.inboxCheckHour ?? 9} onChange={(e) => setS({ ...s, inboxCheckHour: Number(e.target.value) })}>{[7, 8, 9, 10, 11, 12, 14, 16, 18].map((h) => <option key={h} value={h}>{hl(h)}</option>)}</select></label>
            <label className="field">Warn on WhatsApp when the stack has fewer than (days)<input type="number" min="1" max="30" value={s.lowStackDays} onChange={(e) => setS({ ...s, lowStackDays: Number(e.target.value) })} /></label>
            <button className="primary" disabled={busy} onClick={save}>Save</button>
            <p className="small muted" style={{ margin: 0 }}>Fixed-time reels never move. Autopilot times can shift as new data arrives until they lock on the day.</p>
          </>}
        </section>
      </div>
      <GridPreview />
    </>
  )
}

function GridPreview() {
  const g = useApi('/grid-preview')
  const d = g.data
  return (
    <section className="card" style={{ marginTop: 16 }}>
      <div className="row between"><h2>Grid preview</h2><span className="small muted">How your profile will look once the approved reels go out</span></div>
      {!d ? <Loading error={g.error} /> : (
        <>
          <div className="gridprev">
            {d.upcoming.map((u) => (
              <a key={u.id} href={'/social/reel/' + u.id} title={u.title}>
                <video src={u.video + '#t=1'} preload="metadata" muted playsInline />
                <span className="tag">{u.at ? fmtTime(u.at) : 'Next'}</span>
              </a>
            ))}
            {d.posts.map((p) => (
              <a key={p.id} href={p.permalink} target="_blank" rel="noreferrer">{p.thumb ? <img src={p.thumb} alt="" loading="lazy" /> : null}</a>
            ))}
          </div>
          <p className="small muted">{d.upcoming.length} upcoming (green tags, newest first) above your latest {d.posts.length} Instagram posts.{d.error ? ' Couldn\'t refresh posts from Instagram just now.' : ''}</p>
        </>
      )}
    </section>
  )
}
