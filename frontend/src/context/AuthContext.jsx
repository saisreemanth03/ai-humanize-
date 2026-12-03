import { createContext, useContext, useEffect, useState, useCallback } from 'react';
import {
  AUTH_TOKEN_KEY,
  getStoredToken,
  loginUser,
  signupUser,
  fetchCurrentUser,
  logoutUser,
  setUserPassword,
  deleteUserAccount
} from '../services/api';

const AuthContext = createContext(null);

function saveToken(token, rememberMe) {
  try {
    localStorage.removeItem(AUTH_TOKEN_KEY);
    sessionStorage.removeItem(AUTH_TOKEN_KEY);
    if (token) {
      if (rememberMe) {
        localStorage.setItem(AUTH_TOKEN_KEY, token);
      } else {
        sessionStorage.setItem(AUTH_TOKEN_KEY, token);
      }
    }
  } catch {
    // Ignore storage errors
  }
}

export function getUserAvatarLetter(user) {
  if (!user) return '';
  if (user.avatar_letter && user.avatar_letter.trim()) {
    return user.avatar_letter.trim().charAt(0).toUpperCase();
  }
  const source = (user.email || user.full_name || user.username || 'U').trim();
  const match = source.match(/[a-zA-Z0-9]/);
  return (match ? match[0] : 'U').toUpperCase();
}

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => getStoredToken());
  const [user, setUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(() => Boolean(getStoredToken()));

  const refreshUser = useCallback(async (activeToken) => {
    const targetToken = activeToken ?? getStoredToken();
    if (!targetToken) {
      setUser(null);
      setAuthLoading(false);
      return null;
    }
    try {
      const profile = await fetchCurrentUser(targetToken);
      setUser(profile);
      setToken(targetToken);
      return profile;
    } catch {
      saveToken('', false);
      setToken('');
      setUser(null);
      return null;
    } finally {
      setAuthLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshUser(token);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const login = useCallback(async ({ identifier, password, rememberMe = false }) => {
    const res = await loginUser({
      identifier,
      password,
      remember_me: rememberMe
    });
    saveToken(res.token, rememberMe);
    setToken(res.token);
    setUser(res.user);
    return res.user;
  }, []);

  const signup = useCallback(async ({ fullName, email, username, password, rememberMe = true }) => {
    const res = await signupUser({
      full_name: fullName,
      email,
      username: username?.trim() || undefined,
      password,
      remember_me: rememberMe
    });
    saveToken(res.token, rememberMe);
    setToken(res.token);
    setUser(res.user);
    return res.user;
  }, []);

  const completeOAuthLogin = useCallback(async (oauthToken, rememberMe = true) => {
    saveToken(oauthToken, rememberMe);
    setToken(oauthToken);
    const profile = await fetchCurrentUser(oauthToken);
    setUser(profile);
    return profile;
  }, []);

  const logout = useCallback(async () => {
    const currentToken = token || getStoredToken();
    try {
      if (currentToken) {
        await logoutUser(currentToken);
      }
    } catch {
      // Clear local session even if backend is unreachable
    } finally {
      saveToken('', false);
      setToken('');
      setUser(null);
    }
  }, [token]);

  const setPassword = useCallback(async ({ currentPassword, newPassword }) => {
    try {
      const updatedUser = await setUserPassword({
        current_password: currentPassword || undefined,
        new_password: newPassword
      });
      setUser(updatedUser);
      return updatedUser;
    } catch (err) {
      if (err?.status === 401) {
        saveToken('', false);
        setToken('');
        setUser(null);
      }
      throw err;
    }
  }, []);

  const deleteAccount = useCallback(async () => {
    try {
      await deleteUserAccount();
    } catch (err) {
      if (err?.status !== 401) {
        throw err;
      }
    }
    saveToken('', false);
    setToken('');
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        authLoading,
        login,
        signup,
        completeOAuthLogin,
        logout,
        setPassword,
        deleteAccount,
        refreshUser
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return ctx;
}
