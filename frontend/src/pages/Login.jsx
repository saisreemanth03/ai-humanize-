import { useState, useEffect, useId } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  Eye,
  EyeOff,
  Feather,
  LoaderCircle,
  Lock,
  Mail,
  ShieldCheck
} from 'lucide-react';
import Navbar from '../components/Navbar';
import Footer from '../components/Footer';
import SocialAuthButtons from '../components/SocialAuthButtons';
import { useAuth } from '../context/AuthContext';

const REMEMBERED_EMAIL_KEY = 'humanizeai_remembered_identifier';

export default function Login() {
  const navigate = useNavigate();
  const { login } = useAuth();
  const identifierId = useId();
  const passwordId = useId();
  const rememberId = useId();

  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [fieldErrors, setFieldErrors] = useState({ identifier: '', password: '' });
  const [formError, setFormError] = useState('');
  const [notice, setNotice] = useState('');

  useEffect(() => {
    try {
      const saved = localStorage.getItem(REMEMBERED_EMAIL_KEY);
      if (saved) {
        setIdentifier(saved);
        setRememberMe(true);
      }
    } catch {
      // Ignore storage access errors
    }
  }, []);

  function validateForm() {
    const errors = { identifier: '', password: '' };
    const trimmedIdentifier = identifier.trim();

    if (!trimmedIdentifier) {
      errors.identifier = 'Please enter your email address or username.';
    } else if (trimmedIdentifier.includes('@') && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedIdentifier)) {
      errors.identifier = 'Please enter a valid email address.';
    } else if (trimmedIdentifier.length < 3) {
      errors.identifier = 'Username must be at least 3 characters.';
    }

    if (!password) {
      errors.password = 'Please enter your password.';
    } else if (password.length < 6) {
      errors.password = 'Password must be at least 6 characters.';
    }

    setFieldErrors(errors);
    return !errors.identifier && !errors.password;
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setFormError('');
    setNotice('');

    if (!validateForm()) {
      setFormError('Please review the highlighted fields before continuing.');
      return;
    }

    setSubmitting(true);
    try {
      const signedInUser = await login({
        identifier: identifier.trim(),
        password,
        rememberMe
      });

      try {
        if (rememberMe) {
          localStorage.setItem(REMEMBERED_EMAIL_KEY, identifier.trim());
        } else {
          localStorage.removeItem(REMEMBERED_EMAIL_KEY);
        }
      } catch {
        // Ignore storage access errors
      }

      setNotice(`Signed in as ${signedInUser.email}. Redirecting to the Writing Studio…`);
      setTimeout(() => {
        navigate('/studio/text');
      }, 400);
    } catch (err) {
      setFormError(err.message || 'Unable to sign in right now. Please try again.');
    } finally {
      setSubmitting(false);
    }
  }

  function handleForgotPassword(e) {
    e.preventDefault();
    setFormError('');
    const target = identifier.trim();
    if (target && (!target.includes('@') || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(target))) {
      setNotice(`If an account exists for "${target}", password reset instructions will be sent shortly.`);
    } else {
      setNotice('Enter your email or username above, then select "Forgot password?" or create a new account.');
    }
  }

  function handleIdentifierChange(val) {
    setIdentifier(val);
    if (fieldErrors.identifier) {
      setFieldErrors((prev) => ({ ...prev, identifier: '' }));
    }
    if (formError) setFormError('');
  }

  function handlePasswordChange(val) {
    setPassword(val);
    if (fieldErrors.password) {
      setFieldErrors((prev) => ({ ...prev, password: '' }));
    }
    if (formError) setFormError('');
  }

  return (
    <div className="app login-app">
      <Navbar />

      <main className="login-main">
        <section className="login-section" aria-labelledby="login-heading">
          <div className="login-grid">
            {/* Editorial Brand Column */}
            <div className="login-intro">
              <div className="eyebrow">
                <span className="eyebrow-dot" /> WORKSPACE ACCESS
              </div>
              <h1 id="login-heading">
                Welcome back to your <em>writing studio.</em>
              </h1>
              <p className="login-lead">
                Sign in to access your multimodal refinement workspace for text, documents,
                recordings, and transcripts—with entity guardrails intact.
              </p>

              <div className="login-highlights">
                <div className="login-highlight-item">
                  <span className="login-highlight-icon">
                    <ShieldCheck size={17} />
                  </span>
                  <div>
                    <b>100% Entity Preservation</b>
                    <span>Names, dates, metrics, and technical terms remain safeguarded.</span>
                  </div>
                </div>
                <div className="login-highlight-item">
                  <span className="login-highlight-icon">
                    <Feather size={17} />
                  </span>
                  <div>
                    <b>In-Memory Privacy</b>
                    <span>Documents and media streams are processed without permanent storage.</span>
                  </div>
                </div>
              </div>
            </div>

            {/* Login Form Card */}
            <div className="workspace-card login-card">
              <div className="login-card-head">
                <div className="login-card-badge">
                  <Feather size={16} />
                </div>
                <div>
                  <h2>Sign in</h2>
                  <p>Enter your credentials to continue to HumanizeAI.</p>
                </div>
              </div>

              <form className="login-form" onSubmit={handleSubmit} noValidate>
                {(formError || notice) && (
                  <div
                    role={formError ? 'alert' : 'status'}
                    className={`notice login-notice ${formError ? 'error' : 'success'}`}
                  >
                    <span className="login-notice-icon">
                      {formError ? <AlertCircle size={16} /> : <CheckCircle2 size={16} />}
                    </span>
                    <span className="notice-text">{formError || notice}</span>
                  </div>
                )}

                <div className="login-field">
                  <label className="login-label" htmlFor={identifierId}>
                    Email or Username
                  </label>
                  <div className={`login-input-wrap ${fieldErrors.identifier ? 'invalid' : ''}`}>
                    <span className="login-input-icon" aria-hidden="true">
                      <Mail size={16} />
                    </span>
                    <input
                      id={identifierId}
                      type="text"
                      name="identifier"
                      autoComplete="username"
                      className="login-input"
                      placeholder="you@company.com or username"
                      value={identifier}
                      onChange={(e) => handleIdentifierChange(e.target.value)}
                      disabled={submitting}
                      aria-invalid={Boolean(fieldErrors.identifier)}
                      aria-describedby={fieldErrors.identifier ? `${identifierId}-error` : undefined}
                    />
                  </div>
                  {fieldErrors.identifier && (
                    <span id={`${identifierId}-error`} className="login-field-error">
                      <AlertCircle size={13} /> {fieldErrors.identifier}
                    </span>
                  )}
                </div>

                <div className="login-field">
                  <div className="login-label-row">
                    <label className="login-label" htmlFor={passwordId}>
                      Password
                    </label>
                    <button
                      type="button"
                      className="login-forgot-link"
                      onClick={handleForgotPassword}
                      disabled={submitting}
                    >
                      Forgot password?
                    </button>
                  </div>
                  <div className={`login-input-wrap ${fieldErrors.password ? 'invalid' : ''}`}>
                    <span className="login-input-icon" aria-hidden="true">
                      <Lock size={16} />
                    </span>
                    <input
                      id={passwordId}
                      type={showPassword ? 'text' : 'password'}
                      name="password"
                      autoComplete="current-password"
                      className="login-input"
                      placeholder="Enter your password"
                      value={password}
                      onChange={(e) => handlePasswordChange(e.target.value)}
                      disabled={submitting}
                      aria-invalid={Boolean(fieldErrors.password)}
                      aria-describedby={fieldErrors.password ? `${passwordId}-error` : undefined}
                    />
                    <button
                      type="button"
                      className="login-password-toggle"
                      onClick={() => setShowPassword((prev) => !prev)}
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                      aria-pressed={showPassword}
                      disabled={submitting}
                    >
                      {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                    </button>
                  </div>
                  {fieldErrors.password && (
                    <span id={`${passwordId}-error`} className="login-field-error">
                      <AlertCircle size={13} /> {fieldErrors.password}
                    </span>
                  )}
                </div>

                <div className="login-options-row">
                  <label className="login-remember-label" htmlFor={rememberId}>
                    <input
                      id={rememberId}
                      type="checkbox"
                      checked={rememberMe}
                      onChange={(e) => setRememberMe(e.target.checked)}
                      disabled={submitting}
                    />
                    <span>Remember me</span>
                  </label>
                </div>

                <SocialAuthButtons
                  mode="signin"
                  rememberMe={rememberMe}
                  disabled={submitting}
                  onProviderNotice={(msg) => {
                    setFormError('');
                    setNotice(msg);
                  }}
                />

                <button
                  type="submit"
                  className="button primary login-submit-btn"
                  disabled={submitting}
                >
                  {submitting ? (
                    <>
                      <LoaderCircle className="spin" size={16} /> Signing in…
                    </>
                  ) : (
                    <>
                      Sign in <ArrowRight size={16} />
                    </>
                  )}
                </button>

                <div className="login-card-foot">
                  <p className="login-switch-text">
                    Don&apos;t have an account?{' '}
                    <Link className="login-switch-link" to="/signup">
                      Create an account
                    </Link>
                  </p>
                  <Link className="login-guest-link" to="/studio/text">
                    Continue to Writing Studio without signing in <ArrowRight size={14} />
                  </Link>
                </div>
              </form>
            </div>
          </div>
        </section>
      </main>

      <Footer />
    </div>
  );
}
