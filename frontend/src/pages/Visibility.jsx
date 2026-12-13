import { useEffect, useMemo, useState } from 'react'
import { api, fmtTime } from '../api.js'
import { useT } from '../i18n.jsx'
import { Loading, Modal, Tabs, useAction, useApi } from '../ui.jsx'

const ENGINES = { claude: 'Claude', openai: 'ChatGPT', gemini: 'Gemini' }
const LANGS = ['English', 'Malayalam', 'Hindi', 'Tamil']
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const pct = (r) => (r == null ? '–' : Math.round(r * 100) + '%')
const runLabel = (id) => {
  if (!id) return ''
  const d = new Date(id.slice(0, 10) + 'T' + id.slice(11, 13) + ':' + id.slice(13, 15) + ':00+05:30')
  return d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' }) + ', ' + d.toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' })
}

export function VisTabs() {
  const { t } = useT()
  return <Tabs items={[['/visibility', t('visOverview')], ['/visibility/answers', t('visAnswers')], ['/visibility/fixes', t('visFixes')], ['/visibility/audit', t('visAudit')], ['/visibility/setup', t('settings')]]} />
}

function Head({ sub, extra }) {
  const { t } = useT()
  return (
    <div className="head">
      <div><h1>{t('visibility')}</h1>{sub && <div className="sub">{sub}</div>}</div>
      {extra && <div className="row">{extra}</div>}
    </div>
  )
}

// Poll while a check is running so progress moves on screen.
function useOverview() {
  const ov = useApi('/visibility')
  const running = ['queued', 'running'].includes(ov.data?.run?.status)
  useEffect(() => {
    if (!running) return undefined
    const id = setInterval(() => ov.reload(), 10000)
    return () => clearInterval(id)
  }, [running]) // eslint-disable-line react-hooks/exhaustive-deps
  return { ...ov, running }
}

function RunButton({ ov }) {
  const [run, busy] = useAction()
  const [open, setOpen] = useState(false)
  const d = ov.data
  if (!d) return null
  if (ov.running) {
    const r = d.run
    const cancel = () => run(async () => { await api('/visibility/cancel', { method: 'POST' }); ov.reload() }, 'Check stopped. Answers so far are kept.')
    return (
      <span className="row small">
        <span className="muted">Checking {r.done + r.failed} of {r.total}…</span>
        <button className="sm" disabled={busy} onClick={cancel}>Stop</button>
      </span>
    )
  }
  const start = (all) => run(async () => {
    await api('/visibility/run', { method: 'POST', body: { allLanguages: all } }); setOpen(false); ov.reload()
  }, 'Check started. It takes about 1 minute per question.')
  const tw = d.thisWeek
  return (
    <>
      <button className="primary" onClick={() => setOpen(true)}>Run check now</button>
      {open && (
        <Modal title="Run an AI visibility check" onClose={() => setOpen(false)}>
          <div className="stack">
            <p style={{ margin: 0 }}>Asks {tw.engines.map((e) => ENGINES[e]).join(', ') || 'no engines'} {tw.questions} question(s), with web search on and the shopper's city set.</p>
            {tw.skipped.length > 0 && <p className="small muted" style={{ margin: 0 }}>{tw.skipped.join(' and ')} questions are skipped this week to save cost. Use "All languages" to include them.</p>}
            <p className="small muted" style={{ margin: 0 }}>Spent this month: ${d.spendUsd.toFixed(2)} of ${d.config.monthlyCapUsd}. A check usually costs a few cents per question per engine.</p>
            <div className="row">
              <button className="primary" disabled={busy || !tw.engines.length} onClick={() => start(false)}>Run this week's questions</button>
              {tw.skipped.length > 0 && <button disabled={busy} onClick={() => start(true)}>All languages</button>}
            </div>
          </div>
        </Modal>
      )}
    </>
  )
}

