import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, ApiError, type Attempt, type MarkOut } from "../api";
import { shrink } from "../photo";
import { RichInline } from "../Rich";
import { RULES, Solution, StepCard } from "../Scheme";
import { Button, ErrorText, LinkButton, Loading, Page, Problem } from "../ui";
import { QuestionText, StartButton } from "./QuestionPage";

const POLL_MS = 2000;

function message(e: unknown): string {
  return e instanceof ApiError ? e.message : "Something went wrong. Try again.";
}

/** One answer, from the first photo to the marks. */
export function AttemptPage() {
  const { id = "" } = useParams();
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const [loadError, setLoadError] = useState<ApiError | null>(null);

  const load = useCallback(async () => {
    try {
      setAttempt(await api<Attempt>(`/attempts/${encodeURIComponent(id)}`));
    } catch (e) {
      setLoadError(e instanceof ApiError ? e : new ApiError(0, message(e)));
    }
  }, [id]);

  useEffect(() => {
    setAttempt(null);
    setLoadError(null);
    void load();
  }, [load]);

  // While the model marks it, ask again every two seconds.
  useEffect(() => {
    if (attempt?.status !== "marking") return;
    const timer = window.setTimeout(load, POLL_MS);
    return () => window.clearTimeout(timer);
  }, [attempt, load]);

  if (!attempt) {
    return (
      <Page title="Your answer" back={{ to: "/", label: "Courses" }}>
        {loadError ? <Problem error={loadError} /> : <Loading />}
      </Page>
    );
  }

  const q = attempt.question;
  return (
    <Page title={q.title} back={{ to: `/questions/${q.slug}`, label: "Question" }}>
      {attempt.status === "open" && <Solving attempt={attempt} onChange={setAttempt} />}
      {attempt.status === "marking" && <Marking attempt={attempt} />}
      {attempt.status === "self" && <MarkYourself attempt={attempt} onChange={setAttempt} />}
      {attempt.status === "marked" && <Result attempt={attempt} />}
    </Page>
  );
}

// ---------------------------------------------------------------------------------------- open

function Solving({ attempt, onChange }: { attempt: Attempt; onChange: (a: Attempt) => void }) {
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const base = `/attempts/${attempt.id}`;

  async function act(label: string, run: () => Promise<Attempt>) {
    setBusy(label);
    setError("");
    try {
      onChange(await run());
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy("");
    }
  }

  async function addPhoto(file: File) {
    await act("Adding the photo…", async () => {
      const image = await shrink(file);
      return api<Attempt>(`${base}/photos`, {
        method: "POST",
        body: image,
        headers: { "Content-Type": image.type || "image/jpeg" },
      });
    });
    if (input.current) input.current.value = "";
  }

  const hasPhoto = attempt.photos.length > 0;
  const full = attempt.photos.length >= 4;
  return (
    <>
      <QuestionText text={attempt.question.body_md} />
      <Timer startedAt={attempt.started_at} minutes={attempt.question.minutes} />

      <section aria-labelledby="pages" className="mb-6">
        <h2 id="pages" className="mb-3 font-semibold">
          Your answer
        </h2>
        <Photos attempt={attempt} onRemove={(photoId) => act("Removing…", () => api<Attempt>(`${base}/photos/${photoId}`, { method: "DELETE" }))} />
        {!full && (
          <label className="mt-3 flex min-h-12 w-full cursor-pointer items-center justify-center rounded-xl border-2 border-dashed border-accent/40 bg-white px-4 py-3 font-semibold text-accent hover:border-accent focus-within:outline-2 focus-within:outline-accent">
            {hasPhoto ? "Add another page" : "Photograph your answer"}
            <input
              ref={input}
              type="file"
              accept="image/*"
              capture="environment"
              className="sr-only"
              disabled={!!busy}
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) void addPhoto(file);
              }}
            />
          </label>
        )}
        <p className="mt-2 text-sm text-muted">Lay the page flat in good light, with all of it in the picture.</p>
      </section>

      <ErrorText>{error}</ErrorText>
      {busy && (
        <p className="mb-4 text-muted" aria-live="polite">
          {busy}
        </p>
      )}
      <Button disabled={!hasPhoto || !!busy} onClick={() => act("Handing in…", () => api<Attempt>(`${base}/submit`, { method: "POST", json: {} }))}>
        {attempt.model_marks ? "Hand in for marking" : "Hand in and mark it yourself"}
      </Button>
      <p className="mt-4 text-center">
        <LinkButton className="text-sm" disabled={!!busy} onClick={() => act("Handing in…", () => api<Attempt>(`${base}/submit`, { method: "POST", json: { mark_myself: true } }))}>
          {hasPhoto ? "Mark it myself" : "Mark it myself without a photo"}
        </LinkButton>
      </p>
    </>
  );
}

