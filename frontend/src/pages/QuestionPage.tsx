import { useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, ApiError, type Attempt, type AttemptSummary, type Question } from "../api";
import { Rich } from "../Rich";
import { Button, ErrorText, Loading, marksAndMinutes, Page, Problem } from "../ui";
import { useApi } from "../useApi";

/**
 * A question to solve on paper. The scheme and the solution are not in this page at all;
 * they come with the attempt, once it is handed in.
 */
export function QuestionPage() {
  const { slug = "" } = useParams();
  const question = useApi<Question>(`/questions/${encodeURIComponent(slug)}`);

  if (question.status !== "ok") {
    return (
      <Page title="Question" back={{ to: "/", label: "Courses" }}>
        {question.status === "loading" ? <Loading /> : <Problem error={question.error} />}
      </Page>
    );
  }

  const q = question.data;
  const unfinished = q.attempts.find((a) => a.status !== "marked");
  const done = q.attempts.filter((a) => a.status === "marked");
  return (
    <Page title={q.title} back={{ to: `/courses/${q.course.code}`, label: q.course.name }}>
      <p className="mb-5 text-sm text-muted">
        {marksAndMinutes(q.points, q.minutes)} · {q.skill.name}
      </p>
      <QuestionText text={q.body_md} />
      {unfinished ? (
        <Link
          to={`/attempts/${unfinished.id}`}
          className="block w-full rounded-xl bg-accent px-4 py-3 text-center text-base font-semibold text-white hover:bg-accent/90"
        >
          Continue your answer
        </Link>
      ) : (
        <StartButton slug={q.slug} label="Start">
          Solve it on paper, as in the exam. Then photograph your page and hand it in.
        </StartButton>
      )}
      {done.length > 0 && <PastAttempts attempts={done} />}
    </Page>
  );
}

export function QuestionText({ text }: { text: string }) {
  return (
    <section aria-label="Question" className="mb-8 rounded-2xl border border-line bg-white p-5 text-[1.05rem]">
      <Rich text={text} />
    </section>
  );
}

/** Starts an attempt (or finds the open one) and opens it. */
export function StartButton({ slug, label, children }: { slug: string; label: string; children?: ReactNode }) {
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function start() {
    setBusy(true);
    setError("");
    try {
      const attempt = await api<Attempt>("/attempts", { method: "POST", json: { question: slug } });
      navigate(`/attempts/${attempt.id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong. Try again.");
      setBusy(false);
    }
  }
  return (
    <>
      {children && <p className="mb-5 text-muted">{children}</p>}
      <ErrorText>{error}</ErrorText>
      <Button onClick={start} disabled={busy}>
        {label}
      </Button>
    </>
  );
}

function PastAttempts({ attempts }: { attempts: AttemptSummary[] }) {
  return (
    <section aria-labelledby="past" className="mt-10">
      <h2 id="past" className="mb-2 text-sm font-semibold text-muted">
        Your earlier answers
      </h2>
      <ul className="divide-y divide-line overflow-hidden rounded-2xl border border-line bg-white">
        {attempts.map((a) => (
          <li key={a.id}>
            <Link to={`/attempts/${a.id}`} className="flex min-h-12 items-center justify-between px-5 py-3 hover:bg-accent-soft/40">
              <span>
                {a.score} of {a.max_score} marks
              </span>
              <span className="text-sm text-muted">{new Date(a.started_at).toLocaleDateString()}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
