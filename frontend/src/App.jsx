import { useEffect, useState } from 'react'
import { Activity, CircleAlert, CircleCheck, Layers3, LogOut, Network, Plus, RefreshCw, Search, Server, X } from 'lucide-react'
import { useAuth } from './authContext'
import LoginPage from './LoginPage'
import { DeviceApiError, fetchDeviceAnalytics, fetchDevices, registerDevice, updateDeviceStatus } from './deviceApi'
import './App.css'

const emptyForm = { name: '', device_type: 'router', ip_address: '' }
const emptyFilters = { search: '', status: '', device_type: '' }
const deviceTypes = ['router', 'switch', 'server']
const ipv4Pattern = /^(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)$/

function isDevice(value) {
  if (typeof value !== 'object' || value === null) return false
  const device = value
  return typeof device.device_id === 'string'
    && typeof device.name === 'string'
    && typeof device.device_type === 'string'
    && typeof device.ip_address === 'string'
    && (device.status === 'online' || device.status === 'offline')
}

function Dashboard({ user, onLogout }) {
  const [state, setState] = useState({ kind: 'loading' })
  const [summaryState, setSummaryState] = useState({ kind: 'loading' })
  const [analyticsState, setAnalyticsState] = useState({ kind: 'loading' })
  const [filters, setFilters] = useState(emptyFilters)
  const [attempt, setAttempt] = useState(0)
  const [formOpen, setFormOpen] = useState(false)
  const [form, setForm] = useState(emptyForm)
  const [submitting, setSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState('')
  const [invalidFields, setInvalidFields] = useState([])
  const [successMessage, setSuccessMessage] = useState('')
  const [permissionError, setPermissionError] = useState('')
  const [updatingDeviceId, setUpdatingDeviceId] = useState('')

  useEffect(() => {
    const controller = new AbortController()

    async function loadDevices() {
      setState({ kind: 'loading' })
      try {
        const data = await fetchDevices({
          search: filters.search.trim(),
          status: filters.status,
          device_type: filters.device_type,
        }, { signal: controller.signal })
        if (!Array.isArray(data) || !data.every(isDevice)) throw new Error('Invalid device response')
        setState({ kind: 'success', devices: data })
      } catch {
        if (!controller.signal.aborted) setState({ kind: 'error' })
      }
    }

    void loadDevices()
    return () => controller.abort()
  }, [attempt, filters.search, filters.status, filters.device_type])

  useEffect(() => {
    const controller = new AbortController()

    async function loadSummaryDevices() {
      setSummaryState({ kind: 'loading' })
      try {
        const data = await fetchDevices({}, { signal: controller.signal })
        if (!Array.isArray(data) || !data.every(isDevice)) throw new Error('Invalid device response')
        setSummaryState({ kind: 'success', devices: data })
      } catch {
        if (!controller.signal.aborted) setSummaryState({ kind: 'error' })
      }
    }

    void loadSummaryDevices()
    return () => controller.abort()
  }, [attempt])

  useEffect(() => {
    const controller = new AbortController()

    async function loadAnalytics() {
      setAnalyticsState({ kind: 'loading' })
      try {
        const data = await fetchDeviceAnalytics({ signal: controller.signal })
        setAnalyticsState({ kind: 'success', data })
      } catch {
        if (!controller.signal.aborted) setAnalyticsState({ kind: 'error' })
      }
    }

    void loadAnalytics()
    return () => controller.abort()
  }, [attempt])

  useEffect(() => {
    if (!formOpen) return undefined

    function closeOnEscape(event) {
      if (event.key === 'Escape' && !submitting) setFormOpen(false)
    }

    document.addEventListener('keydown', closeOnEscape)
    return () => document.removeEventListener('keydown', closeOnEscape)
  }, [formOpen, submitting])

  const devices = state.kind === 'success' ? state.devices : []
  const summaryDevices = summaryState.kind === 'success' ? summaryState.devices : []
  const analytics = analyticsState.kind === 'success' ? analyticsState.data : null
  const online = summaryDevices.filter((device) => device.status === 'online').length
  const offline = summaryDevices.filter((device) => device.status === 'offline').length
  const count = (value) => summaryState.kind === 'success' ? value : '--'
  const filtersActive = Boolean(filters.search.trim() || filters.status || filters.device_type)
  const deviceTypeRows = deviceTypes.map((deviceType) => {
    const typeDevices = summaryDevices.filter((device) => device.device_type === deviceType)
    const onlineCount = typeDevices.filter((device) => device.status === 'online').length
    const offlineCount = typeDevices.filter((device) => device.status === 'offline').length
    const group = analytics?.counts_by_device_type.find((item) => item.value === deviceType)
    return { deviceType, onlineCount, offlineCount, total: group?.count ?? 0 }
  })
  const maxDeviceTypeCount = Math.max(1, ...deviceTypeRows.map((row) => row.total))

  function retry() {
    setState({ kind: 'loading' })
    setSummaryState({ kind: 'loading' })
    setAnalyticsState({ kind: 'loading' })
    setAttempt((previous) => previous + 1)
  }

  function openForm() {
    setForm(emptyForm)
    setSubmitError('')
    setInvalidFields([])
    setSuccessMessage('')
    setFormOpen(true)
  }

  function closeForm() {
    if (!submitting) setFormOpen(false)
  }

  async function submitRegistration(event) {
    event.preventDefault()
    const name = form.name.trim()
    const ipAddress = form.ip_address.trim()

    setInvalidFields([])
    if (!name || name.length > 100) {
      setInvalidFields(['name'])
      setSubmitError('Enter a device name between 1 and 100 characters.')
      return
    }
    if (!ipv4Pattern.test(ipAddress)) {
      setInvalidFields(['ip_address'])
      setSubmitError('Enter a valid IPv4 address, such as 192.0.2.1.')
      return
    }

    setSubmitting(true)
    setSubmitError('')
    try {
      await registerDevice({
        name,
        device_type: form.device_type,
        ip_address: ipAddress,
      })
      setFormOpen(false)
      setForm(emptyForm)
      setSuccessMessage(`${name} registered successfully.`)
      setState({ kind: 'loading' })
      setSummaryState({ kind: 'loading' })
      setAnalyticsState({ kind: 'loading' })
      setAttempt((previous) => previous + 1)
    } catch (error) {
      if (error instanceof DeviceApiError && error.status === 422) {
        setInvalidFields(['name', 'device_type', 'ip_address'])
        setSubmitError('The server rejected these details. Check the name, device type, and IPv4 address.')
      } else if (error instanceof DeviceApiError && error.status === 409) {
        setSubmitError('The server reports that this device already exists.')
      } else if (error instanceof DeviceApiError && error.status === 403) {
        setSubmitError('Your account does not have permission to register devices.')
      } else if (error instanceof DeviceApiError) {
        setInvalidFields([])
        setSubmitError(error.message || 'Device registration failed. Try again.')
      } else {
        setInvalidFields([])
        setSubmitError('Unable to reach the NetPulse API. Check the connection and try again.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  async function changeDeviceStatus(device) {
    setPermissionError('')
    setUpdatingDeviceId(device.device_id)
    const nextStatus = device.status === 'online' ? 'offline' : 'online'
    try {
      await updateDeviceStatus(device.device_id, nextStatus)
      setSuccessMessage(`${device.name} marked ${nextStatus}.`)
      retry()
    } catch (error) {
      if (error instanceof DeviceApiError && error.status === 403) {
        setPermissionError('Your account does not have permission to change device status.')
      } else if (!(error instanceof DeviceApiError && error.status === 401)) {
        setPermissionError('Unable to update device status. Try again.')
      }
    } finally {
      setUpdatingDeviceId('')
    }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand"><span className="brand-icon"><Activity size={20} aria-hidden="true" /></span><span>NetPulse</span></div>
        <div className="topbar-session">
          <div className="session-identity"><span>{user.username}</span><span className={`role-badge role-${user.role}`}>{user.role}</span></div>
          <button type="button" className="logout-button" onClick={onLogout}><LogOut size={15} aria-hidden="true" /> Sign out</button>
        </div>
      </header>

      <main className="workspace">
        <div className="page-heading">
          <div>
            <p className="eyebrow">NETWORK / OVERVIEW</p>
            <h1>Device dashboard</h1>
          </div>
          <div className="heading-actions">
            <div className="heading-mark" aria-hidden="true"><Network size={20} /> <span>INVENTORY</span></div>
            {user.role === 'admin' && (
              <button type="button" className="add-device-button" onClick={openForm}>
                <Plus size={17} aria-hidden="true" /> Add Device
              </button>
            )}
          </div>
        </div>

        {successMessage && (
          <div className="success-notice" role="status" aria-live="polite">
            <CircleCheck size={18} aria-hidden="true" />
            <span>{successMessage}</span>
            <button type="button" aria-label="Dismiss success message" onClick={() => setSuccessMessage('')}>
              <X size={16} aria-hidden="true" />
            </button>
          </div>
        )}
        {permissionError && <div className="permission-notice" role="alert">{permissionError}</div>}

        <section className="overview" aria-label="Device overview">
          <article className="metric">
            <div className="metric-top"><span>Total Devices</span><span className="metric-icon total"><Layers3 size={18} aria-hidden="true" /></span></div>
            <strong>{count(summaryDevices.length)}</strong><span className="metric-caption">Devices in inventory</span>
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

        <section className="analytics-layout" aria-label="Device and alert analytics">
          <article className="analytics-panel device-analytics" aria-labelledby="device-analytics-title">
            <div className="analytics-heading">
              <div><p className="eyebrow">INVENTORY HEALTH</p><h2 id="device-analytics-title">Device Analytics</h2></div>
            </div>
            {(summaryState.kind === 'loading' || analyticsState.kind === 'loading') && (
              <div className="analytics-state" role="status"><span className="spinner" /> Loading device analytics...</div>
            )}
            {(summaryState.kind === 'error' || analyticsState.kind === 'error') && (
              <div className="analytics-state analytics-error" role="alert">
                <CircleAlert size={18} aria-hidden="true" />
                <div><strong>Unable to load device analytics</strong><p>Check that the API is running, then retry.</p><button type="button" onClick={retry}>Retry analytics</button></div>
              </div>
            )}
            {summaryState.kind === 'success' && analyticsState.kind === 'success' && summaryDevices.length === 0 && (
              <div className="analytics-empty" role="status">No devices to analyze yet.</div>
            )}
            {summaryState.kind === 'success' && analyticsState.kind === 'success' && summaryDevices.length > 0 && (
              <>
                <div className="analytics-legend" aria-label="Bar legend">
                  <span><i className="legend-online" />Online</span>
                  <span><i className="legend-offline" />Offline</span>
                </div>
                <div className="device-chart">
                  {deviceTypeRows.map(({ deviceType, onlineCount, offlineCount, total }) => (
                    <div className="device-chart-row" key={deviceType}>
                      <span className="chart-type">{deviceType}</span>
                      <div
                        className="stacked-bar"
                        role="img"
                        aria-label={`${deviceType}: ${onlineCount} online, ${offlineCount} offline`}
                      >
                        <span className="bar-online" style={{ width: `${onlineCount / maxDeviceTypeCount * 100}%` }} />
                        <span className="bar-offline" style={{ width: `${offlineCount / maxDeviceTypeCount * 100}%` }} />
                      </div>
                      <span className="chart-total">{total}</span>
                    </div>
                  ))}
                </div>
                <div className="chart-axis"><span>0</span><span>{maxDeviceTypeCount}</span></div>
              </>
            )}
          </article>

          <article className="analytics-panel alert-analytics" aria-labelledby="alert-analytics-title">
            <div className="analytics-heading">
              <div><p className="eyebrow">EVENTS</p><h2 id="alert-analytics-title">Alert Analytics</h2></div>
            </div>
            {analyticsState.kind === 'loading' && (
              <div className="analytics-state" role="status"><span className="spinner" /> Loading alert analytics...</div>
            )}
            {analyticsState.kind === 'error' && (
              <div className="analytics-state analytics-error" role="alert">
                <CircleAlert size={18} aria-hidden="true" />
                <div><strong>Unable to load alert analytics</strong><p>Check that the API is running, then retry.</p><button type="button" onClick={retry}>Retry analytics</button></div>
              </div>
            )}
            {analyticsState.kind === 'success' && (
              <>
                <div className="alert-totals">
                  <div><span>Total alerts</span><strong>{analytics.total_alerts}</strong></div>
                  <div><span>Devices with repeated alerts</span><strong>{analytics.repeated_alert_devices.length}</strong></div>
                </div>
                <div className="alert-detail-grid">
                  <section className="alert-list-section" aria-labelledby="repeated-alerts-title">
                    <h3 id="repeated-alerts-title">Repeated-alert devices</h3>
                    {analytics.repeated_alert_devices.length === 0 ? (
                      <p className="analytics-empty">No repeated alerts.</p>
                    ) : (
                      <div className="analytics-table-wrap">
                        <table className="analytics-table">
                          <thead><tr><th scope="col">Device</th><th scope="col">Alerts</th></tr></thead>
                          <tbody>{analytics.repeated_alert_devices.map((device) => (
                            <tr key={device.device_id}>
                              <td>{device.device_name}</td>
                              <td>{device.alert_count}</td>
                            </tr>
                          ))}</tbody>
                        </table>
                      </div>
                    )}
                  </section>
                  <section className="alert-list-section" aria-labelledby="latest-alerts-title">
                    <h3 id="latest-alerts-title">Latest alerts</h3>
                    {analytics.latest_alerts.length === 0 ? (
                      <p className="analytics-empty">No alerts yet.</p>
                    ) : (
                      <div className="latest-alert-list">
                        {analytics.latest_alerts.map((alert) => (
                          <article className="latest-alert" key={alert.alert_id}>
                            <div><strong>{alert.device_name}</strong><time dateTime={alert.timestamp}>{new Date(alert.timestamp).toLocaleString()}</time></div>
                            <p>{alert.message}</p>
                          </article>
                        ))}
                      </div>
                    )}
                  </section>
                </div>
              </>
            )}
          </article>
        </section>

        <section className="inventory" aria-labelledby="inventory-title">
          <div className="section-heading">
            <div><p className="eyebrow">ALL DEVICES</p><h2 id="inventory-title">Device inventory</h2></div>
            {state.kind === 'success' && <span className="record-count">{devices.length} {devices.length === 1 ? 'device' : 'devices'}</span>}
          </div>
          <div className="inventory-controls">
            <label className="search-control" htmlFor="device-search">
              <span>Search devices</span>
              <div className="search-input-wrap">
                <Search size={17} aria-hidden="true" />
                <input
                  id="device-search"
                  type="search"
                  value={filters.search}
                  onChange={(event) => setFilters((current) => ({ ...current, search: event.target.value }))}
                  placeholder="Name or IP address"
                />
              </div>
            </label>
            <label className="filter-control" htmlFor="device-status-filter">
              <span>Status</span>
              <select
                id="device-status-filter"
                value={filters.status}
                onChange={(event) => setFilters((current) => ({ ...current, status: event.target.value }))}
              >
                <option value="">All statuses</option>
                <option value="online">Online</option>
                <option value="offline">Offline</option>
              </select>
            </label>
            <label className="filter-control" htmlFor="device-type-filter">
              <span>Device type</span>
              <select
                id="device-type-filter"
                value={filters.device_type}
                onChange={(event) => setFilters((current) => ({ ...current, device_type: event.target.value }))}
              >
                <option value="">All types</option>
                <option value="router">Router</option>
                <option value="switch">Switch</option>
                <option value="server">Server</option>
              </select>
            </label>
            <button
              type="button"
              className="clear-filters"
              onClick={() => setFilters(emptyFilters)}
              disabled={!filtersActive}
            >
              Clear filters
            </button>
          </div>
          {state.kind === 'loading' && <div className="state-message" role="status"><span className="spinner" /> Loading devices...</div>}
          {state.kind === 'error' && <div className="state-message error-message" role="alert"><CircleAlert size={20} aria-hidden="true" /><div><strong>Unable to load devices</strong><p>Check that the API is running, then try again.</p><button type="button" onClick={retry}><RefreshCw size={15} aria-hidden="true" /> Try again</button></div></div>}
          {state.kind === 'success' && devices.length === 0 && <div className="state-message empty-message" role="status"><Server size={22} aria-hidden="true" /><div><strong>{filtersActive ? 'No matching devices' : 'No devices found'}</strong><p>{filtersActive ? 'Try adjusting or clearing your search and filters.' : 'Your inventory is empty.'}</p></div></div>}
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
                    <td>
                      <div className="status-cell">
                        <span className={`status ${device.status}`}><span aria-hidden="true" />{device.status}</span>
                        {user.role === 'admin' && (
                          <button
                            type="button"
                            className="status-action"
                            onClick={() => changeDeviceStatus(device)}
                            disabled={updatingDeviceId === device.device_id}
                            aria-label={`Set ${device.name} ${device.status === 'online' ? 'offline' : 'online'}`}
                          >
                            {updatingDeviceId === device.device_id ? 'Updating…' : `Set ${device.status === 'online' ? 'offline' : 'online'}`}
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          )}
        </section>
        <footer><span>NETPULSE</span><span>Network inventory overview</span></footer>
      </main>

      {formOpen && (
        <div
          className="dialog-backdrop"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) closeForm()
          }}
        >
          <section className="registration-dialog" role="dialog" aria-modal="true" aria-labelledby="registration-title">
            <div className="dialog-heading">
              <div><p className="eyebrow">DEVICE INVENTORY</p><h2 id="registration-title">Add Device</h2></div>
              <button type="button" className="icon-button" aria-label="Close registration form" onClick={closeForm} disabled={submitting}>
                <X size={19} aria-hidden="true" />
              </button>
            </div>
            <form className="registration-form" onSubmit={submitRegistration} noValidate>
              <label htmlFor="device-name">Device name</label>
              <input
                id="device-name"
                name="name"
                value={form.name}
                onChange={(event) => {
                  setForm({ ...form, name: event.target.value })
                  setSubmitError('')
                  setInvalidFields([])
                }}
                placeholder="e.g. core-router"
                maxLength={100}
                autoComplete="off"
                autoFocus
                required
                aria-invalid={invalidFields.includes('name')}
              />

              <label htmlFor="device-type">Device type</label>
              <select
                id="device-type"
                name="device_type"
                value={form.device_type}
                onChange={(event) => {
                  setForm({ ...form, device_type: event.target.value })
                  setSubmitError('')
                  setInvalidFields([])
                }}
                aria-invalid={invalidFields.includes('device_type')}
              >
                <option value="router">Router</option>
                <option value="switch">Switch</option>
                <option value="server">Server</option>
              </select>

              <label htmlFor="device-ip">IPv4 address</label>
              <input
                id="device-ip"
                name="ip_address"
                value={form.ip_address}
                onChange={(event) => {
                  setForm({ ...form, ip_address: event.target.value })
                  setSubmitError('')
                  setInvalidFields([])
                }}
                placeholder="192.0.2.1"
                inputMode="decimal"
                autoComplete="off"
                required
                aria-invalid={invalidFields.includes('ip_address')}
              />

              {submitError && <p className="form-error" role="alert"><CircleAlert size={16} aria-hidden="true" />{submitError}</p>}
              <div className="form-actions">
                <button type="button" className="cancel-button" onClick={closeForm} disabled={submitting}>Cancel</button>
                <button type="submit" className="submit-button" disabled={submitting}>
                  {submitting ? <><span className="spinner" aria-hidden="true" /> Registering...</> : 'Register device'}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  )
}

function App() {
  const { user, signIn, signOut } = useAuth()
  return user
    ? <Dashboard user={user} onLogout={signOut} />
    : <LoginPage onLogin={signIn} />
}

export default App