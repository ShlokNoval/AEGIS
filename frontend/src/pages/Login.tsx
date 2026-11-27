import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ShieldAlert, Fingerprint, Activity, Terminal } from 'lucide-react'
import { api } from '@/services/api'
import aegisLogo from '@/assets/aegis_logo.png'

export function Login() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const navigate = useNavigate()

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    setError(null)

    try {
      await api.login(email, password)
      navigate('/app')
    } catch (err: any) {
      setError(err?.message || 'Unable to authenticate with AEGIS backend.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="aegis-auth-page">
      <div className="aegis-noise" />
      <div className="aegis-auth-left">
        <div className="aegis-auth-left-content">
          <Link to="/" className="flex items-center gap-3 mb-12">
            <img src={aegisLogo} alt="AEGIS" className="h-10 w-10 object-contain" />
            <div className="flex flex-col leading-none">
              <span className="aegis-brand">AEGIS</span>
              <span className="aegis-brand-sub">INTELLIGENCE OS</span>
            </div>
          </Link>

          <h2 className="aegis-auth-tagline">Secure Uplink<br /><span className="aegis-gold-text">Required.</span></h2>
          <p className="aegis-auth-tagline-sub">
            Authenticate to access live intelligence feeds, deploy autonomous agent swarms, and run adversarial claim validation.
          </p>

          <div className="aegis-auth-features">
            <div className="aegis-auth-feature-item">
              <ShieldAlert className="w-5 h-5 text-primary" />
              <span>Persistent Intelligence Briefings</span>
            </div>
            <div className="aegis-auth-feature-item">
              <Fingerprint className="w-5 h-5 text-primary" />
              <span>Salted Token Authentication</span>
            </div>
            <div className="aegis-auth-feature-item">
              <Activity className="w-5 h-5 text-primary" />
              <span>Live Threat Log Monitoring</span>
            </div>
            <div className="aegis-auth-feature-item">
              <Terminal className="w-5 h-5 text-primary" />
              <span>Direct Knowledge Graph Access</span>
            </div>
          </div>
        </div>
      </div>

      <div className="aegis-auth-right">
        <div className="aegis-auth-form-wrap">
          <div className="aegis-auth-form-header">
            <h1>Agent Login</h1>
            <p>Enter your registered credentials to establish uplink.</p>
          </div>

          <form onSubmit={handleLogin} className="aegis-auth-form" id="login-form">
            {error && (
              <div className="aegis-auth-error">
                {error}
              </div>
            )}

            <div className="aegis-field">
              <label htmlFor="email">Operative Email</label>
              <input
                id="email"
                type="email"
                placeholder="operative@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                autoComplete="email"
                className="aegis-input"
              />
            </div>

            <div className="aegis-field">
              <label htmlFor="password">Passcode</label>
              <input
                id="password"
                type="password"
                placeholder="••••••••"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                autoComplete="current-password"
                className="aegis-input"
              />
            </div>

            <button type="submit" id="login-submit-btn" disabled={loading} className="aegis-submit-btn">
              {loading ? 'Authenticating...' : 'Establish Uplink'}
            </button>

            <p className="aegis-auth-switch mt-6">
              Need operative clearance?{' '}
              <Link to="/signup" className="aegis-auth-switch-link">
                Request Access
              </Link>
            </p>
          </form>
        </div>
      </div>
    </div>
  )
}
