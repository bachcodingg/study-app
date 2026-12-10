import { Link, useParams } from "react-router-dom";
import type { CourseDetail, QuestionSummary } from "../api";
import { Loading, marksAndMinutes, Page, Problem } from "../ui";
import { useApi } from "../useApi";

/** The questions of a course, under the skills they test, in the course's order. */
export function Course() {
  const { code = "" } = useParams();
  const course = useApi<CourseDetail>(`/courses/${encodeURIComponent(code)}`);
  const questions = useApi<QuestionSummary[]>(`/courses/${encodeURIComponent(code)}/questions`);
  const back = { to: "/", label: "Courses" };

  if (course.status === "error") {
    return (
      <Page title="Course" back={back}>
        <Problem error={course.error} />
      </Page>
    );
  }
  if (course.status === "loading") {
    return (
      <Page title="Course" back={back}>
        <Loading />
      </Page>
    );
  }

  const { name, description, skills } = course.data;
  return (
    <Page title={name} back={back}>
      <p className="mb-8 text-muted">{description}</p>
      {questions.status === "loading" && <Loading />}
      {questions.status === "error" && <Problem error={questions.error} />}
      {questions.status === "ok" && (
        <div className="space-y-8">
          {skills.map((skill) => {
            const mine = questions.data.filter((q) => q.skill.code === skill.code);
            if (mine.length === 0) return null;
            return (
              <section key={skill.code} aria-labelledby={`skill-${skill.code}`}>
                <h2 id={`skill-${skill.code}`} className="mb-2 text-sm font-semibold text-muted">
                  {skill.name}
                </h2>
                <ul className="divide-y divide-line overflow-hidden rounded-2xl border border-line bg-white">
                  {mine.map((q) => (
                    <li key={q.slug}>
                      <Link
                        to={`/questions/${q.slug}`}
                        className="flex min-h-14 items-center justify-between gap-4 px-5 py-3 hover:bg-accent-soft/40 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-accent"
                      >
                        <span className="font-medium">{q.title}</span>
                        <span className="shrink-0 text-sm text-muted">{marksAndMinutes(q.points, q.minutes)}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </section>
            );
          })}
          {questions.data.length === 0 && <p className="text-muted">No questions in this course yet.</p>}
        </div>
      )}
    </Page>
  );
}
