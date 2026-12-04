import { useState } from 'react'
import { Activity, Eye, EyeOff, ShieldCheck } from 'lucide-react'
import './LoginPage.css'

function LoginPage({ onLogin }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [passwordVisible, setPasswordVisible] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    setSubmitting(true)
    setError('')
    try {
      await onLogin(username.trim(), password)
    } catch {
      setError('Sign-in failed. Check your username and password, then try again.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <main className="login-screen">
      <div className="login-frame">
        <header className="login-brand-row">
          <a className="login-brand" href="/" aria-label="NetPulse sign in">
            <span className="login-brand-mark"><Activity size={19} aria-hidden="true" /></span>
            <span>NetPulse</span>
          </a>
          <span className="login-secure-label"><ShieldCheck size={15} aria-hidden="true" /> SECURE ACCESS</span>
        </header>

        <section className="login-card" aria-labelledby="login-title">
          <div className="login-card-heading">
            <p className="login-eyebrow"><span /> NETWORK OPERATIONS</p>
            <h1 id="login-title">Welcome back</h1>
            <p>Sign in to your NetPulse workspace.</p>
          </div>

          <form className="login-form" onSubmit={submit}>
            <label htmlFor="login-username">Username</label>
            <input
              id="login-username"
              name="username"
              type="text"
              autoComplete="username"
              maxLength={80}
              required
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              disabled={submitting}
            />

            <label htmlFor="login-password">Password</label>
            <div className="login-password-wrap">
              <input
                id="login-password"
                name="password"
                type={passwordVisible ? 'text' : 'password'}
                autoComplete="current-password"
                maxLength={256}
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                disabled={submitting}
              />
              <button
                className="password-visibility"
                type="button"
                aria-label={passwordVisible ? 'Hide password' : 'Show password'}
                aria-pressed={passwordVisible}
                onClick={() => setPasswordVisible((visible) => !visible)}
                disabled={submitting}
              >
                {passwordVisible ? <EyeOff size={17} aria-hidden="true" /> : <Eye size={17} aria-hidden="true" />}
              </button>
            </div>

            {error && <p className="login-error" role="alert">{error}</p>}
            <button className="login-submit" type="submit" disabled={submitting || !username.trim() || !password}>
              {submitting ? <><span className="login-spinner" aria-hidden="true" /> Signing in</> : 'Sign in'}
            </button>
          </form>
        </section>

        <footer className="login-footer"><span>NETPULSE</span><span>Network device monitoring</span></footer>
      </div>
    </main>
  )
}

export default LoginPage