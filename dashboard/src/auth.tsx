import { createContext, type ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { getMe, type Me, setCsrfToken, signIn as apiSignIn, signOut as apiSignOut } from "./account";

interface AuthState {
  /** undefined while checking, null when signed out. */
  user: Me | null | undefined;
  refresh: () => Promise<void>;
  signIn: (email: string, password: string) => Promise<void>;
  /** Sign in with an already-checked session, e.g. after Log in with Telegram. */
  signedIn: (me: Me) => void;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Me | null | undefined>(undefined);

  const apply = useCallback((me: Me | null) => {
    setCsrfToken(me?.csrf_token ?? null);
    setUser(me);
  }, []);

  const refresh = useCallback(async () => {
    try {
      apply((await getMe()).user);
    } catch {
      apply(null);
    }
  }, [apply]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const signIn = useCallback(
    async (email: string, password: string) => {
      apply(await apiSignIn(email, password));
    },
    [apply],
  );

  const signOut = useCallback(async () => {
    try {
      await apiSignOut();
    } finally {
      apply(null);
    }
  }, [apply]);

  return <AuthContext.Provider value={{ user, refresh, signIn, signOut, signedIn: apply }}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth outside AuthProvider");
  return value;
}
