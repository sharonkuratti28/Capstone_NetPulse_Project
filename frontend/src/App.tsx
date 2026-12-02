import { useEffect, useState } from 'react'
import { Activity, CircleAlert, CircleCheck, Layers3, Network, RefreshCw, Server } from 'lucide-react'
import './App.css'

type Device = {
  device_id: string
  name: string
  device_type: string
  ip_address: string
  status: 'online' | 'offline'
}

type LoadState =
  | { kind: 'loading' }
  | { kind: 'error' }
  | { kind: 'success'; devices: Device[] }

function isDevice(value: unknown): value is Device {
  if (typeof value !== 'object' || value === null) return false
  const device = value as Record<string, unknown>
  return typeof device.device_id === 'string'
    && typeof device.name === 'string'
    && typeof device.device_type === 'string'
    && typeof device.ip_address === 'string'
    && (device.status === 'online' || device.status === 'offline')
}

function App() {
  const [state, setState] = useState<LoadState>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()

    async function loadDevices() {
      try {
        const response = await fetch('/api/devices', { signal: controller.signal })
        if (!response.ok) throw new Error('Device request failed')
        const data: unknown = await response.json()
        if (!Array.isArray(data) || !data.every(isDevice)) throw new Error('Invalid device response')
        setState({ kind: 'success', devices: data })
      } catch {
        if (!controller.signal.aborted) setState({ kind: 'error' })
      }
    }

    void loadDevices()
    return () => controller.abort()
  }, [attempt])

  const devices = state.kind === 'success' ? state.devices : []
  const online = devices.filter((device) => device.status === 'online').length
  const offline = devices.filter((device) => device.status === 'offline').length
  const count = (value: number) => state.kind === 'success' ? value : '--'

  function retry() {
    setState({ kind: 'loading' })
    setAttempt((previous) => previous + 1)
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand"><span className="brand-icon"><Activity size={20} aria-hidden="true" /></span><span>NetPulse</span></div>
        <div className="topbar-label">DEVICE OPERATIONS</div>
      </header>

      <main className="workspace">
        <div className="page-heading">
          <div>
            <p className="eyebrow">NETWORK / OVERVIEW</p>
            <h1>Device dashboard</h1>
          </div>
          <div className="heading-mark" aria-hidden="true"><Network size={20} /> <span>INVENTORY</span></div>
        </div>

        <section className="overview" aria-label="Device overview">
          <article className="metric">
            <div className="metric-top"><span>Total Devices</span><span className="metric-icon total"><Layers3 size={18} aria-hidden="true" /></span></div>
            <strong>{count(devices.length)}</strong><span className="metric-caption">Devices in inventory</span>
          </article>
          <article className="metric">
            <div className="metric-top"><span>Online Devices</span><span className="metric-icon online"><CircleCheck size={18} aria-hidden="true" /></span></div>
            <strong>{count(online)}</strong><span className="metric-caption">Currently online</span>
          </article>
          <article className="metric">
            <div className="metric-top"><span>Offline Devices</span><span className="metric-icon offline"><CircleAlert size={18} aria-hidden="true" /></span></div>
            <strong>{count(offline)}</strong><span className="metric-caption">Currently offline</span>
          </article>
        </section>

        <section className="inventory" aria-labelledby="inventory-title">
          <div className="section-heading">
            <div><p className="eyebrow">ALL DEVICES</p><h2 id="inventory-title">Device inventory</h2></div>
            {state.kind === 'success' && <span className="record-count">{devices.length} {devices.length === 1 ? 'device' : 'devices'}</span>}
          </div>
          {state.kind === 'loading' && <div className="state-message" role="status"><span className="spinner" /> Loading devices...</div>}
          {state.kind === 'error' && <div className="state-message error-message" role="alert"><CircleAlert size={20} aria-hidden="true" /><div><strong>Unable to load devices</strong><p>Check that the API is running, then try again.</p><button type="button" onClick={retry}><RefreshCw size={15} aria-hidden="true" /> Try again</button></div></div>}
          {state.kind === 'success' && devices.length === 0 && <div className="state-message empty-message" role="status"><Server size={22} aria-hidden="true" /><div><strong>No devices found</strong><p>Your inventory is empty.</p></div></div>}
          {state.kind === 'success' && devices.length > 0 && (
            <div className="table-scroll" role="region" aria-label="Device inventory table" tabIndex={0}>
              <table>
                <thead><tr><th scope="col">Device ID</th><th scope="col">Name</th><th scope="col">Type</th><th scope="col">IP address</th><th scope="col">Status</th></tr></thead>
                <tbody>{devices.map((device) => (
                  <tr key={device.device_id}>
                    <td className="device-id">{device.device_id}</td>
                    <td className="device-name">{device.name}</td>
                    <td className="device-type">{device.device_type}</td>
                    <td className="ip-address">{device.ip_address}</td>
                    <td><span className={`status ${device.status}`}><span aria-hidden="true" />{device.status}</span></td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          )}
        </section>
        <footer><span>NETPULSE</span><span>Network inventory overview</span></footer>
      </main>
    </div>
  )
}

export default App