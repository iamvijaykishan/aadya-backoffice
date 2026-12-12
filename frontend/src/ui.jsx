import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { api } from './api.js'

const ToastCtx = createContext(() => {})

export function ToastProvider({ children }) {
  const [msg, setMsg] = useState(null)
  const show = useCallback((text, err = false) => {
    setMsg({ text, err })
    setTimeout(() => setMsg(null), err ? 6000 : 3000)
  }, [])
  return (
    <ToastCtx.Provider value={show}>
      {children}
      {msg && <div role="status" className={'toast' + (msg.err ? ' err' : '')}>{msg.text}</div>}
    </ToastCtx.Provider>
  )
}
export const useToast = () => useContext(ToastCtx)

// Load data from the API with loading/error state and a reload function.
export function useApi(path, deps = []) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)
  const load = useCallback(async () => {
    if (!path) return
    setLoading(true)
    try { setData(await api(path)); setError(null) } catch (e) { setError(e.message) }
    setLoading(false)
  }, [path])
  useEffect(() => { load() }, [load, ...deps]) // eslint-disable-line react-hooks/exhaustive-deps
  return { data, setData, error, loading, reload: load }
}

// Run an action with a busy flag and toast on success/failure.
export function useAction() {
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  const run = async (fn, okText) => {
    setBusy(true)
    try { const r = await fn(); if (okText) toast(okText); return r } catch (e) { toast(e.message, true); return undefined } finally { setBusy(false) }
  }
  return [run, busy]
}

export function Tabs({ items }) {
  return (
    <nav className="tabs" aria-label="Sections">
      {items.map(([to, label]) => <NavLink key={to} to={to} end>{label}</NavLink>)}
    </nav>
  )
}

export function Loading({ error }) {
  if (error) return <div className="note danger">{error}</div>
  return <div className="muted" aria-busy="true">Loading…</div>
}

export function Modal({ title, onClose, children, width = 520 }) {
  useEffect(() => {
    const k = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [onClose])
  return (
    <div role="dialog" aria-modal="true" aria-label={title} onClick={onClose}
      style={{ position: 'fixed', inset: 0, background: 'rgba(7,7,7,0.35)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 40, padding: 16 }}>
      <div className="card" onClick={(e) => e.stopPropagation()} style={{ width, maxWidth: '100%', maxHeight: '90vh', overflow: 'auto' }}>
        <div className="row between"><h2>{title}</h2><button className="ghost sm" onClick={onClose} aria-label="Close">✕</button></div>
        {children}
      </div>
    </div>
  )
}
