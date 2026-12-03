import { useEffect, useState } from 'react';
import { LoaderCircle } from 'lucide-react';
import { fetchOAuthProviders, getOAuthStartUrl } from '../services/api';

function GoogleIcon() {
  return (
    <svg width="17" height="17" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#EA4335"
        d="M12 10.2v3.9h5.4c-.2 1.3-1.5 3.9-5.4 3.9-3.3 0-6-2.7-6-6s2.7-6 6-6c1.9 0 3.1.8 3.8 1.5l2.6-2.5C16.7 3.4 14.5 2.5 12 2.5 6.8 2.5 2.5 6.8 2.5 12s4.3 9.5 9.5 9.5c5.5 0 9.1-3.8 9.1-9.2 0-.6-.1-1.1-.2-1.6H12z"
      />
      <path
        fill="#34A853"
        d="M3.6 7.5l3.2 2.3C7.7 7.6 9.7 6 12 6c1.9 0 3.1.8 3.8 1.5l2.6-2.5C16.7 3.4 14.5 2.5 12 2.5c-3.7 0-6.9 2.1-8.4 5z"
      />
      <path
        fill="#FBBC05"
        d="M12 21.5c2.5 0 4.6-.8 6.2-2.2l-2.9-2.4c-.8.5-1.9.9-3.3.9-2.5 0-4.6-1.7-5.4-4l-3.2 2.5c1.5 3 4.7 5.2 8.6 5.2z"
      />
      <path
        fill="#4285F4"
        d="M21.1 12.3c0-.6-.1-1.1-.2-1.6H12v3.9h5.4c-.3 1.3-1 2.4-2.1 3.1l2.9 2.4c1.7-1.6 2.9-4 2.9-7.8z"
      />
    </svg>
  );
}

function FacebookIcon() {
  return (
    <svg width="17" height="17" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#1877F2"
        d="M24 12.07C24 5.4 18.63 0 12 0S0 5.4 0 12.07C0 18.1 4.39 23.1 10.13 24v-8.44H7.08v-3.49h3.05V9.41c0-3.02 1.79-4.69 4.53-4.69 1.31 0 2.68.24 2.68.24v2.97h-1.51c-1.49 0-1.95.93-1.95 1.89v2.25h3.33l-.53 3.49h-2.8V24C19.61 23.1 24 18.1 24 12.07z"
      />
    </svg>
  );
}

function GitHubIcon() {
  return (
    <svg width="17" height="17" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <path d="M12 1.5C6.2 1.5 1.5 6.2 1.5 12c0 4.64 3.01 8.58 7.18 9.97.53.1.72-.23.72-.51v-1.8c-2.92.63-3.54-1.41-3.54-1.41-.48-1.21-1.17-1.53-1.17-1.53-.96-.65.07-.64.07-.64 1.06.07 1.62 1.09 1.62 1.09.94 1.61 2.47 1.15 3.07.88.1-.68.37-1.15.67-1.41-2.33-.27-4.78-1.17-4.78-5.19 0-1.15.41-2.08 1.08-2.82-.11-.27-.47-1.34.1-2.79 0 0 .88-.28 2.89 1.08a10.02 10.02 0 0 1 5.26 0c2.01-1.36 2.89-1.08 2.89-1.08.57 1.45.21 2.52.1 2.79.67.74 1.08 1.67 1.08 2.82 0 4.03-2.46 4.92-4.8 5.18.38.33.72.97.72 1.96v2.91c0 .28.19.61.73.51A10.5 10.5 0 0 0 22.5 12C22.5 6.2 17.8 1.5 12 1.5z" />
    </svg>
  );
}

function MicrosoftIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true">
      <rect x="2" y="2" width="9.5" height="9.5" fill="#F25022" />
      <rect x="12.5" y="2" width="9.5" height="9.5" fill="#7FBA00" />
      <rect x="2" y="12.5" width="9.5" height="9.5" fill="#00A4EF" />
      <rect x="12.5" y="12.5" width="9.5" height="9.5" fill="#FFB900" />
    </svg>
  );
}

const DEFAULT_PROVIDERS = [
  { id: 'google', label: 'Google', icon: GoogleIcon },
  { id: 'facebook', label: 'Facebook', icon: FacebookIcon },
  { id: 'github', label: 'GitHub', icon: GitHubIcon },
  { id: 'microsoft', label: 'Microsoft', icon: MicrosoftIcon }
];

export default function SocialAuthButtons({
  mode = 'signin',
  rememberMe = true,
  disabled = false,
  onProviderNotice
}) {
  const [providerMap, setProviderMap] = useState({});
  const [redirectingId, setRedirectingId] = useState('');

  useEffect(() => {
    let active = true;
    fetchOAuthProviders()
      .then((res) => {
        if (!active || !res?.providers) return;
        const map = {};
        for (const p of res.providers) {
          map[p.id] = p;
        }
        setProviderMap(map);
      })
      .catch(() => {
        // Ignore if backend is offline; click handler handles feedback cleanly
      });
    return () => {
      active = false;
    };
  }, []);

  async function handleProviderClick(provider) {
    const info = providerMap[provider.id];
    if (info && !info.configured) {
      const envList = info.env_vars?.join(' & ') || `${provider.id.toUpperCase()}_CLIENT_ID & SECRET`;
      if (onProviderNotice) {
        onProviderNotice(
          `${provider.label} OAuth is ready once ${envList} are added to backend/.env (callback: ${info.callback_url}).`
        );
      }
      return;
    }

    setRedirectingId(provider.id);
    try {
      const res = await fetchOAuthProviders();
      const target = res?.providers?.find((p) => p.id === provider.id);
      if (target && !target.configured) {
        const envList = target.env_vars?.join(' & ');
        if (onProviderNotice) {
          onProviderNotice(
            `${provider.label} OAuth is ready once ${envList} are added to backend/.env (callback: ${target.callback_url}).`
          );
        }
        setRedirectingId('');
        return;
      }
      window.location.href = getOAuthStartUrl(provider.id, rememberMe);
    } catch (err) {
      if (onProviderNotice) {
        onProviderNotice(err.message || `Could not start ${provider.label} authentication.`);
      }
      setRedirectingId('');
    }
  }

  const verb = mode === 'signup' ? 'Sign up with' : 'Continue with';

  return (
    <div className="social-auth-block">
      <div className="auth-divider" role="separator">
        <span>or continue with</span>
      </div>

      <div className="social-auth-grid">
        {DEFAULT_PROVIDERS.map((provider) => {
          const Icon = provider.icon;
          const isRedirecting = redirectingId === provider.id;
          return (
            <button
              key={provider.id}
              type="button"
              className="button secondary social-auth-btn"
              onClick={() => handleProviderClick(provider)}
              disabled={disabled || Boolean(redirectingId)}
            >
              {isRedirecting ? (
                <LoaderCircle className="spin" size={16} />
              ) : (
                <Icon />
              )}
              <span>{verb} {provider.label}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
