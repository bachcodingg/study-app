import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, type Me } from "./api";

type Auth =
  | { status: "loading"; me: null }
  | { status: "signed-out"; me: null }
  | { status: "signed-in"; me: Me };

type AuthContext = Auth & {
  setMe: (me: Me) => void;
  signOut: () => Promise<void>;
};

const Ctx = createContext<AuthContext | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [auth, setAuth] = useState<Auth>({ status: "loading", me: null });

  useEffect(() => {
    api<Me>("/me")
      .then((me) => setAuth({ status: "signed-in", me }))
      .catch(() => setAuth({ status: "signed-out", me: null }));
  }, []);

  const setMe = useCallback((me: Me) => setAuth({ status: "signed-in", me }), []);
  const signOut = useCallback(async () => {
    await api("/auth/logout", { method: "POST" }).catch(() => undefined);
    setAuth({ status: "signed-out", me: null });
  }, []);

  return <Ctx.Provider value={{ ...auth, setMe, signOut }}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthContext {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}
