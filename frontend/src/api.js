// Thin fetch wrapper. Session is an HttpOnly cookie, so nothing is stored in JS.
export async function api(path, { method = 'GET', body, query } = {}) {
  let url = '/api' + path
  if (query) url += '?' + new URLSearchParams(Object.entries(query).filter(([, v]) => v != null && v !== ''))
  const res = await fetch(url, {
    method,
    credentials: 'same-origin',
    headers: body !== undefined ? { 'content-type': 'application/json' } : {},
    body: body !== undefined ? JSON.stringify(body) : undefined
  })
  let data = {}
  try { data = await res.json() } catch { /* empty */ }
  if (res.status === 401 && !path.startsWith('/editor') && !path.startsWith('/auth') && path !== '/me') {
    window.dispatchEvent(new Event('aadya:signed-out'))
  }
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`)
  return data
}

// Upload straight to S3 with a presigned URL, reporting progress.
export function putFile(url, file, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('PUT', url)
    xhr.setRequestHeader('Content-Type', file.type || 'video/mp4')
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress && onProgress(Math.round((e.loaded / e.total) * 100))
    xhr.onload = () => (xhr.status < 300 ? resolve() : reject(new Error('Upload failed')))
    xhr.onerror = () => reject(new Error('Upload failed. Check your connection and try again.'))
    xhr.send(file)
  })
}

export const SITE_SHORT = { TS: 'Temple St', PN: 'Ponnurunni', WH: 'Warehouse' }
export const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

export function istDate(d = new Date()) {
  return new Date(d.toLocaleString('en-US', { timeZone: 'Asia/Kolkata' }))
}
export function isoDate(d) {
  const z = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())}`
}
export function addDays(iso, n) {
  const d = new Date(iso + 'T00:00:00')
  d.setDate(d.getDate() + n)
  return isoDate(d)
}
export function mondayOf(iso) {
  const d = new Date(iso + 'T00:00:00')
  const wd = (d.getDay() + 6) % 7
  d.setDate(d.getDate() - wd)
  return isoDate(d)
}
export function fmtDay(iso) {
  return new Date(iso + 'T00:00:00').toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' })
}
export function fmtTime(isoStr) {
  if (!isoStr) return ''
  return new Date(isoStr).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })
}
export const inr = (n) => '₹' + Math.round(n || 0).toLocaleString('en-IN')
