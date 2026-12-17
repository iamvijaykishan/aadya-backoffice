import { useEffect, useMemo, useState } from 'react'
import { api } from '../api.js'
import { useT } from '../i18n.jsx'
import { Loading, useAction, useApi, useToast } from '../ui.jsx'

// Other names people type for a country, mapped to the name in India Post's sheet.
const ALIASES = {
  uk: 'Great Britain', 'united kingdom': 'Great Britain', london: 'Great Britain', england: 'Great Britain', britain: 'Great Britain',
  usa: 'United States of America', us: 'United States of America', america: 'United States of America',
  uae: 'United Arab Emirates', dubai: 'United Arab Emirates', 'abu dhabi': 'United Arab Emirates', sharjah: 'United Arab Emirates',
  ksa: 'Saudi Arabia', saudi: 'Saudi Arabia', nz: 'New Zealand'
}
const STEP = 250
const rupees = (n) => '₹' + Math.round(n).toLocaleString('en-IN')
const cost = ([first, extra], grams) => first + Math.max(0, Math.ceil((grams - STEP) / STEP)) * extra

export default function IntlShipping() {
  const { t } = useT()
  const toast = useToast()
  const data = useApi('/intl-shipping')
  const [run, busy] = useAction()
  const [courier, setCourier] = useState('India Post')
  const [service, setService] = useState('standard')
  const [query, setQuery] = useState('')
  const [country, setCountry] = useState('')
  const [blouses, setBlouses] = useState(1)
  const [extraGrams, setExtraGrams] = useState(0)
  const [settings, setSettings] = useState(null)
  const [found, setFound] = useState(null) // place lookup: { place, country, region, sure } or { place, loading } or { place, error }
  useEffect(() => { if (data.data) setSettings(data.data.settings) }, [data.data])

  const couriers = data.data?.couriers || {}
  const sheet = couriers[courier]
  const countries = sheet?.countries || []
  const direct = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return countries
    const alias = ALIASES[q]
    return countries.filter((c) => c.country.toLowerCase().includes(q) || c.country === alias)
  }, [query, countries])
  // A town or region that isn't a country name: ask the app which country it's in.
  useEffect(() => {
    const q = query.trim()
    if (direct.length || q.length < 3 || !countries.length) { setFound(null); return undefined }
    setFound({ place: q, loading: true })
    const id = setTimeout(() => {
      api('/intl-shipping/where', { query: { place: q, courier } })
        .then((r) => setFound(r.country ? r : { place: q, error: t('placeNotFound') }))
        .catch((e) => setFound({ place: q, error: e.message }))
    }, 700)
    return () => clearTimeout(id)
  }, [query, direct.length, courier]) // eslint-disable-line react-hooks/exhaustive-deps
  const matches = direct.length ? direct : countries.filter((c) => found?.country === c.country)
  useEffect(() => {
    if (matches.length && !matches.some((c) => c.country === country)) setCountry(matches[0].country)
  }, [matches]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!settings) return <><h1>{t('intlShip')}</h1><Loading error={data.error} /></>

  const c = countries.find((x) => x.country === country)
  const grams = Number(blouses || 0) * Number(settings.blouseGrams) + Number(extraGrams || 0)
  const express = service === 'express'
  let problem = ''
  if (c && express && !c.speed) problem = t('expressNotRunning')
  else if (c && express && c.speedMaxKg && grams > c.speedMaxKg * 1000) problem = `${t('overLimit')} ${c.speedMaxKg} kg`
  else if (c && !express && grams > settings.normalMaxKg * 1000) problem = `${t('overLimit')} ${settings.normalMaxKg} kg`
  const courierCharge = c && !problem && grams > 0 ? cost(express ? c.speed : c.normal, grams) : null
  const tax = courierCharge != null ? (courierCharge * Number(settings.taxPct)) / 100 : null
  const total = courierCharge != null ? courierCharge + Number(settings.packing) + tax : null
  const serviceName = express ? t('express') : t('standard')

  const quoteText = total != null && [
    `Shipping to ${c.country} by ${courier} ${serviceName} (${(grams / 1000).toLocaleString('en-IN')} kg):`,
    `Courier charge: ${rupees(courierCharge)}`,
    `Packing: ${rupees(settings.packing)}`,
    `Tax (GST ${settings.taxPct}%): ${rupees(tax)}`,
    `Total: ${rupees(total)}`,
    express && c.days ? `Delivery: about ${c.days} days after dispatch, plus customs time.` : 'Customs duty, if any, is paid by the customer.'
  ].join('\n')

  const copy = () => navigator.clipboard.writeText(quoteText).then(() => toast(t('copied')))
  const saveSettings = () => run(async () => {
    const r = await api('/intl-shipping/settings', { method: 'PUT', body: settings })
    setSettings(r.settings)
  }, t('saved'))
  const upload = (file) => file && run(async () => {
    const b64 = await new Promise((ok, bad) => {
      const fr = new FileReader()
      fr.onload = () => ok(fr.result)
      fr.onerror = bad
      fr.readAsDataURL(file)
    })
    const r = await api('/intl-shipping/rates', { method: 'POST', body: { courier, filename: file.name, file: b64 } })
    data.reload?.()
    return r
  }, t('ratesUploaded'))

  return (
    <>
      <div className="head">
        <div><h1>{t('intlShip')}</h1><div className="sub">{t('intlShipSub')}</div></div>
      </div>
      <div className="note teal">{t('retailOnly')}</div>

      <div className="grid g2">
        <section className="card">
          <h2>{t('quote')}</h2>
          <label className="field">{t('courier')}
            <select value={courier} onChange={(e) => setCourier(e.target.value)}>
              {(Object.keys(couriers).length ? Object.keys(couriers) : ['India Post']).map((k) => <option key={k}>{k}</option>)}
            </select>
          </label>
          <label className="field">{t('service')}
            <select value={service} onChange={(e) => setService(e.target.value)}>
              <option value="standard">{t('standard')}</option>
              <option value="express">{t('express')}</option>
            </select>
          </label>
          <label className="field">{t('country')}
            <input value={query} placeholder={t('countrySearch')} onChange={(e) => setQuery(e.target.value)} />
          </label>
          {found?.loading && <div className="small muted">{t('placeLooking')} “{found.place}”…</div>}
          {found?.country && <div className={'note ' + (found.sure ? 'teal' : 'warn')}>{found.place} → <b>{found.country}</b>{found.region ? ` (${found.region})` : ''}{found.sure ? '' : ' · ' + t('placeCheck')}</div>}
          {found?.error && <div className="note warn">{found.error}</div>}
          <select aria-label={t('country')} value={country} onChange={(e) => setCountry(e.target.value)} size={Math.min(6, Math.max(2, matches.length))}>
            {matches.map((x) => <option key={x.country} value={x.country}>{x.country}</option>)}
          </select>
          <div className="row">
            <label className="field" style={{ flex: 1 }}>{t('blouses')}
              <input type="number" min="0" value={blouses} onChange={(e) => setBlouses(e.target.value)} />
            </label>
            <label className="field" style={{ flex: 1 }}>{t('otherGrams')}
              <input type="number" min="0" step="50" value={extraGrams} onChange={(e) => setExtraGrams(e.target.value)} />
            </label>
          </div>
          <div className="small muted">{t('weight')}: {grams.toLocaleString('en-IN')} g ({blouses || 0} × {settings.blouseGrams} g{Number(extraGrams) ? ` + ${extraGrams} g` : ''})</div>
        </section>

        <section className="card">
          <h2>{c ? c.country : t('country')}</h2>
          {!sheet && <div className="note warn">{t('noRates')}</div>}
          {problem && <div className="note warn">{problem}</div>}
          {total != null && (
            <>
              <table className="quote">
                <tbody>
                  <tr><td>{t('courierCharge')} <span className="small muted">({courier} {serviceName})</span></td><td className="num">{rupees(courierCharge)}</td></tr>
                  <tr><td>{t('packing')}</td><td className="num">{rupees(settings.packing)}</td></tr>
                  <tr><td>{t('tax')} <span className="small muted">(GST {settings.taxPct}% {t('onCourier')})</span></td><td className="num">{rupees(tax)}</td></tr>
                  <tr className="total"><td>{t('total')}</td><td className="num">{rupees(total)}</td></tr>
                </tbody>
              </table>
              {express && c.days && <div className="small muted">{t('deliveryDays')}: {c.days} {t('days')}</div>}
              <pre className="small" style={{ whiteSpace: 'pre-wrap', background: 'var(--surface)', padding: 10, borderRadius: 8, margin: 0 }}>{quoteText}</pre>
              <button className="primary" onClick={copy}>{t('copyQuote')}</button>
            </>
          )}
        </section>

        <section className="card">
          <h2>{t('charges')}</h2>
          <div className="row">
            <label className="field" style={{ flex: 1 }}>{t('blouseGrams')}<input type="number" min="0" value={settings.blouseGrams} onChange={(e) => setSettings({ ...settings, blouseGrams: e.target.value })} /></label>
            <label className="field" style={{ flex: 1 }}>{t('packing')} (₹)<input type="number" min="0" value={settings.packing} onChange={(e) => setSettings({ ...settings, packing: e.target.value })} /></label>
            <label className="field" style={{ flex: 1 }}>{t('tax')} (%)<input type="number" min="0" step="0.5" value={settings.taxPct} onChange={(e) => setSettings({ ...settings, taxPct: e.target.value })} /></label>
          </div>
          <button disabled={busy} onClick={saveSettings}>{t('save')}</button>
        </section>

        <section className="card">
          <h2>{t('rateSheet')}</h2>
          {sheet
            ? <div className="small">{courier}: {sheet.file} · {sheet.countries.length} {t('countries')} · {new Date(sheet.uploadedAt).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })}</div>
            : <div className="small muted">{t('noRates')}</div>}
          <label className="field">{t('uploadRates')}
            <input type="file" accept=".xlsx" disabled={busy} onChange={(e) => { upload(e.target.files[0]); e.target.value = '' }} />
          </label>
          <div className="small muted">{t('rateSheetHelp')}</div>
        </section>
      </div>
    </>
  )
}
