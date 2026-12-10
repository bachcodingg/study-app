import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, ApiError, type Me } from "../api";
import { useAuth } from "../auth";
import { Button, ErrorText, Page } from "../ui";
import { clearPendingSignIn } from "./SignIn";

/** The page the emailed link opens. It waits for a tap: mail scanners open links too,
 *  and must not use up the sign-in. */
export function SignInLink({ token, onDone }: { token: string; onDone: () => void }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const { setMe } = useAuth();
  const navigate = useNavigate();

  async function signIn() {
    setBusy(true);
    setError("");
    try {
      const r = await api<{ user: Me }>("/auth/verify", { method: "POST", json: { token } });
      clearPendingSignIn();
      setMe(r.user);
      navigate(r.user.needs_welcome ? "/welcome" : "/", { replace: true });
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Try again.");
      setBusy(false);
    }
  }

  return (
    <Page title="Sign in to Rehearse">
      <p className="mb-6 text-muted">Tap the button to sign in on this device.</p>
      <ErrorText>{error}</ErrorText>
      {error ? (
        <Link
          to="/sign-in"
          onClick={onDone}
          className="block text-center font-medium text-accent underline underline-offset-4"
        >
          Ask for a new email
        </Link>
      ) : (
        <Button onClick={signIn} disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </Button>
      )}
    </Page>
  );
}