function Timer({ startedAt, minutes }: { startedAt: string; minutes: number }) {
  const [shown, setShown] = useState(false);
  const [nowMs, setNowMs] = useState(() => Date.now());
  useEffect(() => {
    if (!shown) return;
    const timer = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [shown]);
  const seconds = Math.max(0, Math.floor((nowMs - new Date(startedAt).getTime()) / 1000));
  const clock = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
  return (
    <p className="mb-6 text-sm text-muted">
      {shown ? (
        <>
          <span className="font-semibold tabular-nums text-ink">{clock}</span> of about {minutes} min ·{" "}
          <LinkButton className="text-sm" onClick={() => setShown(false)}>
            Hide time
          </LinkButton>
        </>
      ) : (
        <LinkButton className="text-sm" onClick={() => setShown(true)}>
          Show time
        </LinkButton>
      )}
    </p>
  );
}

function Photos({ attempt, onRemove }: { attempt: Attempt; onRemove?: (photoId: string) => void }) {
  if (attempt.photos.length === 0) return null;
  return (
    <ul className="grid grid-cols-2 gap-3">
      {attempt.photos.map((photo, i) => (
        <li key={photo.id} className="overflow-hidden rounded-xl border border-line bg-white">
          <a href={`/api/v1/attempts/${attempt.id}/photos/${photo.id}`} target="_blank" rel="noreferrer">
            <img src={`/api/v1/attempts/${attempt.id}/photos/${photo.id}`} alt={`Page ${i + 1} of your answer`} className="aspect-[3/4] w-full object-cover" />
          </a>
          <div className="p-2 text-sm">
            {photo.warnings.map((w) => (
              <p key={w} className="mb-1 text-amber-800">
                <span aria-hidden="true">⚠ </span>
                {w}
              </p>
            ))}
            {onRemove && (
              <LinkButton className="text-sm" onClick={() => onRemove(photo.id)} aria-label={`Remove page ${i + 1}`}>
                Remove
              </LinkButton>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}

// ------------------------------------------------------------------------------------- marking

function Marking({ attempt }: { attempt: Attempt }) {
  return (
    <>
      <p className="mb-6 text-lg" aria-live="polite" aria-busy="true">
        Marking your answer, step by step. This usually takes under a minute.
      </p>
      <Photos attempt={attempt} />
    </>
  );
}

// ---------------------------------------------------------------------------------------- self

const WHY_YOU_MARK: Record<string, string> = {
  off: "Automatic marking is not switched on yet, so you mark your answer yourself.",
  "no-photo": "Without a photo, you mark your answer yourself.",
  failed: "The automatic marking did not work this time, so mark your answer yourself.",
  budget: "This month's automatic marking is used up, so mark your answer yourself.",
};

function MarkYourself({ attempt, onChange }: { attempt: Attempt; onChange: (a: Attempt) => void }) {
  const scheme = attempt.scheme!;
  const [verdicts, setVerdicts] = useState<Record<string, "yes" | "no">>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const complete = scheme.criteria.every((c) => verdicts[c.key]);

  async function save() {
    setBusy(true);
    setError("");
    try {
      onChange(await api<Attempt>(`/attempts/${attempt.id}/self-marks`, { method: "POST", json: { verdicts } }));
    } catch (e) {
      setError(message(e));
      setBusy(false);
    }
  }

  return (
    <>
      <p className="mb-2">{(attempt.self_reason && WHY_YOU_MARK[attempt.self_reason]) || "Mark your answer against the scheme."}</p>
      <p className="mb-6 text-sm text-muted">For each step: does your page earn it? {RULES}</p>
      <div className="mb-6">
        <Photos attempt={attempt} />
      </div>
      <ol className="mb-6 space-y-3">
        {scheme.criteria.map((c) => (
          <StepCard key={c.key} c={c}>
            <div role="radiogroup" aria-label={`Step ${c.key}`} className="mt-3 grid grid-cols-2 gap-2">
              {(["yes", "no"] as const).map((v) => {
                const on = verdicts[c.key] === v;
                return (
                  <button
                    key={v}
                    type="button"
                    role="radio"
                    aria-checked={on}
                    onClick={() => setVerdicts({ ...verdicts, [c.key]: v })}
                    className={`min-h-11 rounded-xl border px-3 font-semibold ${
                      on ? (v === "yes" ? "border-emerald-700 bg-emerald-50 text-emerald-800" : "border-amber-700 bg-amber-50 text-amber-800") : "border-line text-muted hover:border-accent"
                    }`}
                  >
                    {v === "yes" ? "✓ Earned" : "✗ Not earned"}
                  </button>
                );
              })}
            </div>
          </StepCard>
        ))}
      </ol>
      <ErrorText>{error}</ErrorText>
      <Button disabled={!complete || busy} onClick={save}>
        Save my marks
      </Button>
      <div className="mt-10">
        <Solution text={scheme.solution_md} />
      </div>
    </>
  );
}

// -------------------------------------------------------------------------------------- result

const ERROR_TYPES: Record<string, string> = {
  "set-up": "Setting up",
  rule: "Rule or formula",
  algebra: "Algebra",
  arithmetic: "Arithmetic",
  missing: "Not done",
  other: "Other",
};

function Verdict({ mark }: { mark: MarkOut }) {
  const look = {
    yes: { symbol: "✓", text: "Earned", tone: "text-emerald-800" },
    no: { symbol: "✗", text: "Not earned", tone: "text-amber-800" },
    unreadable: { symbol: "?", text: "Could not be read", tone: "text-amber-800" },
  }[mark.verdict];
  return (
    <span className={`font-semibold ${look.tone}`}>
      <span aria-hidden="true">{look.symbol} </span>
      {look.text} · {mark.earned}/{mark.points}
    </span>
  );
}

function Result({ attempt }: { attempt: Attempt }) {
  const scheme = attempt.scheme!;
  const marks = new Map((attempt.marks ?? []).map((m) => [m.key, m]));
  return (
    <>
      <section aria-labelledby="score" className="mb-6 rounded-2xl border border-line bg-white p-5">
        <h2 id="score" className="text-3xl font-semibold">
          {attempt.score} of {attempt.max_score}
        </h2>
        <p className="text-muted">
          marks · marked {attempt.marker === "model" ? "by the model" : "by you"}
          {attempt.seen_before ? " · you had seen the scheme before" : ""}
        </p>
      </section>
      {attempt.please_check && (
        <p role="status" className="mb-6 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
          <span aria-hidden="true">⚠ </span>
          Please check the final answer: a check by code does not agree with the mark it got.
          {attempt.final_answer && ` The model read your answer as ${attempt.final_answer.join(", ")}.`}
        </p>
      )}
      <ol className="mb-8 space-y-3">
        {scheme.criteria.map((c) => {
          const mark = marks.get(c.key);
          return (
            <StepCard key={c.key} c={c} aside={mark && <Verdict mark={mark} />}>
              {mark?.quote && (
                <p className="mt-2 text-sm">
                  <span className="text-muted">Your page: </span>
                  <RichInline text={mark.quote} />
                </p>
              )}
              {mark && mark.verdict !== "yes" && mark.reason && <p className="mt-1 text-sm text-muted">{mark.reason}</p>}
              {mark?.error_type && <p className="mt-1 text-sm text-muted">Kind of mistake: {ERROR_TYPES[mark.error_type] ?? mark.error_type}</p>}
            </StepCard>
          );
        })}
      </ol>
      <Solution text={scheme.solution_md} />
      <StartButton slug={attempt.question.slug} label="Try it again" />
      <p className="mt-4 text-center">
        <Link to={`/courses/${attempt.question.course.code}`} className="font-medium text-accent underline underline-offset-4">
          Back to {attempt.question.course.name}
        </Link>
      </p>
    </>
  );
}
