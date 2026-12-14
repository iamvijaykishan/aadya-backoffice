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
    await api('/config/visibility', { method: 'PUT', body: { competitors: comps } })
    await api('/visibility/rescore', { method: 'POST' }).catch(() => {})
    ov.reload()
  }, `${name} added to competitors`)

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
  const [drafting, setDrafting] = useState(null)
  const cardProps = { busy, set, onDraft: setDrafting }
  return (
    <>
      <Head sub="Ranked by expected impact against effort. Built from the last check and the store audit." />
      <VisTabs />
      {!fx.data ? <Loading error={fx.error} /> : !all.length ? <div className="empty">No fixes yet. Run a check and the store audit first.</div> : (
        <>
          <h2>Top 5 this week</h2>
          <div className="stack">{open.slice(0, 5).map((f, i) => <FixCard key={f.id} f={f} n={i + 1} {...cardProps} />)}</div>
          {open.length > 5 && <><h2 style={{ marginTop: 8 }}>More fixes</h2><div className="stack">{open.slice(5).map((f, i) => <FixCard key={f.id} f={f} n={i + 6} {...cardProps} />)}</div></>}
          {outreach.length > 0 && (
            <section className="card">
              <h2>Outreach list</h2>
              <span className="small muted" style={{ marginTop: -6 }}>Sites the AI cites in answers that never name AADYA.</span>
              <table className="t"><thead><tr><th>Site</th><th>Why</th><th>Status</th></tr></thead>
                <tbody>{outreach.map((f) => <tr key={f.id}><td>{f.domain}</td><td className="small">{f.reason}</td><td>{f.status}</td></tr>)}</tbody></table>
            </section>
          )}
          {closed.length > 0 && <button className="sm linkish" style={{ alignSelf: 'flex-start' }} onClick={() => setShowDone(!showDone)}>{showDone ? 'Hide' : 'Show'} done and dismissed ({closed.length})</button>}
          {showDone && <div className="stack">{closed.map((f) => <FixCard key={f.id} f={f} {...cardProps} />)}</div>}
          {drafting && <DraftModal fix={drafting} shopify={fx.data.shopify} onClose={() => { setDrafting(null); fx.reload() }} />}
        </>
      )}
    </>
  )
}

const DRAFT_LABEL = { drafted: 'Draft ready', applied: 'Applied to Shopify', partly: 'Partly applied', undone: 'Undone', drafting: 'Writing draft…', failed: 'Draft failed' }

function FixCard({ f, n, busy, set, onDraft }) {
  return (
    <section className="card" style={{ gap: 6, opacity: f.status === 'open' ? 1 : 0.6 }}>
      <div className="row between">
        <strong>{n ? `${n}. ` : ''}{f.title}</strong>
        <span className="row" style={{ gap: 6 }}>
          <span className="badge">{TYPE[f.type] || f.type}</span>
          <span className="badge teal">Impact {f.impact}/10</span>
          <span className="badge">Effort {f.effort}/5</span>
          {f.draft && <span className={'badge ' + (f.draft === 'applied' ? 'solid' : 'teal')}>{DRAFT_LABEL[f.draft] || f.draft}</span>}
        </span>
      </div>
      <span className="small muted">{f.reason}</span>
      {f.action && <span className="small"><strong>Do this:</strong> {f.action}</span>}
      {f.evidence?.length > 0 && f.type === 'store' && <span className="small muted">Examples: {f.evidence.slice(0, 5).join(' · ')}</span>}
      {f.evidence?.length > 0 && f.type === 'content' && <span className="small muted">Named instead: {f.evidence.join(', ')}</span>}
      <div className="row">
        <button className="sm primary" onClick={() => onDraft(f)}>{f.draft ? 'Open draft' : 'Draft the fix'}</button>
        {f.status === 'open' ? <>
          <button className="sm" disabled={busy} onClick={() => set(f, 'done')}>Mark done</button>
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
          {audit.productsNote && <div className="small muted">{audit.productsNote}</div>}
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
                  {f.source && <span className="small muted">Source: {f.source}</span>}
                </div>
              ))}
            </section>
          ))}
          {audit.passed?.length > 0 && (
            <section className="card"><h2>Checked and fine</h2>
              {audit.passed.map((t) => <div key={t} className="small">✓ {t}</div>)}
            </section>
          )}
          {audit.notChecked?.length > 0 && (
            <section className="card"><h2>Not checked</h2>
              {audit.notChecked.map((t) => <div key={t} className="small muted">• {t}</div>)}
            </section>
          )}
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
  const save = () => run(async () => {
    const out = await api('/config/visibility', { method: 'PUT', body: c }); setC(out)
    await api('/visibility/rescore', { method: 'POST' }).catch(() => {})  // competitor changes show straight away
  }, 'Saved. Competitor changes show on the Overview now; other changes apply from the next check.')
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
          <label className="field">Store facts the AI may use (delivery, exchanges, sizes, timings). Drafted pages state only these.<textarea rows={9} value={p.facts || ''} onChange={(e) => setP('facts', e.target.value)} /></label>
          <div className="row">
            <label className="field" style={{ flex: 1 }}>Phone<input value={p.phone || ''} onChange={(e) => setP('phone', e.target.value)} /></label>
            <label className="field" style={{ flex: 1 }}>WhatsApp<input value={p.whatsapp || ''} onChange={(e) => setP('whatsapp', e.target.value)} /></label>
          </div>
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


