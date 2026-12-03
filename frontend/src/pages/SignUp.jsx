import { useState, useId } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  ArrowRight,
  AtSign,
  CheckCircle2,
  Eye,
  EyeOff,
  Feather,
  LoaderCircle,
  Lock,
  Mail,
  ShieldCheck,
  User
} from 'lucide-react';
import Navbar from '../components/Navbar';
import Footer from '../components/Footer';
import SocialAuthButtons from '../components/SocialAuthButtons';
import { useAuth } from '../context/AuthContext';

export default function SignUp() {
  const navigate = useNavigate();
  const { signup } = useAuth();

  const fullNameId = useId();
  const emailId = useId();
  const usernameId = useId();
  const passwordId = useId();
  const confirmPasswordId = useId();
  const rememberId = useId();

  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [fieldErrors, setFieldErrors] = useState({
    fullName: '',
    email: '',
    username: '',
    password: '',
    confirmPassword: ''
  });
  const [formError, setFormError] = useState('');
  const [notice, setNotice] = useState('');

  function clearFieldError(field) {
    if (fieldErrors[field]) {
      setFieldErrors((prev) => ({ ...prev, [field]: '' }));
    }
    if (formError) setFormError('');
  }

  function validateForm() {
    const errors = {
      fullName: '',
      email: '',
      username: '',
      password: '',
      confirmPassword: ''
    };

    if (!fullName.trim()) {
      errors.fullName = 'Please enter your full name.';
    }

    const trimmedEmail = email.trim();
    if (!trimmedEmail) {
      errors.email = 'Please enter your email address.';
    } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
      errors.email = 'Please enter a valid email address.';
    }

    const trimmedUsername = username.trim();
    if (trimmedUsername && !/^[a-zA-Z0-9._-]{3,40}$/.test(trimmedUsername)) {
      errors.username = 'Username must be 3-40 characters (letters, numbers, ".", "_", "-").';
    }

    if (!password) {
      errors.password = 'Please create a password.';
    } else if (password.length < 6) {
      errors.password = 'Password must be at least 6 characters.';
    }

    if (!confirmPassword) {
      errors.confirmPassword = 'Please confirm your password.';
    } else if (confirmPassword !== password) {
      errors.confirmPassword = 'Passwords do not match.';
    }

    setFieldErrors(errors);
    return !Object.values(errors).some(Boolean);
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setFormError('');
    setNotice('');

    if (!validateForm()) {
      setFormError('Please review the highlighted fields before creating your account.');
      return;
    }

    setSubmitting(true);
    try {
      const createdUser = await signup({
        fullName: fullName.trim(),
        email: email.trim(),
        username: username.trim() || undefined,
        password,
        rememberMe
      });
      setNotice(`Account created for ${createdUser.email}. Redirecting to the Writing Studio…`);
      setTimeout(() => {
        navigate('/studio/text');
      }, 450);
    } catch (err) {
      setFormError(err.message || 'Could not create your account. Please try again.');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="app login-app">
      <Navbar />

      <main className="login-main">
        <section className="login-section" aria-labelledby="signup-heading">
          <div className="login-grid">
            {/* Editorial Brand Column */}
            <div className="login-intro">
              <div className="eyebrow">
                <span className="eyebrow-dot" /> CREATE YOUR ACCOUNT
              </div>
              <h1 id="signup-heading">
                Start refining with <em>human clarity.</em>
              </h1>
              <p className="login-lead">
                Create your HumanizeAI workspace account to save your profile, track refinement runs,
                and access every multimodal studio with entity guardrails intact.
              </p>

              <div className="login-highlights">
                <div className="login-highlight-item">
                  <span className="login-highlight-icon">
                    <ShieldCheck size={17} />
                  </span>
                  <div>
                    <b>Saved Workspace Profile</b>
                    <span>Your account details and refinement activity are stored securely in the database.</span>
                  </div>
                </div>
                <div className="login-highlight-item">
                  <span className="login-highlight-icon">
                    <Feather size={17} />
                  </span>
                  <div>
                    <b>All Five Studios Included</b>
                    <span>Text, AI chat links, documents, audio/video media, and YouTube transcripts.</span>
                  </div>
                </div>
              </div>
            </div>

            {/* Sign Up Form Card */}
            <div className="workspace-card login-card">
              <div className="login-card-head">
                <div className="login-card-badge">
                  <User size={16} />
                </div>
                <div>
                  <h2>Create account</h2>
                  <p>Sign up to save your HumanizeAI profile.</p>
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
                  <label className="login-label" htmlFor={fullNameId}>
                    Full Name
                  </label>
                  <div className={`login-input-wrap ${fieldErrors.fullName ? 'invalid' : ''}`}>
                    <span className="login-input-icon" aria-hidden="true">
                      <User size={16} />
                    </span>
                    <input
                      id={fullNameId}
                      type="text"
                      name="fullName"
                      autoComplete="name"
                      className="login-input"
                      placeholder="Alex Morgan"
                      value={fullName}
                      onChange={(e) => {
                        setFullName(e.target.value);
                        clearFieldError('fullName');
                      }}
                      disabled={submitting}
                      aria-invalid={Boolean(fieldErrors.fullName)}
                      aria-describedby={fieldErrors.fullName ? `${fullNameId}-error` : undefined}
                    />
                  </div>
                  {fieldErrors.fullName && (
                    <span id={`${fullNameId}-error`} className="login-field-error">
                      <AlertCircle size={13} /> {fieldErrors.fullName}
                    </span>
                  )}
                </div>

                <div className="login-field">
                  <label className="login-label" htmlFor={emailId}>
                    Email Address
                  </label>
                  <div className={`login-input-wrap ${fieldErrors.email ? 'invalid' : ''}`}>
                    <span className="login-input-icon" aria-hidden="true">
                      <Mail size={16} />
                    </span>
                    <input
                      id={emailId}
                      type="email"
                      name="email"
                      autoComplete="email"
                      className="login-input"
                      placeholder="you@company.com"
                      value={email}
                      onChange={(e) => {
                        setEmail(e.target.value);
                        clearFieldError('email');
                      }}
                      disabled={submitting}
                      aria-invalid={Boolean(fieldErrors.email)}
                      aria-describedby={fieldErrors.email ? `${emailId}-error` : undefined}
                    />
                  </div>
                  {fieldErrors.email && (
                    <span id={`${emailId}-error`} className="login-field-error">
                      <AlertCircle size={13} /> {fieldErrors.email}
                    </span>
                  )}
                </div>

                <div className="login-field">
                  <div className="login-label-row">
                    <label className="login-label" htmlFor={usernameId}>
                      Username
                    </label>
                    <span className="login-optional-hint">Optional</span>
                  </div>
                  <div className={`login-input-wrap ${fieldErrors.username ? 'invalid' : ''}`}>
                    <span className="login-input-icon" aria-hidden="true">
                      <AtSign size={16} />
                    </span>
                    <input
                      id={usernameId}
                      type="text"
                      name="username"
                      autoComplete="username"
                      className="login-input"
                      placeholder="alex_morgan"
                      value={username}
                      onChange={(e) => {
                        setUsername(e.target.value);
                        clearFieldError('username');
                      }}
                      disabled={submitting}
                      aria-invalid={Boolean(fieldErrors.username)}
                      aria-describedby={fieldErrors.username ? `${usernameId}-error` : undefined}
                    />
                  </div>
                  {fieldErrors.username && (
                    <span id={`${usernameId}-error`} className="login-field-error">
                      <AlertCircle size={13} /> {fieldErrors.username}
                    </span>
                  )}
                </div>

                <div className="login-field">
                  <label className="login-label" htmlFor={passwordId}>
                    Password
                  </label>
                  <div className={`login-input-wrap ${fieldErrors.password ? 'invalid' : ''}`}>
                    <span className="login-input-icon" aria-hidden="true">
                      <Lock size={16} />
                    </span>
                    <input
                      id={passwordId}
                      type={showPassword ? 'text' : 'password'}
                      name="password"
                      autoComplete="new-password"
                      className="login-input"
                      placeholder="At least 6 characters"
                      value={password}
                      onChange={(e) => {
                        setPassword(e.target.value);
                        clearFieldError('password');
                      }}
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

                <div className="login-field">
                  <label className="login-label" htmlFor={confirmPasswordId}>
                    Confirm Password
                  </label>
                  <div className={`login-input-wrap ${fieldErrors.confirmPassword ? 'invalid' : ''}`}>
                    <span className="login-input-icon" aria-hidden="true">
                      <Lock size={16} />
                    </span>
                    <input
                      id={confirmPasswordId}
                      type={showConfirmPassword ? 'text' : 'password'}
                      name="confirmPassword"
                      autoComplete="new-password"
                      className="login-input"
                      placeholder="Re-enter your password"
                      value={confirmPassword}
                      onChange={(e) => {
                        setConfirmPassword(e.target.value);
                        clearFieldError('confirmPassword');
                      }}
                      disabled={submitting}
                      aria-invalid={Boolean(fieldErrors.confirmPassword)}
                      aria-describedby={fieldErrors.confirmPassword ? `${confirmPasswordId}-error` : undefined}
                    />
                    <button
                      type="button"
                      className="login-password-toggle"
                      onClick={() => setShowConfirmPassword((prev) => !prev)}
                      aria-label={showConfirmPassword ? 'Hide confirm password' : 'Show confirm password'}
                      aria-pressed={showConfirmPassword}
                      disabled={submitting}
                    >
                      {showConfirmPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                    </button>
                  </div>
                  {fieldErrors.confirmPassword && (
                    <span id={`${confirmPasswordId}-error`} className="login-field-error">
                      <AlertCircle size={13} /> {fieldErrors.confirmPassword}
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
                    <span>Keep me signed in</span>
                  </label>
                </div>

                <SocialAuthButtons
                  mode="signup"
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
                      <LoaderCircle className="spin" size={16} /> Creating account…
                    </>
                  ) : (
                    <>
                      Create account <ArrowRight size={16} />
                    </>
                  )}
                </button>

                <div className="login-card-foot">
                  <p className="login-switch-text">
                    Already have an account?{' '}
                    <Link className="login-switch-link" to="/login">
                      Sign in
                    </Link>
                  </p>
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
