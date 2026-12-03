import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { AlertCircle, CheckCircle2, Feather, LoaderCircle } from 'lucide-react';
import Navbar from '../components/Navbar';
import Footer from '../components/Footer';
import { useAuth } from '../context/AuthContext';

export default function OAuthCallback() {
  const location = useLocation();
  const navigate = useNavigate();
  const { completeOAuthLogin } = useAuth();
  const [status, setStatus] = useState('loading');
  const [message, setMessage] = useState('Completing your sign-in…');

  useEffect(() => {
    const queryParams = new URLSearchParams(location.search);
    const hashParams = new URLSearchParams(location.hash.replace(/^#/, ''));

    const err = queryParams.get('error') || hashParams.get('error');
    const token = hashParams.get('token') || queryParams.get('token');
    const rememberMe = (hashParams.get('remember_me') || '1') === '1';

    if (err) {
      setStatus('error');
      setMessage(err);
      return;
    }

    if (!token) {
      setStatus('error');
      setMessage('Missing authentication token from provider callback.');
      return;
    }

    completeOAuthLogin(token, rememberMe)
      .then((user) => {
        setStatus('success');
        setMessage(`Signed in as ${user.email}. Opening Writing Studio…`);
        setTimeout(() => {
          navigate('/studio/text', { replace: true });
        }, 450);
      })
      .catch((e) => {
        setStatus('error');
        setMessage(e.message || 'Unable to verify your social sign-in session.');
      });
  }, [location.hash, location.search, completeOAuthLogin, navigate]);

  return (
    <div className="app login-app">
      <Navbar />

      <main className="login-main">
        <section className="login-section">
          <div className="workspace-card oauth-callback-card">
            <div className="login-card-head">
              <div className="login-card-badge">
                <Feather size={16} />
              </div>
              <div>
                <h2>Account Authentication</h2>
                <p>Verifying your social provider session with HumanizeAI.</p>
              </div>
            </div>

            <div className="oauth-callback-body">
              {status === 'loading' && (
                <div className="notice login-notice" role="status">
                  <span className="login-notice-icon">
                    <LoaderCircle className="spin" size={16} />
                  </span>
                  <span className="notice-text">{message}</span>
                </div>
              )}

              {status === 'success' && (
                <div className="notice login-notice success" role="status">
                  <span className="login-notice-icon">
                    <CheckCircle2 size={16} />
                  </span>
                  <span className="notice-text">{message}</span>
                </div>
              )}

              {status === 'error' && (
                <>
                  <div className="notice login-notice error" role="alert">
                    <span className="login-notice-icon">
                      <AlertCircle size={16} />
                    </span>
                    <span className="notice-text">{message}</span>
                  </div>
                  <div className="oauth-callback-actions">
                    <Link className="button primary" to="/login">
                      Back to Sign in
                    </Link>
                    <Link className="button secondary" to="/signup">
                      Create account
                    </Link>
                  </div>
                </>
              )}
            </div>
          </div>
        </section>
      </main>

      <Footer />
    </div>
  );
}
