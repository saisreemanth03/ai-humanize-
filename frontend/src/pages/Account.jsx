import { useState, useId } from 'react';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  LoaderCircle,
  Lock,
  ShieldCheck,
  Trash2
} from 'lucide-react';
import Navbar from '../components/Navbar';
import Footer from '../components/Footer';
import { useAuth, getUserAvatarLetter } from '../context/AuthContext';

export default function Account() {
  const { user, authLoading, setPassword, deleteAccount } = useAuth();
  const navigate = useNavigate();

  const currentPasswordId = useId();
  const newPasswordId = useId();
  const confirmPasswordId = useId();

  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showCurrent, setShowCurrent] = useState(false);
  const [showNew, setShowNew] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);

  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const [confirmReset, setConfirmReset] = useState(false);
  const [deleting, setDeleting] = useState(false);

  if (authLoading) {
    return (
      <div className="app login-app">
        <Navbar />
        <main className="login-main">
          <div className="notice login-notice" role="status">
            <LoaderCircle className="spin" size={16} />
            <span className="notice-text">Loading your account…</span>
          </div>
        </main>
        <Footer />
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  const avatarLetter = getUserAvatarLetter(user);
  const hasPassword = Boolean(user.has_password);

  async function handlePasswordSubmit(e) {
    e.preventDefault();
    setError('');
    setNotice('');

    if (hasPassword && !currentPassword) {
      setError('Please enter your current password.');
      return;
    }
    if (!newPassword || newPassword.length < 6) {
      setError('New password must be at least 6 characters.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setError('New password and confirmation do not match.');
      return;
    }

    setSaving(true);
    try {
      await setPassword({
        currentPassword: hasPassword ? currentPassword : '',
        newPassword
      });
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      setNotice(
        hasPassword
          ? 'Your password has been updated. You can use it on your next sign-in.'
          : 'Password saved! You can now sign in with either email/password or your social provider.'
      );
    } catch (err) {
      setError(err.message || 'Could not update password.');
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteAccount() {
    setError('');
    setDeleting(true);
    try {
      await deleteAccount();
      navigate('/signup', { replace: true });
    } catch (err) {
      setError(err.message || 'Could not reset account.');
      setDeleting(false);
    }
  }

  return (
    <div className="app login-app">
      <Navbar />

      <main className="login-main">
        <section className="login-section account-section" aria-labelledby="account-heading">
          <div className="section-heading">
            <div>
              <div className="eyebrow">
                <span className="eyebrow-dot" /> ACCOUNT SETTINGS
              </div>
              <h2 id="account-heading">Profile, password, and session access.</h2>
            </div>
            <span className="secure-label">
              <ShieldCheck size={15} /> Authenticated Session Active
            </span>
          </div>

          <div className="account-grid">
            {/* Profile Summary Card */}
            <div className="workspace-card account-card">
              <div className="account-profile-head">
                <span className="user-avatar-circle lg" aria-hidden="true">
                  {avatarLetter}
                </span>
                <div className="account-profile-meta">
                  <h3>{user.full_name}</h3>
                  <span>{user.email}</span>
                  <small>@{user.username}</small>
                </div>
              </div>

              <div className="account-details-list">
                <div className="account-detail-row">
                  <span>Sign-in methods</span>
                  <b>
                    {hasPassword ? 'Email & Password' : 'No password set'}
                    {user.linked_providers?.length
                      ? ` · ${user.linked_providers.map((p) => p.charAt(0).toUpperCase() + p.slice(1)).join(', ')}`
                      : ''}
                  </b>
                </div>
                <div className="account-detail-row">
                  <span>Saved studio runs</span>
                  <b>{user.humanize_count ?? 0}</b>
                </div>
              </div>

              <div className="account-danger-box">
                <div className="account-danger-copy">
                  <b>Reset or Delete Account</b>
                  <span>
                    Removes your user record and active sessions from the database so you can register fresh.
                  </span>
                </div>
                {!confirmReset ? (
                  <button
                    type="button"
                    className="button secondary account-danger-btn"
                    onClick={() => setConfirmReset(true)}
                  >
                    <Trash2 size={15} /> Reset / Delete Account
                  </button>
                ) : (
                  <div className="account-danger-confirm">
                    <button
                      type="button"
                      className="button account-confirm-delete-btn"
                      onClick={handleDeleteAccount}
                      disabled={deleting}
                    >
                      {deleting ? (
                        <><LoaderCircle className="spin" size={15} /> Deleting…</>
                      ) : (
                        <><Trash2 size={15} /> Confirm Permanent Delete</>
                      )}
                    </button>
                    <button
                      type="button"
                      className="button secondary"
                      onClick={() => setConfirmReset(false)}
                      disabled={deleting}
                    >
                      Cancel
                    </button>
                  </div>
                )}
              </div>
            </div>

            {/* Set / Change Password Card */}
            <div className="workspace-card login-card account-password-card">
              <div className="login-card-head">
                <div className="login-card-badge">
                  <KeyRound size={16} />
                </div>
                <div>
                  <h2>{hasPassword ? 'Change password' : 'Set a password'}</h2>
                  <p>
                    {hasPassword
                      ? 'Update the password used for email or username sign-in.'
                      : 'You signed in with a social provider. Set a password so you can also sign in directly with your email.'}
                  </p>
                </div>
              </div>

              <form className="login-form" onSubmit={handlePasswordSubmit} noValidate>
                {(error || notice) && (
                  <div
                    role={error ? 'alert' : 'status'}
                    className={`notice login-notice ${error ? 'error' : 'success'}`}
                  >
                    <span className="login-notice-icon">
                      {error ? <AlertCircle size={16} /> : <CheckCircle2 size={16} />}
                    </span>
                    <span className="notice-text">{error || notice}</span>
                  </div>
                )}

                {hasPassword && (
                  <div className="login-field">
                    <label className="login-label" htmlFor={currentPasswordId}>
                      Current Password
                    </label>
                    <div className="login-input-wrap">
                      <span className="login-input-icon" aria-hidden="true">
                        <Lock size={16} />
                      </span>
                      <input
                        id={currentPasswordId}
                        type={showCurrent ? 'text' : 'password'}
                        autoComplete="current-password"
                        className="login-input"
                        placeholder="Enter current password"
                        value={currentPassword}
                        onChange={(e) => setCurrentPassword(e.target.value)}
                        disabled={saving}
                      />
                      <button
                        type="button"
                        className="login-password-toggle"
                        onClick={() => setShowCurrent((prev) => !prev)}
                        aria-label={showCurrent ? 'Hide current password' : 'Show current password'}
                        disabled={saving}
                      >
                        {showCurrent ? <EyeOff size={16} /> : <Eye size={16} />}
                      </button>
                    </div>
                  </div>
                )}

                <div className="login-field">
                  <label className="login-label" htmlFor={newPasswordId}>
                    {hasPassword ? 'New Password' : 'Password'}
                  </label>
                  <div className="login-input-wrap">
                    <span className="login-input-icon" aria-hidden="true">
                      <Lock size={16} />
                    </span>
                    <input
                      id={newPasswordId}
                      type={showNew ? 'text' : 'password'}
                      autoComplete="new-password"
                      className="login-input"
                      placeholder="At least 6 characters"
                      value={newPassword}
                      onChange={(e) => setNewPassword(e.target.value)}
                      disabled={saving}
                    />
                    <button
                      type="button"
                      className="login-password-toggle"
                      onClick={() => setShowNew((prev) => !prev)}
                      aria-label={showNew ? 'Hide new password' : 'Show new password'}
                      disabled={saving}
                    >
                      {showNew ? <EyeOff size={16} /> : <Eye size={16} />}
                    </button>
                  </div>
                </div>

                <div className="login-field">
                  <label className="login-label" htmlFor={confirmPasswordId}>
                    Confirm Password
                  </label>
                  <div className="login-input-wrap">
                    <span className="login-input-icon" aria-hidden="true">
                      <Lock size={16} />
                    </span>
                    <input
                      id={confirmPasswordId}
                      type={showConfirm ? 'text' : 'password'}
                      autoComplete="new-password"
                      className="login-input"
                      placeholder="Re-enter password"
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      disabled={saving}
                    />
                    <button
                      type="button"
                      className="login-password-toggle"
                      onClick={() => setShowConfirm((prev) => !prev)}
                      aria-label={showConfirm ? 'Hide confirm password' : 'Show confirm password'}
                      disabled={saving}
                    >
                      {showConfirm ? <EyeOff size={16} /> : <Eye size={16} />}
                    </button>
                  </div>
                </div>

                <button
                  type="submit"
                  className="button primary login-submit-btn"
                  disabled={saving}
                >
                  {saving ? (
                    <><LoaderCircle className="spin" size={16} /> Saving password…</>
                  ) : (
                    hasPassword ? 'Update Password' : 'Save Password'
                  )}
                </button>

                <div className="login-card-foot">
                  <Link className="login-guest-link" to="/studio/text">
                    Return to Writing Studio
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
