
import React, { createContext, useContext, useEffect, useState } from 'react';
import {
  apiRequest,
  clearStoredAuth,
  getStoredToken,
  getStoredUserRaw,
  setStoredAuth,
} from '../services/api';
import { User } from '../types';

interface RegisterStudentPayload {
  email: string;
  username: string;
  full_name: string;
  password: string;
  roll_number: string;
  degree: string;
  department: string;
  semester: string;
}

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (identifier: string, password: string) => Promise<User>;
  registerStudent: (payload: RegisterStudentPayload) => Promise<User>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

const validatePassword = (password: string) => {
  return (
    password.length >= 8 &&
    /[A-Z]/.test(password) &&
    /[a-z]/.test(password) &&
    /[0-9]/.test(password) &&
    /[@#$%&*!_]/.test(password)
  );
};

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(() => {
    const raw = getStoredUserRaw();

    if (!raw) return null;

    try {
      return JSON.parse(raw);
    } catch {
      return null;
    }
  });

  const [loading, setLoading] = useState(true);

  const refreshUser = async () => {
    const token = getStoredToken();

    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }

    try {
      const me = await apiRequest<User>('/api/auth/me');
      setUser(me);
      setStoredAuth(token, JSON.stringify(me));
    } catch {
      setUser(null);
      clearStoredAuth();
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refreshUser();
  }, []);

  const login = async (identifier: string, password: string): Promise<User> => {
    if (!identifier.trim() || !password) {
      throw new Error('Enter your email or username and password.');
    }

    const res = await apiRequest<{ access_token: string; user: User }>(
      '/api/auth/login',
      {
        method: 'POST',
        body: JSON.stringify({
          identifier: identifier.trim(),
          password,
        }),
      }
    );

    setStoredAuth(res.access_token, JSON.stringify(res.user));
    setUser(res.user);

    return res.user;
  };

  const registerStudent = async (
    payload: RegisterStudentPayload
  ): Promise<User> => {
    if (!validatePassword(payload.password)) {
      throw new Error(
        'Password must contain at least 8 characters, one uppercase letter, one lowercase letter, one number, and one special character (@ # $ % & * ! _).'
      );
    }

    // Registration creates the account only.
    // The student must sign in separately.
    const registeredUser = await apiRequest<User>('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    });

    return registeredUser;
  };

  const logout = async () => {
    try {
      await apiRequest('/api/auth/logout', { method: 'POST' });
    } catch {
      // Ignore network error on logout
    } finally {
      clearStoredAuth();
      setUser(null);
    }
  };

  return (
    <AuthContext.Provider
      value={{ user, loading, login, registerStudent, logout, refreshUser }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth() {
  const ctx = useContext(AuthContext);

  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider');
  }

  return ctx;
}