// ---------------- drafting a fix ----------------

function Copy({ text, label = 'Copy' }) {
  const [ok, setOk] = useState(false)
  return <button className="sm" onClick={() => { navigator.clipboard?.writeText(text || ''); setOk(true); setTimeout(() => setOk(false), 1500) }}>{ok ? 'Copied' : label}</button>
}

function DraftModal({ fix, shopify, onClose }) {
  const [d, setD] = useState(undefined)
  const [run, busy] = useAction()
  const [preview, setPreview] = useState(false)
  const path = '/visibility/drafts/' + encodeURIComponent(fix.id)
  useEffect(() => { api(path).then((r) => setD(r.draft)).catch(() => setD(null)) }, [path])
  const writing = d?.status === 'drafting'
  // The AI writes in the background; check every 4 seconds until it's done.
  useEffect(() => {
    if (!writing) return undefined
    const id = setInterval(() => api(path).then((r) => setD(r.draft)).catch(() => {}), 4000)
    return () => clearInterval(id)
  }, [writing, path])
  const make = (more) => run(async () => setD((await api(path, { method: 'POST', body: { more } })).draft))
  const saveEdits = () => run(async () => setD((await api(path, { method: 'PUT', body: d })).draft), 'Edits saved')
  const apply = () => run(async () => { await api(path, { method: 'PUT', body: d }); setD((await api(path + '/apply', { method: 'POST' })).draft) }, 'Applied to Shopify')
  const undo = () => run(async () => setD((await api(path + '/undo', { method: 'POST' })).draft), 'Undone in Shopify')
  const canApply = d && ['page', 'products', 'alts'].includes(d.kind)
  const applied = d && ['applied', 'partly'].includes(d.status)
  const set = (k, v) => setD({ ...d, [k]: v })

  return (
    <Modal title={fix.title} onClose={onClose} width={860}>
      {d === undefined ? <Loading /> : writing ? (
        <div className="stack" aria-busy="true">
          <strong>Writing the draft…</strong>
          <span className="small muted">This takes 20–60 seconds. You can close this window; the draft will be here when you come back.</span>
          <div className="bar"><span style={{ width: '60%' }} /></div>
        </div>
      ) : !d || (d.status === 'failed' && !d.kind) ? (
        <div className="stack">
          <p style={{ margin: 0 }}>{fix.action || fix.reason}</p>
          <p className="small muted" style={{ margin: 0 }}>The AI writes the fix using only the store profile facts in Settings and your own product data. You review everything before anything changes.</p>
          {d?.error && <div className="note danger small">The last try failed: {d.error}</div>}
          <div><button className="primary" disabled={busy} onClick={() => make(false)}>Draft with AI</button></div>
        </div>
      ) : (
        <div className="stack">
          {d.error && <div className="note danger small">The last redraft failed: {d.error}. The earlier draft is shown below.</div>}
          {d.status && <div className="row"><span className={'badge ' + (d.status === 'applied' ? 'solid' : 'teal')}>{DRAFT_LABEL[d.status] || d.status}</span>{d.updatedAt && <span className="small muted">Updated {fmtTime(d.updatedAt)}</span>}</div>}
          {d.kind === 'page' && <>
            <label className="field">Page title<input value={d.title} onChange={(e) => set('title', e.target.value)} /></label>
            <label className="field">Web address (handle)<input value={d.handle} onChange={(e) => set('handle', e.target.value)} /></label>
            <label className="field">Search description<input value={d.meta} onChange={(e) => set('meta', e.target.value)} /></label>
            <div className="row between"><strong className="small">Page content</strong><span className="row"><button className="sm" onClick={() => setPreview(!preview)}>{preview ? 'Edit HTML' : 'Preview'}</button><Copy text={d.html} label="Copy HTML" /></span></div>
            {preview ? <div className="note" style={{ maxHeight: 420, overflow: 'auto', background: '#fff', border: '1px solid var(--line)' }} dangerouslySetInnerHTML={{ __html: d.html }} />
              : <textarea rows={16} style={{ fontFamily: 'ui-monospace, monospace', fontSize: 12 }} value={d.html} onChange={(e) => set('html', e.target.value)} />}
            {d.applied?.pageId && <div className="note teal small">Created in Shopify as a hidden page ({d.applied.handle}). Publish it from Shopify admin › Online Store › Pages.</div>}
          </>}
          {d.kind === 'products' && <>
            {!d.items?.length && <div className="note">{d.note}</div>}
            {d.items?.map((it, idx) => (
              <div key={it.id} className="card" style={{ gap: 6 }}>
                <div className="row between"><strong className="small">{it.title}</strong>{d.applied?.products?.[it.id] && <span className="badge solid">applied</span>}</div>
                <span className="small muted">Now: {it.before || '(empty)'}</span>
                <textarea rows={6} style={{ fontSize: 13 }} value={it.html} onChange={(e) => setD({ ...d, items: d.items.map((x, j) => (j === idx ? { ...x, html: e.target.value } : x)) })} />
              </div>
            ))}
            {d.remaining > 0 && <span className="small muted">{d.remaining} more products with short descriptions after these.</span>}
          </>}
          {d.kind === 'alts' && <>
            <p style={{ margin: 0 }}>{d.note}</p>
            <span className="small muted">Pattern: {d.pattern}. Example: “{d.items?.[0]?.example}”</span>
            {d.left > 0 && <span className="small">{d.left} products still to do. Click Apply again for the next batch.</span>}
          </>}
          {d.kind === 'listing' && <>
            {d.stores?.map((st) => (
              <div key={st.name} className="card" style={{ gap: 4 }}>
                <div className="row between"><strong className="small">{st.name}</strong><Copy text={`${st.name}\n${st.address}\nPhone: ${st.phone}\nWhatsApp: ${st.whatsapp}\nHours: ${st.hours}\n${st.website}`} /></div>
                <span className="small">{st.address} · {st.phone} · WhatsApp {st.whatsapp} · {st.hours} · {st.website}</span>
              </div>
            ))}
            <label className="field">Short description<input value={d.short} onChange={(e) => set('short', e.target.value)} /></label>
            <label className="field">Long description<textarea rows={5} value={d.long} onChange={(e) => set('long', e.target.value)} /></label>
            <div className="row"><Copy text={d.short} label="Copy short" /><Copy text={d.long} label="Copy long" /><Copy text={(d.categories || []).join(', ')} label="Copy categories" /><Copy text={(d.keywords || []).join(', ')} label="Copy keywords" /></div>
            <span className="small muted">Categories: {(d.categories || []).join(', ')} · Keywords: {(d.keywords || []).join(', ')}</span>
            {d.message && <><label className="field">Message to the site<textarea rows={6} value={d.message} onChange={(e) => set('message', e.target.value)} /></label><div><Copy text={d.message} label="Copy message" /></div></>}
          </>}
          {d.kind === 'message' && <>
            <label className="field">English<textarea rows={4} value={d.english} onChange={(e) => set('english', e.target.value)} /></label>
            <label className="field">Malayalam<textarea rows={4} value={d.malayalam} onChange={(e) => set('malayalam', e.target.value)} /></label>
            <div className="row"><Copy text={d.english} label="Copy English" /><Copy text={d.malayalam} label="Copy Malayalam" /></div>
          </>}
          {d.kind === 'snippet' && <>
            <div className="row between"><strong className="small">{d.title}</strong><Copy text={d.code} label="Copy code" /></div>
            <textarea rows={12} style={{ fontFamily: 'ui-monospace, monospace', fontSize: 12 }} value={d.code} onChange={(e) => set('code', e.target.value)} />
          </>}
          {(d.kind === 'snippet' || d.kind === 'manual') && d.steps && <ol style={{ margin: 0, paddingLeft: 18 }} className="small">{d.steps.map((x) => <li key={x}>{x}</li>)}</ol>}
          {d.kind === 'manual' && d.examples?.length > 0 && <span className="small muted">Products: {d.examples.join(' · ')}</span>}
          {d.note && d.kind !== 'alts' && <div className="note small">{d.note}</div>}
          {canApply && !shopify && <div className="note warn small">Apply to Shopify switches on once the Shopify key is added (aadya/shopify). Until then, copy the draft into Shopify by hand.</div>}
          <div className="row">
            {canApply && <button className="primary" disabled={busy || !shopify || (d.kind === 'page' && d.applied?.pageId) || (d.status === 'applied' && d.kind !== 'products')} onClick={apply}>
              {d.kind === 'page' ? 'Create hidden page in Shopify' : d.kind === 'alts' ? 'Apply next batch to Shopify' : 'Apply to Shopify'}</button>}
            {applied && canApply && <button disabled={busy || !shopify} onClick={undo}>Undo in Shopify</button>}
            {!['manual', 'alts'].includes(d.kind) && <button disabled={busy} onClick={saveEdits}>Save edits</button>}
            {d.kind === 'products' && d.remaining > 0 && <button disabled={busy} onClick={() => make(true)}>Draft next batch</button>}
            <button disabled={busy} onClick={() => make(false)}>{busy ? 'Working…' : 'Redraft'}</button>
          </div>
        </div>
      )}
    </Modal>
  )
}
