import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api, ApiError, type Me } from "../api";
import { useAuth } from "../auth";
import { Button, ErrorText, Field, LinkButton, Page } from "../ui";

const PENDING = "rehearse.sign-in";

type Pending = { email: string; requestId: string };

function loadPending(): Pending | null {
  try {
    return JSON.parse(sessionStorage.getItem(PENDING) ?? "null");
  } catch {
    return null;
  }
}

function savePending(p: Pending | null) {
  try {
    if (p) sessionStorage.setItem(PENDING, JSON.stringify(p));
    else sessionStorage.removeItem(PENDING);
  } catch {
    /* private mode */
  }
}

export function clearPendingSignIn() {
  savePending(null);
}

/** Email first; then the code from the email, unless the link is opened instead. */
export function SignIn() {
  const [pending, setPending] = useState<Pending | null>(loadPending);
  return pending ? (
    <CodeStep
      pending={pending}
      onRestart={() => {
        savePending(null);
        setPending(null);
      }}
    />
  ) : (
    <EmailStep
      onSent={(p) => {
        savePending(p);
        setPending(p);
      }}
    />
  );
}

function EmailStep({ onSent }: { onSent: (p: Pending) => void }) {
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const r = await api<{ request_id: string }>("/auth/link", { method: "POST", json: { email } });
      onSent({ email: email.trim().toLowerCase(), requestId: r.request_id });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Page title="Sign in or create an account">
      <p className="mb-6 text-muted">We email you a link and a code. No password needed.</p>
      <form onSubmit={submit} noValidate>
        <Field
          label="Email"
          type="email"
          name="email"
          autoComplete="email"
          inputMode="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <ErrorText>{error}</ErrorText>
        <Button type="submit" disabled={busy || !email.trim()}>
          {busy ? "Sending…" : "Email me a sign-in link"}
        </Button>
      </form>
      <p className="mt-6 text-sm text-muted">For students aged 18 and over.</p>
    </Page>
  );
}

function CodeStep({ pending, onRestart }: { pending: Pending; onRestart: () => void }) {
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const { setMe } = useAuth();
  const navigate = useNavigate();

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const r = await api<{ user: Me }>("/auth/verify", {
        method: "POST",
        json: { request_id: pending.requestId, code },
      });
      savePending(null);
      setMe(r.user);
      navigate(r.user.needs_welcome ? "/welcome" : "/", { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Page title="Check your email">
      <p className="mb-6 text-muted">
        We sent a link and a code to <strong className="text-ink">{pending.email}</strong>. Open the link on
        this device, or type the code here.
      </p>
      <form onSubmit={submit} noValidate>
        <Field
          label="Code"
          name="code"
          autoComplete="one-time-code"
          inputMode="numeric"
          placeholder="123 456"
          maxLength={7}
          value={code}
          onChange={(e) => setCode(e.target.value)}
        />
        <ErrorText>{error}</ErrorText>
        <Button type="submit" disabled={busy || code.replace(/\D/g, "").length !== 6}>
          {busy ? "Signing in…" : "Sign in"}
        </Button>
      </form>
      <p className="mt-6 text-sm text-muted">
        No email after a minute? Look in spam, or{" "}
        <LinkButton className="text-sm" onClick={onRestart}>
          use another address
        </LinkButton>
        .
      </p>
    </Page>
  );
}
