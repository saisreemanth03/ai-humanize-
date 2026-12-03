import { useState, useEffect, useRef } from 'react';
import { NavLink, Link, useNavigate } from 'react-router-dom';
import { Feather, ArrowRight, Menu, X, LogOut, ChevronDown, Sparkles } from 'lucide-react';
import { useAuth, getUserAvatarLetter } from '../context/AuthContext';

export default function Navbar() {
  const { user, authLoading, logout } = useAuth();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef(null);

  const closeMobile = () => setMobileOpen(false);
  const closeMenu = () => setMenuOpen(false);

  const avatarLetter = getUserAvatarLetter(user);

  // Close overlays on Escape key press
  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        if (mobileOpen) closeMobile();
        if (menuOpen) closeMenu();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [mobileOpen, menuOpen]);

  // Close desktop user popover on outside click
  useEffect(() => {
    if (!menuOpen) return undefined;
    const handleClickOutside = (e) => {
      if (menuRef.current && !menuRef.current.contains(e.target)) {
        setMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [menuOpen]);

  // Prevent background scroll when mobile navigation overlay is open
  useEffect(() => {
    if (mobileOpen) {
      document.body.style.overflow = 'hidden';
    } else {
      document.body.style.overflow = '';
    }
    return () => {
      document.body.style.overflow = '';
    };
  }, [mobileOpen]);

  async function handleLogout() {
    closeMenu();
    closeMobile();
    await logout();
    navigate('/');
  }

  return (
    <header className="nav">
      <Link className="brand" to="/" onClick={closeMobile}>
        <span className="brand-mark"><Feather size={20} /></span>
        <span>humanize<span className="brand-ai">ai</span></span>
      </Link>

      {/* Dimmed Backdrop for Mobile Navigation Overlay */}
      {mobileOpen && (
        <div
          className="mobile-backdrop"
          onClick={closeMobile}
          aria-hidden="true"
        />
      )}

      {/* Desktop & Mobile Navigation Links Overlay */}
      <nav
        className={`nav-links ${mobileOpen ? 'open' : ''}`}
        aria-label="Main navigation"
        role={mobileOpen ? 'dialog' : undefined}
        aria-modal={mobileOpen ? 'true' : undefined}
      >
        {/* Mobile Overlay Header with Close (X) Icon Button */}
        {mobileOpen && (
          <div className="mobile-overlay-header">
            <div className="mobile-overlay-brand">
              <span className="brand-mark"><Feather size={18} /></span>
              <span>humanize<span className="brand-ai">ai</span></span>
            </div>
            <button
              type="button"
              className="mobile-overlay-close-btn"
              aria-label="Close navigation"
              onClick={closeMobile}
            >
              <X size={22} />
            </button>
          </div>
        )}

        {/* Center-aligned navigation links with >=44x44px touch targets */}
        <div className="nav-links-list">
          <NavLink
            to="/"
            end
            className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
            onClick={closeMobile}
          >
            Home
          </NavLink>
          <NavLink
            to="/studio/text"
            className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
            onClick={closeMobile}
          >
            Text Studio
          </NavLink>
          <NavLink
            to="/studio/document"
            className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
            onClick={closeMobile}
          >
            Document
          </NavLink>
          <NavLink
            to="/studio/media"
            className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
            onClick={closeMobile}
          >
            Audio / Video
          </NavLink>
          <NavLink
            to="/studio/youtube"
            className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
            onClick={closeMobile}
          >
            YouTube
          </NavLink>
        </div>

        {mobileOpen && (
          <div className="mobile-cta-wrap">
            {user ? (
              <div className="mobile-user-card">
                <div className="mobile-user-summary">
                  <span className="user-avatar-circle" aria-hidden="true">
                    {avatarLetter}
                  </span>
                  <div className="mobile-user-meta">
                    <b>{user.full_name}</b>
                    <span>{user.email}</span>
                  </div>
                </div>
                <Link
                  to="/account"
                  className="mobile-login-btn"
                  onClick={closeMobile}
                >
                  Account &amp; Password
                </Link>
                <button
                  type="button"
                  className="mobile-logout-btn"
                  onClick={handleLogout}
                >
                  <LogOut size={16} /> Sign out
                </button>
              </div>
            ) : (
              <div className="mobile-auth-buttons">
                <Link className="mobile-login-btn" to="/login" onClick={closeMobile}>
                  Sign in
                </Link>
                <Link className="mobile-signup-btn" to="/signup" onClick={closeMobile}>
                  Sign up
                </Link>
              </div>
            )}
            <Link className="mobile-cta-btn" to="/studio/text" onClick={closeMobile}>
              Launch Studio <ArrowRight size={16} />
            </Link>
          </div>
        )}
      </nav>

      {/* Desktop CTA & Auth / User Avatar Actions */}
      <div className="nav-actions">
        {!authLoading && user ? (
          <div className="user-menu-wrap" ref={menuRef}>
            <button
              type="button"
              className="user-avatar-btn"
              onClick={() => setMenuOpen((prev) => !prev)}
              aria-expanded={menuOpen}
              aria-haspopup="menu"
              aria-label={`Account menu for ${user.email}`}
              title={user.email}
            >
              <span className="user-avatar-circle" aria-hidden="true">
                {avatarLetter}
              </span>
              <span className="user-avatar-email">{user.full_name || user.username}</span>
              <ChevronDown size={14} className={`user-avatar-chevron ${menuOpen ? 'open' : ''}`} />
            </button>

            {menuOpen && (
              <div className="user-dropdown" role="menu">
                <div className="user-dropdown-header">
                  <span className="user-avatar-circle lg" aria-hidden="true">
                    {avatarLetter}
                  </span>
                  <div className="user-dropdown-identity">
                    <b>{user.full_name}</b>
                    <span>{user.email}</span>
                    <small>@{user.username}</small>
                  </div>
                </div>
                <div className="user-dropdown-stats">
                  <Sparkles size={13} />
                  <span>Saved studio runs: <b>{user.humanize_count ?? 0}</b></span>
                </div>
                <div className="user-dropdown-actions">
                  <Link
                    to="/account"
                    className="user-dropdown-item"
                    role="menuitem"
                    onClick={closeMenu}
                  >
                    Account &amp; Password
                  </Link>
                  <Link
                    to="/studio/text"
                    className="user-dropdown-item"
                    role="menuitem"
                    onClick={closeMenu}
                  >
                    Open Writing Studio
                  </Link>
                  <button
                    type="button"
                    className="user-dropdown-item danger"
                    role="menuitem"
                    onClick={handleLogout}
                  >
                    <LogOut size={14} /> Sign out
                  </button>
                </div>
              </div>
            )}
          </div>
        ) : (
          <>
            <NavLink
              className={({ isActive }) => `nav-login-link ${isActive ? 'active' : ''}`}
              to="/login"
            >
              Sign in
            </NavLink>
            <NavLink
              className={({ isActive }) => `nav-signup-link ${isActive ? 'active' : ''}`}
              to="/signup"
            >
              Sign up
            </NavLink>
          </>
        )}

        <Link className="nav-cta" to="/studio/text">
          Open Studio <ArrowRight size={16} />
        </Link>
      </div>

      {/* Mobile Header Right Controls: Email-initial Avatar (if signed in) + Hamburger */}
      <div className="mobile-right-controls">
        {!authLoading && user && (
          <button
            type="button"
            className="mobile-avatar-pill"
            aria-label={`Signed in as ${user.email}. Open menu`}
            title={user.email}
            onClick={() => setMobileOpen(true)}
          >
            <span className="user-avatar-circle sm" aria-hidden="true">
              {avatarLetter}
            </span>
          </button>
        )}
        <button
          type="button"
          className="mobile-toggle"
          aria-label="Open navigation menu"
          aria-expanded={mobileOpen}
          onClick={() => setMobileOpen(true)}
        >
          <Menu size={22} />
        </button>
      </div>
    </header>
  );
}
