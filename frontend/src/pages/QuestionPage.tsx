import { useState } from "react";
import { useParams } from "react-router-dom";
import type { Question, Scheme } from "../api";
import { Rich, RichInline } from "../Rich";
import { Button, Loading, marksAndMinutes, Page, Problem } from "../ui";
import { useApi } from "../useApi";

/**
 * A question to solve on paper. The marking scheme is fetched only when asked for, so the
 * solution is never on the screen, or in the page, before that.
 */
export function QuestionPage() {
  const { slug = "" } = useParams();
  const question = useApi<Question>(`/questions/${encodeURIComponent(slug)}`);
  // Keyed by question, so opening another question hides the scheme again.
  const [schemeFor, setSchemeFor] = useState<string | null>(null);

  if (question.status !== "ok") {
    return (
      <Page title="Question" back={{ to: "/", label: "Courses" }}>
        {question.status === "loading" ? <Loading /> : <Problem error={question.error} />}
      </Page>
    );
  }

  const q = question.data;
  return (
    <Page title={q.title} back={{ to: `/courses/${q.course.code}`, label: q.course.name }}>
      <p className="mb-5 text-sm text-muted">
        {marksAndMinutes(q.points, q.minutes)} · {q.skill.name}
      </p>
      <section aria-label="Question" className="mb-8 rounded-2xl border border-line bg-white p-5 text-[1.05rem]">
        <Rich text={q.body_md} />
      </section>
      {schemeFor === q.slug ? (
        <SchemeView slug={q.slug} />
      ) : (
        <>
          <p className="mb-5 text-muted">
            Solve it on paper, as in the exam. Then compare your work with the marking scheme, step by step.
          </p>
          <Button onClick={() => setSchemeFor(q.slug)}>Show the marking scheme</Button>
        </>
      )}
    </Page>
  );
}

function SchemeView({ slug }: { slug: string }) {
  const scheme = useApi<Scheme>(`/questions/${encodeURIComponent(slug)}/scheme`);
  if (scheme.status === "loading") return <Loading />;
  if (scheme.status === "error") return <Problem error={scheme.error} />;
  const { criteria, solution_md } = scheme.data;
  return (
    <>
      <section aria-labelledby="scheme" className="mb-8">
        <h2 id="scheme" className="mb-1 font-semibold">
          Marking scheme
        </h2>
        <p className="mb-4 text-sm text-muted">Each step earns all its marks or none. After a mistake, later steps still count if they are right for your values, except a final answer.</p>
        <ol className="space-y-3">
          {criteria.map((c) => (
            <li key={c.key} className="rounded-2xl border border-line bg-white p-4">
              <div className="mb-1.5 flex items-baseline justify-between gap-3 text-sm">
                <span className="font-semibold">
                  Step {c.key}
                  {c.final && <span className="ml-2 font-normal text-muted">final answer</span>}
                </span>
                <span className="shrink-0 text-muted">
                  {c.points} {c.points === 1 ? "mark" : "marks"}
                </span>
              </div>
              <p className="leading-relaxed">
                <RichInline text={c.text} />
              </p>
              {c.alternatives.length > 0 && (
                <div className="mt-2 text-sm text-muted">
                  Also accepted:
                  <ul className="mt-1 list-disc space-y-1 pl-5">
                    {c.alternatives.map((alt) => (
                      <li key={alt}>
                        <RichInline text={alt} />
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              <p className="mt-2 text-xs text-muted">{c.skill.name}</p>
            </li>
          ))}
        </ol>
      </section>
      <section aria-labelledby="solution">
        <h2 id="solution" className="mb-3 font-semibold">
          Worked solution
        </h2>
        <div className="rounded-2xl border border-line bg-white p-5">
          <Rich text={solution_md} />
        </div>
      </section>
    </>
  );
}
