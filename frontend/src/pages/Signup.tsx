import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Eye, EyeOff } from 'lucide-react'
import { api } from '@/services/api'
import aegisLogo from '@/assets/aegis_logo.png'

export function Signup() {
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPass, setShowPass] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const navigate = useNavigate()

  const handleSignup = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    if (password.length < 6) {
      setError('Password must be at least 6 characters.')
      return
    }
    if (password !== confirmPassword) {
      setError('Passwords do not match.')
      return
    }
    setLoading(true)
    try {
      await api.register(email, password, fullName)
      navigate('/app')
    } catch (err: any) {
      setError(err?.message || 'Registration failed. Ensure the AEGIS backend server is running.')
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
          <h2 className="aegis-auth-tagline">Join the<br /><span className="aegis-gold-text">Intelligence Network.</span></h2>
          <p className="aegis-auth-tagline-sub">
            Register an operative profile to access the full AEGIS intelligence stack, including
            autonomous multi-agent briefings and adversarial claim validation.
          </p>
          <div className="aegis-auth-features">
            {[
              "Full access to all 5 specialized AI agents",
              "Persistent mission history & briefing archive",
              "Exportable intelligence dossiers in Markdown",
              "Real-time WebSocket agent monitoring",
            ].map(f => (
              <div key={f} className="aegis-auth-feature-item">
                <span className="aegis-auth-feature-dot" /><span>{f}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
      <div className="aegis-auth-right">
        <div className="aegis-auth-form-wrap">
          <div className="aegis-auth-form-header">
            <h1>Create Account</h1>
            <p>Register your operative credentials in the AEGIS database.</p>
          </div>
          <form onSubmit={handleSignup} className="aegis-auth-form" id="signup-form">
            {error && <div className="aegis-auth-error">{error}</div>}
            <div className="aegis-field">
              <label htmlFor="signup-name">Full Name</label>
              <input
                id="signup-name"
                type="text"
                placeholder="Operative Name"
                value={fullName}
                onChange={e => setFullName(e.target.value)}
                autoComplete="name"
                className="aegis-input"
              />
            </div>
            <div className="aegis-field">
              <label htmlFor="signup-email">Email Address</label>
              <input
                id="signup-email"
                type="email"
                placeholder="you@example.com"
                value={email}
                onChange={e => setEmail(e.target.value)}
                required
                autoComplete="email"
                className="aegis-input"
              />
            </div>
            <div className="aegis-field">
              <label htmlFor="signup-password">Password</label>
              <div className="aegis-input-wrap">
                <input
                  id="signup-password"
                  type={showPass ? 'text' : 'password'}
                  placeholder="Min. 6 characters"
                  value={password}
                  onChange={e => setPassword(e.target.value)}
                  required
                  minLength={6}
                  autoComplete="new-password"
                  className="aegis-input"
                />
                <button type="button" onClick={() => setShowPass(p => !p)} className="aegis-input-eye" tabIndex={-1}>
                  {showPass ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>
            <div className="aegis-field">
              <label htmlFor="signup-confirm">Confirm Password</label>
              <input
                id="signup-confirm"
                type={showPass ? 'text' : 'password'}
                placeholder="Repeat password"
                value={confirmPassword}
                onChange={e => setConfirmPassword(e.target.value)}
                required
                minLength={6}
                autoComplete="new-password"
                className="aegis-input"
              />
            </div>
            <button type="submit" id="signup-submit-btn" disabled={loading} className="aegis-submit-btn">
              {loading ? 'Creating Account...' : 'Create Account'}
            </button>
            <p className="aegis-auth-switch">
              Already have an account?{' '}
              <Link to="/login" className="aegis-auth-switch-link">Sign in</Link>
            </p>
          </form>
        </div>
      </div>
    </div>
  )
}
