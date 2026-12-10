import { Link } from "react-router-dom";
import type { Course, Me } from "../api";
import { useAuth } from "../auth";
import { LinkButton, Loading, Page, Problem } from "../ui";
import { useApi } from "../useApi";

export function Home({ me }: { me: Me }) {
  const { signOut } = useAuth();
  const courses = useApi<Course[]>("/courses");
  return (
    <Page title={`Hello, ${me.first_name}.`}>
      <section className="mb-8">
        <h2 className="mb-3 font-semibold">Courses</h2>
        {courses.status === "loading" && <Loading />}
        {courses.status === "error" && <Problem error={courses.error} />}
        {courses.status === "ok" && courses.data.length === 0 && <p className="text-muted">No courses yet.</p>}
        {courses.status === "ok" && (
          <ul className="space-y-3">
            {courses.data.map((course) => (
              <li key={course.code}>
                <Link
                  to={`/courses/${course.code}`}
                  className="block rounded-2xl border border-line bg-white p-5 transition hover:border-accent focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
                >
                  <span className="mb-1 block font-semibold">{course.name}</span>
                  <span className="block text-sm text-muted">{course.description}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
      <p className="mt-auto text-sm text-muted">
        Signed in as {me.email}.{" "}
        <LinkButton className="text-sm" onClick={signOut}>
          Sign out
        </LinkButton>
      </p>
    </Page>
  );
}
