import { createContext, useCallback, useContext, useEffect, useState } from "react";
import {
  clearAuthToken,
  fetchMe,
  fetchOrganizations,
  getAuthToken,
  loginUser,
  logoutUser,
  onboardWorkspace,
  registerAccount,
  setAuthToken,
  setUnauthorizedHandler,
  switchOrganization,
} from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [organization, setOrganization] = useState(null);
  const [organizations, setOrganizations] = useState([]);
  const [loading, setLoading] = useState(true);

  const clearSessionState = useCallback(() => {
    clearAuthToken();
    setUser(null);
    setOrganization(null);
    setOrganizations([]);
  }, []);

  const refreshAuth = useCallback(async () => {
    const token = getAuthToken();
    if (!token) {
      clearSessionState();
      setLoading(false);
      return null;
    }
    try {
      const me = await fetchMe();
      setUser(me.user);
      setOrganization(me.organization);
      setOrganizations(me.organizations || (me.organization ? [me.organization] : []));
      return me;
    } catch {
      clearSessionState();
      return null;
    } finally {
      setLoading(false);
    }
  }, [clearSessionState]);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      clearSessionState();
      setLoading(false);
    });
    refreshAuth();
    return () => setUnauthorizedHandler(null);
  }, [clearSessionState, refreshAuth]);

  const login = useCallback(async ({ email, password, remember_me = true }) => {
    const res = await loginUser({ email, password, remember_me });
    setAuthToken(res.access_token, remember_me);
    setUser(res.user);
    setOrganization(res.organization);
    try {
      const orgs = await fetchOrganizations();
      setOrganizations(Array.isArray(orgs) && orgs.length ? orgs : [res.organization]);
    } catch {
      setOrganizations(res.organization ? [res.organization] : []);
    }
    return res;
  }, []);

  const onboard = useCallback(async (payload) => {
    const res = await onboardWorkspace(payload);
    setAuthToken(res.access_token, true);
    setUser(res.user);
    setOrganization(res.organization);
    try {
      const orgs = await fetchOrganizations();
      setOrganizations(Array.isArray(orgs) && orgs.length ? orgs : [res.organization]);
    } catch {
      setOrganizations(res.organization ? [res.organization] : []);
    }
    return res;
  }, []);

  const register = useCallback(async (payload) => {
    const res = await registerAccount(payload);
    setAuthToken(res.access_token, payload.remember_me ?? true);
    setUser(res.user);
    setOrganization(res.organization);
    setOrganizations(res.organization ? [res.organization] : []);
    return res;
  }, []);

  const logout = useCallback(async () => {
    try {
      if (getAuthToken()) {
        await logoutUser();
      }
    } catch {
      // Clear local session cleanly even if backend token already expired.
    } finally {
      clearSessionState();
    }
  }, [clearSessionState]);

  const switchOrg = useCallback(async (organizationId) => {
    const switched = await switchOrganization(organizationId);
    try {
      const me = await fetchMe();
      setUser(me.user);
      setOrganization(me.organization);
      setOrganizations(me.organizations || [switched]);
      return me.organization;
    } catch {
      setOrganization(switched);
      return switched;
    }
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        organization,
        organizations,
        loading,
        isAuthenticated: Boolean(user),
        login,
        onboard,
        register,
        logout,
        switchOrg,
        refreshAuth,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside an AuthProvider");
  }
  return ctx;
}
