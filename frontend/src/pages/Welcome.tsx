import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api, ApiError, type Me } from "../api";
import { useAuth } from "../auth";
import { Button, ErrorText, Field, Page } from "../ui";

function deviceTimezone(): string | undefined {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || undefined;
  } catch {
    return undefined;
  }
}

export function Welcome({ me }: { me: Me }) {
  const [name, setName] = useState(me.first_name ?? "");
  const [adult, setAdult] = useState(me.adult_confirmed);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const { setMe } = useAuth();
  const navigate = useNavigate();

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const updated = await api<Me>("/me", {
        method: "PATCH",
        json: { first_name: name, adult: true, timezone: deviceTimezone() },
      });
      setMe(updated);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Try again.");
      setBusy(false);
    }
  }

  return (
    <Page title="Welcome">
      <form onSubmit={submit} noValidate>
        <Field
          label="First name"
          hint="Only used to greet you. Never sent to the AI."
          name="given-name"
          autoComplete="given-name"
          maxLength={40}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <label className="mb-6 flex items-start gap-3">
          <input
            type="checkbox"
            className="mt-1 size-5 accent-accent"
            checked={adult}
            onChange={(e) => setAdult(e.target.checked)}
          />
          <span>I am 18 or older.</span>
        </label>
        <ErrorText>{error}</ErrorText>
        <Button type="submit" disabled={busy || !name.trim() || !adult}>
          {busy ? "Saving…" : "Continue"}
        </Button>
      </form>
    </Page>
  );
}
