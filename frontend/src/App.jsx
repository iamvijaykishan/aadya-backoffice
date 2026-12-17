import { useEffect, useRef, useState } from 'react'
import { Navigate, NavLink, Route, Routes, useLocation } from 'react-router-dom'
import { api } from './api.js'
import { LANGS, useT } from './i18n.jsx'
import { ToastProvider } from './ui.jsx'
import RosterWeek from './pages/RosterWeek.jsx'
import Leave from './pages/Leave.jsx'
import StoreCalendar from './pages/StoreCalendar.jsx'
import Staff from './pages/Staff.jsx'
import Rules from './pages/Rules.jsx'
import Pipeline from './pages/Pipeline.jsx'
import SocialCalendar from './pages/SocialCalendar.jsx'
import Compose from './pages/Compose.jsx'
import Queue from './pages/Queue.jsx'
import Library from './pages/Library.jsx'
import SocialSettings from './pages/SocialSettings.jsx'
import Editor from './pages/Editor.jsx'
import IntlShipping from './pages/IntlShipping.jsx'
import Visibility, { VisAnswers, VisAudit, VisFixes, VisSetup } from './pages/Visibility.jsx'

function Login({ cfg, onIn }) {
  const { t } = useT()
  const ref = useRef(null)
  const [err, setErr] = useState('')
  useEffect(() => {
    if (!cfg.googleClientId) return
    let tries = 0
    const init = () => {
      if (!window.google?.accounts?.id) { if (tries++ < 50) setTimeout(init, 100); return }
      window.google.accounts.id.initialize({
        client_id: cfg.googleClientId,
        callback: async (r) => {
          try { const d = await api('/auth/google', { method: 'POST', body: { credential: r.credential } }); onIn(d.user) } catch (e) { setErr(e.message) }
        }
      })
      window.google.accounts.id.renderButton(ref.current, { theme: 'outline', size: 'large', text: 'signin_with', shape: 'pill' })
    }
    init()
  }, [cfg.googleClientId, onIn])
  return (
    <div className="login">
      <div className="box">
        <img src={cfg.logoUrl || '/brand/logo.png'} alt={cfg.appName || 'AADYA'} />
        <h1 style={{ fontSize: 20 }}>{t('signInTitle')}</h1>
        <p className="muted" style={{ margin: 0 }}>{t('signInHint')}</p>
        {cfg.googleClientId ? <div ref={ref} /> : <div className="note warn">Google sign-in isn't set up yet. Finish the Google Cloud step, then reload.</div>}
        {err && <div className="note danger">{err}</div>}
      </div>
    </div>
  )
}

function Shell({ cfg, user, onOut, children }) {
  const { t, lang, setLang } = useT()
  const loc = useLocation()
  const inRoster = loc.pathname.startsWith('/roster')
  const inSocial = loc.pathname.startsWith('/social')
  const inVis = loc.pathname.startsWith('/visibility')
  const inShip = loc.pathname.startsWith('/intl-shipping')
  return (
    <div className="shell">
      <aside className="side" aria-label="Main menu">
        <div className="logo"><img src={cfg.logoUrl || '/brand/logo.png'} alt={cfg.appName || 'AADYA'} /></div>
        <NavLink className={'nav' + (inRoster ? ' active' : '')} to="/roster">{t('roster')}</NavLink>
        <NavLink className={'nav' + (inSocial ? ' active' : '')} to="/social">{t('social')}</NavLink>
        <NavLink className={'nav' + (inVis ? ' active' : '')} to="/visibility">{t('visibility')}</NavLink>
        <NavLink className={'nav' + (inShip ? ' active' : '')} to="/intl-shipping">{t('intlShip')}</NavLink>
        <div className="bottom">
          <div className="langs" role="group" aria-label="Language">
            {LANGS.map(([k, label]) => <button key={k} className={lang === k ? 'on' : ''} onClick={() => setLang(k)}>{label}</button>)}
          </div>
          <div className="small muted" style={{ wordBreak: 'break-all' }}>{user.email}</div>
          <button className="sm" onClick={onOut}>{t('signOut')}</button>
        </div>
      </aside>
      <main className="page">{children}</main>
    </div>
  )
}

export default function App() {
  const loc = useLocation()
  const [cfg, setCfg] = useState(null)
  const [user, setUser] = useState(undefined)

  useEffect(() => {
    api('/public-config').then(setCfg).catch(() => setCfg({ appName: 'AADYA', logoUrl: '/brand/logo.png' }))
    api('/me').then((d) => setUser(d.user || null)).catch(() => setUser(null))
    const out = () => setUser(null)
    window.addEventListener('aadya:signed-out', out)
    return () => window.removeEventListener('aadya:signed-out', out)
  }, [])

  if (loc.pathname.startsWith('/editor/')) {
    return <ToastProvider><Routes><Route path="/editor/:token" element={<Editor />} /></Routes></ToastProvider>
  }
  if (!cfg || user === undefined) return <div className="login"><span className="muted">Loading…</span></div>
  if (!user) return <ToastProvider><Login cfg={cfg} onIn={setUser} /></ToastProvider>

  const signOut = async () => { await api('/auth/logout', { method: 'POST' }); window.google?.accounts?.id?.disableAutoSelect(); setUser(null) }

  return (
    <ToastProvider>
      <Shell cfg={cfg} user={user} onOut={signOut}>
        <Routes>
          <Route path="/" element={<Navigate to="/roster" replace />} />
          <Route path="/roster" element={<RosterWeek />} />
          <Route path="/roster/leave" element={<Leave />} />
          <Route path="/roster/calendar" element={<StoreCalendar />} />
          <Route path="/roster/staff" element={<Staff />} />
          <Route path="/roster/rules" element={<Rules />} />
          <Route path="/social" element={<Pipeline />} />
          <Route path="/social/calendar" element={<SocialCalendar />} />
          <Route path="/social/reel/:id" element={<Compose />} />
          <Route path="/social/queue" element={<Queue />} />
          <Route path="/social/library" element={<Library />} />
          <Route path="/social/settings" element={<SocialSettings />} />
          <Route path="/visibility" element={<Visibility />} />
          <Route path="/visibility/answers" element={<VisAnswers />} />
          <Route path="/visibility/fixes" element={<VisFixes />} />
          <Route path="/visibility/audit" element={<VisAudit />} />
          <Route path="/visibility/setup" element={<VisSetup />} />
          <Route path="/intl-shipping" element={<IntlShipping />} />
          <Route path="*" element={<Navigate to="/roster" replace />} />
        </Routes>
      </Shell>
    </ToastProvider>
  )
}
