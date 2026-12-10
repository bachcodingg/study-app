import type { Me } from "../api";
import { useAuth } from "../auth";
import { LinkButton, Page } from "../ui";

export function Home({ me }: { me: Me }) {
  const { signOut } = useAuth();
  return (
    <Page title={`Hello, ${me.first_name}.`}>
      <section className="mb-8 rounded-2xl border border-line bg-white p-5">
        <h2 className="mb-1 font-semibold">Your courses</h2>
        <p className="text-muted">Courses and their questions come next. Nothing to do here yet.</p>
      </section>
      <p className="text-sm text-muted">
        Signed in as {me.email}.{" "}
        <LinkButton className="text-sm" onClick={signOut}>
          Sign out
        </LinkButton>
      </p>
    </Page>
  );
}
