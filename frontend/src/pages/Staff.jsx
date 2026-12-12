import { useState } from 'react'
import { api, SITE_SHORT } from '../api.js'
import { useT } from '../i18n.jsx'
import { Loading, Modal, useAction, useApi } from '../ui.jsx'
import { RosterTabs } from './RosterWeek.jsx'

const BLANK = { name: '', role: 'Sales', home: 'TS', canWork: ['TS'], fixedSite: false, phone: '', lang: 'ml', active: true, note: '' }

export default function Staff() {
  const { t } = useT()
  const staff = useApi('/staff')
  const sites = useApi('/sites')
  const [run, busy] = useAction()
  const [edit, setEdit] = useState(null)

  const save = () => run(async () => {
    const id = edit.id || 'new'
    await api('/staff/' + id, { method: 'PUT', body: { ...edit, order: edit.order || (staff.data.length + 1) } })
    setEdit(null); staff.reload()
  }, 'Saved')

  const siteList = sites.data || []
  return (
    <>
      <div className="head">
        <div><h1>{t('staff')}</h1><div className="sub">Only you and Manju see this. Staff get their roster on WhatsApp.</div></div>
        <button className="primary" onClick={() => setEdit({ ...BLANK })}>{t('add')} person</button>
      </div>
      <RosterTabs />
      {!staff.data ? <Loading error={staff.error} /> : (
        <section className="card">
          <table className="t">
            <thead><tr><th>Name</th><th>Role</th><th>{t('home')}</th><th>Can work at</th><th>{t('phone')}</th><th>{t('status')}</th><th /></tr></thead>
            <tbody>
              {staff.data.map((p) => (
                <tr key={p.id} style={{ opacity: p.active === false ? 0.5 : 1 }}>
                  <td><strong>{p.name}</strong>{p.note && <div className="small muted">{p.note}</div>}</td>
                  <td>{p.role}</td>
                  <td>{SITE_SHORT[p.home] || p.home}{p.fixedSite && <span className="badge" style={{ marginLeft: 6 }}>Fixed</span>}</td>
                  <td>{(p.canWork || []).map((s) => SITE_SHORT[s] || s).join(', ')}</td>
                  <td className="num">{p.phone || <span className="muted">Not added</span>}</td>
                  <td>{p.active === false ? <span className="badge">Left</span> : <span className="badge teal">Active</span>}</td>
                  <td style={{ textAlign: 'right' }}><button className="sm" onClick={() => setEdit({ ...BLANK, ...p })}>Edit</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
      {edit && (
        <Modal title={edit.id ? 'Edit ' + edit.name : 'Add a person'} onClose={() => setEdit(null)}>
          <label className="field">Name<input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></label>
          <label className="field">Role<input value={edit.role} onChange={(e) => setEdit({ ...edit, role: e.target.value })} /></label>
          <label className="field">{t('home')}<select value={edit.home} onChange={(e) => setEdit({ ...edit, home: e.target.value, canWork: [...new Set([...(edit.canWork || []), e.target.value])] })}>
            {siteList.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
          <fieldset className="stack" style={{ border: 0, padding: 0, margin: 0 }}>
            <legend className="small" style={{ fontWeight: 500, marginBottom: 6 }}>Can work at</legend>
            {siteList.map((s) => (
              <label key={s.id} className="check"><input type="checkbox" checked={(edit.canWork || []).includes(s.id)}
                onChange={(e) => setEdit({ ...edit, canWork: e.target.checked ? [...(edit.canWork || []), s.id] : (edit.canWork || []).filter((x) => x !== s.id) })} />{s.name}</label>
            ))}
          </fieldset>
          <label className="check"><input type="checkbox" checked={!!edit.fixedSite} onChange={(e) => setEdit({ ...edit, fixedSite: e.target.checked })} />Never move to another site</label>
          <label className="field">{t('phone')}<input inputMode="tel" placeholder="98470 12345" value={edit.phone} onChange={(e) => setEdit({ ...edit, phone: e.target.value })} /></label>
          <label className="field">Note<input value={edit.note || ''} onChange={(e) => setEdit({ ...edit, note: e.target.value })} /></label>
          <label className="check"><input type="checkbox" checked={edit.active !== false} onChange={(e) => setEdit({ ...edit, active: e.target.checked })} />Still working at AADYA (untick if they've resigned)</label>
          <div className="row" style={{ justifyContent: 'flex-end' }}><button onClick={() => setEdit(null)}>{t('cancel')}</button><button className="primary" disabled={busy || !edit.name} onClick={save}>{t('save')}</button></div>
        </Modal>
      )}
    </>
  )
}
