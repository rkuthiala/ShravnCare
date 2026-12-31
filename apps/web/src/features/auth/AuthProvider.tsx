import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import {
  apiClient,
  setAccessToken,
  setUnauthorizedHandler,
  type OtpVerifyResponse,
} from "../../api/client";

export interface AuthSession {
  userId: string;
  tenantId: string | null;
  operatorId?: string | null;
  roles: string[];
  refreshToken: string;
}

interface AuthContextValue {
  session: AuthSession | null;
  isAuthenticated: boolean;
  completeOtpLogin: (resp: OtpVerifyResponse) => void;
  logout: () => Promise<void>;
  hasAnyRole: (allowed: readonly string[]) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({
  children,
  initialSession = null,
}: {
  children: ReactNode;
  initialSession?: AuthSession | null;
}) {
  const [session, setSession] = useState<AuthSession | null>(initialSession);
  const navigate = useNavigate();
  const qc = useQueryClient();

  const clearSession = useCallback(() => {
    setAccessToken(null);
    qc.clear();
    setSession(null);
    navigate("/login", { replace: true });
  }, [navigate, qc]);

  useEffect(() => {
    setUnauthorizedHandler(clearSession);
    return () => setUnauthorizedHandler(null);
  }, [clearSession]);

  const completeOtpLogin = useCallback(
    (resp: OtpVerifyResponse) => {
      if (session?.tenantId && session.tenantId !== resp.tenant_id) {
        qc.clear();
      }
      setAccessToken(resp.access_token);
      setSession({
        userId: resp.user_id,
        tenantId: resp.tenant_id,
        roles: resp.roles,
        refreshToken: resp.refresh_token,
      });
    },
    [qc, session?.tenantId]
  );

  const logout = useCallback(async () => {
    const rt = session?.refreshToken;
    try {
      if (rt) {
        await apiClient.logout(rt);
      }
    } catch {
      // clear local state even if token already expired
    } finally {
      clearSession();
    }
  }, [session, clearSession]);

  const hasAnyRole = useCallback(
    (allowed: readonly string[]) => {
      if (!session) return false;
      return session.roles.some((r) => allowed.includes(r));
    },
    [session]
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      session,
      isAuthenticated: session !== null,
      completeOtpLogin,
      logout,
      hasAnyRole,
    }),
    [session, completeOtpLogin, logout, hasAnyRole]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return ctx;
}

export function useOptionalTenantId(): string {
  const ctx = useContext(AuthContext);
  return ctx?.session?.tenantId ?? "none";
}