function Stat({ label, value, sub, delta }) {
  return (
    <div className="card" style={{ gap: 4 }}>
      <span className="small muted">{label}</span>
      <span className="num" style={{ fontSize: 28, fontWeight: 600, letterSpacing: '-0.02em' }}>{value}</span>
      <span className="small muted">{sub}{delta ? <> · <span style={{ color: delta.startsWith('+') ? 'var(--brand)' : delta.startsWith('-') ? 'var(--danger)' : 'var(--grey)' }}>{delta}</span></> : null}</span>
    </div>
  )
}

function Meter({ value }) {
  return <div className="bar" style={{ width: 120 }} role="img" aria-label={pct(value)}><span style={{ width: Math.max(2, Math.round((value || 0) * 100)) + '%' }} /></div>
}

function Breakdown({ title, rows, labels }) {
  const entries = Object.entries(rows || {})
  if (!entries.length) return null
  return (
    <section className="card">
      <h2>{title}</h2>
      <table className="t">
        <thead><tr><th>{title.replace('By ', '')}</th><th>Named</th><th></th><th>Avg position</th></tr></thead>
        <tbody>
          {entries.map(([k, v]) => (
            <tr key={k}>
              <td>{labels?.[k] || k}</td>
              <td className="num">{v.named} of {v.answers}</td>
              <td><span className="row" style={{ gap: 8 }}><Meter value={v.rate} /><span className="num small">{pct(v.rate)}</span></span></td>
              <td className="num">{v.avgPosition ?? '–'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}

function KeysNote({ keys }) {
  const missing = Object.entries(keys || {}).filter(([, v]) => !v).map(([k]) => k)
  if (!missing.length) return null
  const secret = { claude: 'aadya/anthropic', openai: 'aadya/openai', gemini: 'aadya/gemini' }
  return (
    <div className="note warn">
      {missing.map((k) => ENGINES[k]).join(' and ')} {missing.length > 1 ? "aren't" : "isn't"} connected yet, so checks skip {missing.length > 1 ? 'them' : 'it'}.
      To add {missing.length > 1 ? 'them' : 'it'}, paste the API key into <strong>api_key</strong> in AWS Secrets Manager: {missing.map((k) => secret[k]).join(', ')}.
    </div>
  )
}

export default function Visibility() {
  const ov = useOverview()
  const [run, busy] = useAction()
  const d = ov.data
  if (!d) return <><Head /><VisTabs /><Loading error={ov.error} /></>
  const L = d.latest
  const s = L?.summary
  const hist = d.history || []
  const prev = hist.length > 1 ? hist[hist.length - 2] : null
  const delta = (a, b) => (b == null || a == null ? '' : (a - b >= 0 ? '+' : '') + Math.round((a - b) * 100) + ' pts vs last')
  const addComp = (name) => run(async () => {
    const comps = [...(d.config.competitors || []), { name, aliases: [] }]
    await api('/config/visibility', { method: 'PUT', body: { competitors: comps } }); ov.reload()
  }, `${name} added to competitors. It's counted from the next check.`)

  return (
    <>
      <Head sub={L ? `Last check ${runLabel(L.id)} · ${L.engines.map((e) => ENGINES[e]).join(', ')} · ${L.langs.join(', ')} · cost $${(L.costUsd || 0).toFixed(2)}` : 'How often ChatGPT, Claude and Gemini name AADYA when shoppers ask.'} extra={<RunButton ov={ov} />} />
      <VisTabs />
      <KeysNote keys={d.keys} />
      {ov.running && (
        <div className="card" style={{ gap: 8 }}>
          <div className="row between"><strong>Check in progress</strong><span className="small muted num">{d.run.done + d.run.failed} of {d.run.total} · ${(d.run.costUsd || 0).toFixed(2)}</span></div>
          <div className="bar"><span style={{ width: Math.round(100 * (d.run.done + d.run.failed) / Math.max(1, d.run.total)) + '%' }} /></div>
          <span className="small muted">You can leave this page; it carries on. Results appear here when it's done.</span>
        </div>
      )}
      {d.run?.errors?.length > 0 && <div className="note warn small">{d.run.errors.slice(-3).join(' · ')}</div>}
      {!s && !ov.running && <div className="empty">No checks yet. Click <strong>Run check now</strong> to ask the AI engines your shopper questions. Then run the store audit on the Store audit tab.</div>}
      {s && (
        <>
          <div className="grid g4">
            <Stat label="Named in AI answers" value={pct(s.overall.rate)} sub={`${s.overall.named} of ${s.overall.answers} answers`} delta={delta(s.overall.rate, prev?.rate)} />
            <Stat label="Average position when named" value={s.overall.avgPosition ?? '–'} sub="1 means named first" />
            <Stat label="Share of shop mentions" value={pct(s.share)} sub="AADYA vs every shop named" delta={delta(s.share, prev?.share)} />
            <Stat label="AI spend this month" value={'$' + d.spendUsd.toFixed(2)} sub={`Cap $${d.config.monthlyCapUsd}`} />
          </div>
          {L.alerts?.length > 0 && (
            <div className="note teal"><strong>Changes since last check</strong><ul style={{ margin: '6px 0 0', paddingLeft: 18 }}>{L.alerts.map((a) => <li key={a}>{a}</li>)}</ul></div>
          )}
          <div className="grid g2">
            <Breakdown title="By engine" rows={s.engine} labels={ENGINES} />
            <Breakdown title="By state" rows={s.state} />
            <Breakdown title="By city" rows={s.city} />
            <Breakdown title="By language" rows={s.lang} />
            <Breakdown title="By product" rows={s.product} />
          </div>
          <div className="grid g2">
            <section className="card">
              <h2>AADYA vs competitors</h2>
              <table className="t">
                <thead><tr><th>Shop</th><th>Named in</th><th></th></tr></thead>
                <tbody>
                  <tr><td><strong>AADYA</strong></td><td className="num">{s.overall.named}</td><td><span className="row" style={{ gap: 8 }}><Meter value={s.overall.rate} /><span className="num small">{pct(s.overall.rate)}</span></span></td></tr>
                  {s.competitors.map((c) => <tr key={c.name}><td>{c.name}</td><td className="num">{c.named}</td><td><span className="row" style={{ gap: 8 }}><Meter value={c.rate} /><span className="num small">{pct(c.rate)}</span></span></td></tr>)}
                </tbody>
              </table>
              {!s.competitors.length && <span className="small muted">No competitors added yet. Add the shops the AI names most, from the list on the right.</span>}
            </section>
            <section className="card">
              <h2>Other shops the AI names</h2>
              <span className="small muted" style={{ marginTop: -6 }}>Named in 2 or more answers and not on your competitor list.</span>
              {s.suggested.length ? (
                <table className="t"><tbody>
                  {s.suggested.map((c) => <tr key={c.name}><td>{c.name}</td><td className="num">{c.named} answers</td><td style={{ textAlign: 'right' }}><button className="sm" disabled={busy} onClick={() => addComp(c.name)}>Add as competitor</button></td></tr>)}
                </tbody></table>
              ) : <span className="small muted">None yet.</span>}
            </section>
          </div>
          <SourceMap sources={s.sources} />
          {hist.length > 1 && (
            <section className="card">
              <h2>Past checks</h2>
              <table className="t">
                <thead><tr><th>Check</th><th>Named</th><th>Share of mentions</th><th>Cost</th></tr></thead>
                <tbody>{[...hist].reverse().map((h) => <tr key={h.id}><td>{runLabel(h.id)}</td><td className="num">{pct(h.rate)} ({h.named} of {h.answers})</td><td className="num">{pct(h.share)}</td><td className="num">${(h.costUsd || 0).toFixed(2)}</td></tr>)}</tbody>
              </table>
            </section>
          )}
        </>
      )}
    </>
  )
}

function SourceMap({ sources }) {
  const [all, setAll] = useState(false)
  if (!sources?.length) return null
  const list = all ? sources : sources.slice(0, 12)
  return (
    <section className="card">
      <div className="row between"><h2>Sites the AI trusts</h2><span className="small muted">From the sources each answer cited</span></div>
      <table className="t">
        <thead><tr><th>Site</th><th>Answers</th><th>With AADYA</th><th>Competitors it was cited for</th></tr></thead>
        <tbody>
          {list.map((x) => (
            <tr key={x.domain}>
              <td>{x.domain}{x.own && <span className="badge teal" style={{ marginLeft: 6 }}>AADYA</span>}{x.site && !x.own && <span className="badge" style={{ marginLeft: 6 }}>listing</span>}</td>
              <td className="num">{x.answers}</td>
              <td className="num">{x.withBrand ? x.withBrand : <span style={{ color: 'var(--danger)' }}>0</span>}</td>
              <td className="small">{x.withCompetitors.join(', ') || '–'}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {sources.length > 12 && <button className="sm linkish" onClick={() => setAll(!all)}>{all ? 'Show fewer' : `Show all ${sources.length}`}</button>}
    </section>
  )
}

// ---------------- answers ----------------

export function VisAnswers() {
  const runs = useApi('/visibility/runs')
  const [rid, setRid] = useState('')
  const done = (runs.data?.runs || []).filter((r) => r.done > 0)
  useEffect(() => { if (!rid && done.length) setRid(done[0].id) }, [done.length]) // eslint-disable-line react-hooks/exhaustive-deps
  const det = useApi(rid ? '/visibility/runs/' + rid : null, [rid])
  const [f, setF] = useState({ engine: '', city: '', lang: '', named: '' })
  const items = det.data?.answers || []
  const opts = (k) => [...new Set(items.map((a) => a[k]).filter(Boolean))]
  const shown = items.filter((a) => (!f.engine || a.engine === f.engine) && (!f.city || a.city === f.city) && (!f.lang || a.lang === f.lang)
    && (!f.named || (f.named === 'yes' ? a.named : !a.named)))
  return (
    <>
      <Head sub="Every answer from the last checks, with the shops it named and the sites it cited." />
      <VisTabs />
      {!runs.data ? <Loading error={runs.error} /> : !done.length ? <div className="empty">No answers yet. Run a check from the Overview tab.</div> : (
        <>
          <div className="row">
            <select aria-label="Check" value={rid} onChange={(e) => setRid(e.target.value)}>{done.map((r) => <option key={r.id} value={r.id}>{runLabel(r.id)} · {r.done} answers</option>)}</select>
            <select aria-label="Engine" value={f.engine} onChange={(e) => setF({ ...f, engine: e.target.value })}><option value="">All engines</option>{opts('engine').map((x) => <option key={x} value={x}>{ENGINES[x]}</option>)}</select>
            <select aria-label="City" value={f.city} onChange={(e) => setF({ ...f, city: e.target.value })}><option value="">All cities</option>{opts('city').map((x) => <option key={x}>{x}</option>)}</select>
            <select aria-label="Language" value={f.lang} onChange={(e) => setF({ ...f, lang: e.target.value })}><option value="">All languages</option>{opts('lang').map((x) => <option key={x}>{x}</option>)}</select>
            <select aria-label="Named" value={f.named} onChange={(e) => setF({ ...f, named: e.target.value })}><option value="">Named or not</option><option value="yes">AADYA named</option><option value="no">AADYA not named</option></select>
            <span className="small muted">{shown.length} answers</span>
          </div>
          {!det.data ? <Loading error={det.error} /> : <div className="stack">{shown.map((a) => <AnswerCard key={a.qid + a.engine} a={a} />)}</div>}
        </>
      )}
    </>
  )
}

function AnswerCard({ a }) {
  const [open, setOpen] = useState(false)
  return (
    <section className="card" style={{ gap: 8 }}>
      <div className="row between">
        <strong style={{ flex: 1, minWidth: 240 }}>{a.question}</strong>
        <span className="row" style={{ gap: 6 }}>
          <span className="badge">{ENGINES[a.engine]}</span><span className="badge">{a.city}</span><span className="badge">{a.lang}</span>
          {a.error ? <span className="badge danger">Failed</span> : a.named ? <span className="badge solid">AADYA named{a.position ? ` · #${a.position}` : ''}</span> : <span className="badge warn">Not named</span>}
        </span>
      </div>
      {a.error && <span className="small" style={{ color: 'var(--danger)' }}>{a.error}</span>}
      {a.said && <span className="small">What it says: {a.said}{a.sentiment === 'negative' && <span className="badge danger" style={{ marginLeft: 6 }}>negative</span>}</span>}
      {a.stores?.length > 0 && <span className="small muted">Shops named: {a.stores.join(', ')}</span>}
      {a.domains?.length > 0 && <span className="small muted">Sources: {a.domains.join(', ')}</span>}
      {a.answer && <button className="sm linkish" style={{ alignSelf: 'flex-start' }} onClick={() => setOpen(!open)}>{open ? 'Hide answer' : 'Show full answer'}</button>}
      {open && <div className="note small" style={{ whiteSpace: 'pre-wrap', maxHeight: 360, overflow: 'auto' }}>{a.answer}</div>}
    </section>
  )
}

// ---------------- fixes ----------------

const TYPE = { content: 'Content', listing: 'Listing', outreach: 'Outreach', store: 'Store', reputation: 'Reviews' }

export function VisFixes() {
  const fx = useApi('/visibility/fixes')
  const [run, busy] = useAction()
  const [showDone, setShowDone] = useState(false)
  const all = fx.data?.fixes || []
  const open = all.filter((f) => f.status === 'open')
  const closed = all.filter((f) => f.status !== 'open')
  const set = (f, status) => run(async () => { await api('/visibility/fixes/' + encodeURIComponent(f.id), { method: 'PUT', body: { status } }); fx.reload() },
    status === 'done' ? 'Marked done. The next check measures the effect.' : status === 'dismissed' ? 'Dismissed' : 'Reopened')
  const outreach = all.filter((f) => ['listing', 'outreach'].includes(f.type))
  return (
    <>
      <Head sub="Ranked by expected impact against effort. Built from the last check and the store audit." />
      <VisTabs />
      {!fx.data ? <Loading error={fx.error} /> : !all.length ? <div className="empty">No fixes yet. Run a check and the store audit first.</div> : (
        <>
          <h2>Top 5 this week</h2>
          <div className="stack">{open.slice(0, 5).map((f, i) => <FixCard key={f.id} f={f} n={i + 1} busy={busy} set={set} />)}</div>
          {open.length > 5 && <><h2 style={{ marginTop: 8 }}>More fixes</h2><div className="stack">{open.slice(5).map((f, i) => <FixCard key={f.id} f={f} n={i + 6} busy={busy} set={set} />)}</div></>}
          {outreach.length > 0 && (
            <section className="card">
              <h2>Outreach list</h2>
              <span className="small muted" style={{ marginTop: -6 }}>Sites the AI cites in answers that never name AADYA.</span>
              <table className="t"><thead><tr><th>Site</th><th>Why</th><th>Status</th></tr></thead>
                <tbody>{outreach.map((f) => <tr key={f.id}><td>{f.domain}</td><td className="small">{f.reason}</td><td>{f.status}</td></tr>)}</tbody></table>
            </section>
          )}
          {closed.length > 0 && <button className="sm linkish" style={{ alignSelf: 'flex-start' }} onClick={() => setShowDone(!showDone)}>{showDone ? 'Hide' : 'Show'} done and dismissed ({closed.length})</button>}
          {showDone && <div className="stack">{closed.map((f) => <FixCard key={f.id} f={f} busy={busy} set={set} />)}</div>}
        </>
      )}
    </>
  )
}

function FixCard({ f, n, busy, set }) {
  return (
    <section className="card" style={{ gap: 6, opacity: f.status === 'open' ? 1 : 0.6 }}>
      <div className="row between">
        <strong>{n ? `${n}. ` : ''}{f.title}</strong>
        <span className="row" style={{ gap: 6 }}>
          <span className="badge">{TYPE[f.type] || f.type}</span>
          <span className="badge teal">Impact {f.impact}/10</span>
          <span className="badge">Effort {f.effort}/5</span>
        </span>
      </div>
      <span className="small muted">{f.reason}</span>
      {f.action && <span className="small"><strong>Do this:</strong> {f.action}</span>}
      {f.evidence?.length > 0 && f.type === 'store' && <span className="small muted">Examples: {f.evidence.slice(0, 5).join(' · ')}</span>}
      {f.evidence?.length > 0 && f.type === 'content' && <span className="small muted">Named instead: {f.evidence.join(', ')}</span>}
      <div className="row">
        {f.status === 'open' ? <>
          <button className="sm primary" disabled={busy} onClick={() => set(f, 'done')}>Mark done</button>
          <button className="sm" disabled={busy} onClick={() => set(f, 'dismissed')}>Dismiss</button>
        </> : <button className="sm" disabled={busy} onClick={() => set(f, 'open')}>Reopen</button>}
      </div>
    </section>
  )
}

// ---------------- store audit ----------------

const SEV = { high: 'danger', medium: 'warn', low: '' }

export function VisAudit() {
  const ov = useApi('/visibility')
  const [run, busy] = useAction()
  const [audit, setAudit] = useState(null)
  useEffect(() => { if (ov.data) setAudit(ov.data.audit) }, [ov.data])
  const go = () => run(async () => setAudit(await api('/visibility/audit', { method: 'POST' })), 'Store audit finished')
  const areas = useMemo(() => {
    const g = {}
    for (const f of audit?.findings || []) (g[f.area] = g[f.area] || []).push(f)
    return g
  }, [audit])
  return (
    <>
      <Head sub="Checks the public store for gaps that stop AI tools understanding AADYA." extra={<button className="primary" disabled={busy} onClick={go}>{busy ? 'Checking the store…' : 'Run store audit'}</button>} />
      <VisTabs />
      {!ov.data ? <Loading error={ov.error} /> : !audit ? <div className="empty">No audit yet. Click <strong>Run store audit</strong>. It reads goaadya.com's public pages and takes about 20 seconds.</div> : (
        <>
          <div className="small muted">Checked {fmtTime(audit.at)} · {audit.products} products · {audit.pages} pages · markup found: {audit.schema.join(', ') || 'none'}</div>
          {!audit.findings.length && <div className="note teal">No gaps found.</div>}
          {Object.entries(areas).map(([area, list]) => (
            <section className="card" key={area}>
              <h2>{area}</h2>
              {list.map((f) => (
                <div key={f.id} className="stack" style={{ gap: 4, borderTop: '1px solid var(--surface)', paddingTop: 10 }}>
                  <div className="row"><span className={'badge ' + SEV[f.severity]}>{f.severity}</span><strong>{f.title}</strong></div>
                  <span className="small muted">{f.detail}</span>
                  {f.fix && <span className="small"><strong>Fix:</strong> {f.fix}</span>}
                  {f.examples?.length > 0 && <span className="small muted">For example: {f.examples.join(' · ')}</span>}
                </div>
              ))}
            </section>
          ))}
          <div className="note small">Business Profile health, reviews, Search Console and Merchant Center checks switch on once Google approves the Business Profile API access.</div>
        </>
      )}
    </>
  )
}

// ---------------- setup ----------------

const csv = (a) => (a || []).join(', ')
const uncsv = (s) => s.split(',').map((x) => x.trim()).filter(Boolean)

export function VisSetup() {
  const ov = useApi('/visibility')
  const [c, setC] = useState(null)
  const [run, busy] = useAction()
  const [sLang, setSLang] = useState('English')
  const [qf, setQf] = useState('')
  useEffect(() => { if (ov.data) setC(ov.data.config) }, [ov.data])
  if (!c) return <><Head /><VisTabs /><Loading error={ov.error} /></>
  const p = c.profile
  const setP = (k, v) => setC({ ...c, profile: { ...p, [k]: v } })
  const setQ = (i, k, v) => setC({ ...c, questions: c.questions.map((q, j) => (j === i ? { ...q, [k]: v } : q)) })
  const addQ = (q) => setC((cur) => {
    let n = Math.max(0, ...cur.questions.map((x) => parseInt(x.id.slice(1), 10) || 0))
    const items = (Array.isArray(q) ? q : [q]).map((x) => ({ ...x, id: 'q' + String(++n).padStart(2, '0') }))
    return { ...cur, questions: [...cur.questions, ...items] }
  })
  const save = () => run(async () => { const out = await api('/config/visibility', { method: 'PUT', body: c }); setC(out) }, 'Saved. The next check uses these settings.')
  const suggest = () => run(async () => {
    const r = await api('/visibility/suggest-questions', { method: 'POST', body: { lang: sLang, count: 8 } })
    addQ(r.questions)
    return r
  }, 'Suggested questions added at the bottom. Edit them, then Save.')
  const keys = ov.data.keys
  return (
    <>
      <Head sub="The store profile, competitors and questions every check uses." extra={<button className="primary" disabled={busy} onClick={save}>{busy ? 'Saving…' : 'Save'}</button>} />
      <VisTabs />
      <div className="grid g2">
        <section className="card">
          <h2>Store profile</h2>
          <label className="field">Name<input value={p.name} onChange={(e) => setP('name', e.target.value)} /></label>
          <label className="field">Other names AI might use (comma separated)<input value={csv(p.aliases)} onChange={(e) => setP('aliases', uncsv(e.target.value))} /></label>
          <label className="field">Website<input value={p.website} onChange={(e) => setP('website', e.target.value)} /></label>
          <label className="field">About (one or two lines, used to tell AADYA apart from other shops)<textarea rows={3} value={p.about} onChange={(e) => setP('about', e.target.value)} /></label>
          <label className="field">Cities to check (comma separated)<input value={csv(p.cities)} onChange={(e) => setP('cities', uncsv(e.target.value))} /></label>
          <label className="field">Products (comma separated)<input value={csv(p.products)} onChange={(e) => setP('products', uncsv(e.target.value))} /></label>
        </section>
        <section className="card">
          <h2>Competitors</h2>
          <span className="small muted" style={{ marginTop: -6 }}>Up to 10. Add from the Overview tab when the AI names a new shop.</span>
          {(c.competitors || []).map((x, i) => (
            <div className="row" key={i}>
              <input aria-label="Competitor name" style={{ flex: 1 }} value={x.name} onChange={(e) => setC({ ...c, competitors: c.competitors.map((y, j) => (j === i ? { ...y, name: e.target.value } : y)) })} />
              <input aria-label="Other names" placeholder="Other names" style={{ flex: 1 }} value={csv(x.aliases)} onChange={(e) => setC({ ...c, competitors: c.competitors.map((y, j) => (j === i ? { ...y, aliases: uncsv(e.target.value) } : y)) })} />
              <button className="sm" onClick={() => setC({ ...c, competitors: c.competitors.filter((_, j) => j !== i) })}>Remove</button>
            </div>
          ))}
          {(c.competitors || []).length < 10 && <button className="sm" style={{ alignSelf: 'flex-start' }} onClick={() => setC({ ...c, competitors: [...(c.competitors || []), { name: '', aliases: [] }] })}>Add competitor</button>}
          <h2 style={{ marginTop: 8 }}>Engines and schedule</h2>
          {Object.entries(ENGINES).map(([k, label]) => (
            <label key={k} className="check">
              <input type="checkbox" checked={c.engines[k] !== false} onChange={(e) => setC({ ...c, engines: { ...c.engines, [k]: e.target.checked } })} />
              {label} {keys[k] ? <span className="badge teal">key added</span> : <span className="badge warn">no key yet</span>}
            </label>
          ))}
          <div className="row">
            <label className="check"><input type="checkbox" checked={c.schedule.enabled} onChange={(e) => setC({ ...c, schedule: { ...c.schedule, enabled: e.target.checked } })} />Run every</label>
            <select aria-label="Day" value={c.schedule.day} onChange={(e) => setC({ ...c, schedule: { ...c.schedule, day: e.target.value } })}>{DAYS.map((x) => <option key={x}>{x}</option>)}</select>
            <span className="small muted">at 2 am</span>
          </div>
          <label className="field">Monthly AI spend cap (USD)<input type="number" min="1" max="200" value={c.monthlyCapUsd} onChange={(e) => setC({ ...c, monthlyCapUsd: Number(e.target.value) })} /></label>
          <div className="row" style={{ gap: 8 }}>
            <span className="small">Every other week only:</span>
            {LANGS.map((l) => (
              <label key={l} className="check small">
                <input type="checkbox" checked={(c.everyOtherWeek || []).includes(l)} onChange={(e) => setC({ ...c, everyOtherWeek: e.target.checked ? [...(c.everyOtherWeek || []), l] : c.everyOtherWeek.filter((x) => x !== l) })} />{l}
              </label>
            ))}
          </div>
          <label className="check"><input type="checkbox" checked={!!c.summaryOnWhatsApp} onChange={(e) => setC({ ...c, summaryOnWhatsApp: e.target.checked })} />Send the weekly summary on WhatsApp</label>
        </section>
      </div>
      <section className="card">
        <div className="row between">
          <h2>Shopper questions ({c.questions.filter((q) => q.on !== false).length} on · {c.questions.filter((q) => q.on !== false && (q.rotate === undefined || q.rotate === null || q.rotate === '')).length} weekly)</h2>
          <div className="row">
            <select aria-label="Show questions for" value={qf} onChange={(e) => setQf(e.target.value)}>
              <option value="">All places</option><option value="@weekly">Weekly questions</option><option value="@monthly">Monthly city questions</option>
              {(p.cities || []).map((x) => <option key={x} value={x}>{x}</option>)}
            </select>
            <select aria-label="Language for suggestions" value={sLang} onChange={(e) => setSLang(e.target.value)}>{LANGS.map((l) => <option key={l}>{l}</option>)}</select>
            <button className="sm" disabled={busy} onClick={suggest}>Suggest 8 with AI</button>
            <button className="sm" onClick={() => addQ({ text: '', lang: 'English', city: p.cities[0] || '', product: p.products[0] || '', on: true })}>Add question</button>
          </div>
        </div>
        <span className="small muted" style={{ marginTop: -6 }}>Write them the way shoppers type. Don't mention AADYA. Each question costs about 2 cents per engine per check. "Monthly" questions run in one week of each 4, so every city is checked once a month.</span>
        <table className="t">
          <thead><tr><th>On</th><th>Question</th><th>Language</th><th>City</th><th>Product</th><th>Checked</th><th></th></tr></thead>
          <tbody>
            {c.questions.map((q, i) => [q, i]).filter(([q]) => {
              const monthly = !(q.rotate === undefined || q.rotate === null || q.rotate === '')
              return !qf || (qf === '@weekly' ? !monthly : qf === '@monthly' ? monthly : q.city === qf)
            }).map(([q, i]) => (
              <tr key={q.id}>
                <td><input type="checkbox" aria-label="Question on" checked={q.on !== false} onChange={(e) => setQ(i, 'on', e.target.checked)} /></td>
                <td style={{ minWidth: 280 }}><input aria-label="Question" style={{ width: '100%' }} value={q.text} onChange={(e) => setQ(i, 'text', e.target.value)} /></td>
                <td><select aria-label="Language" value={q.lang} onChange={(e) => setQ(i, 'lang', e.target.value)}>{LANGS.map((l) => <option key={l}>{l}</option>)}</select></td>
                <td><select aria-label="City" value={q.city} onChange={(e) => setQ(i, 'city', e.target.value)}>{[...new Set([...(p.cities || []), q.city])].filter(Boolean).map((x) => <option key={x}>{x}</option>)}</select></td>
                <td><select aria-label="Product" value={q.product} onChange={(e) => setQ(i, 'product', e.target.value)}>{[...new Set([...(p.products || []), q.product])].filter(Boolean).map((x) => <option key={x}>{x}</option>)}</select></td>
                <td><select aria-label="How often" value={q.rotate ?? ''} onChange={(e) => setQ(i, 'rotate', e.target.value === '' ? null : Number(e.target.value))}>
                  <option value="">Weekly</option>{[0, 1, 2, 3].map((w) => <option key={w} value={w}>Monthly (group {w + 1})</option>)}
                </select></td>
                <td><button className="sm" onClick={() => setC({ ...c, questions: c.questions.filter((_, j) => j !== i) })}>Remove</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  )
}
