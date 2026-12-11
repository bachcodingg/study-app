import { lazy, Suspense, useEffect, useState } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth";
import { Course } from "./pages/Course";
import { Home } from "./pages/Home";
import { SignIn } from "./pages/SignIn";
import { SignInLink } from "./pages/SignInLink";
import { Welcome } from "./pages/Welcome";
import { Loading } from "./ui";

// Brings KaTeX, the largest dependency, so it loads when a question is first opened.
const QuestionPage = lazy(() => import("./pages/QuestionPage").then((m) => ({ default: m.QuestionPage })));
const AttemptPage = lazy(() => import("./pages/AttemptPage").then((m) => ({ default: m.AttemptPage })));

/** The token from an emailed link: /sign-in#t=... */
function linkTokenIn(hash: string): string | null {
  return new URLSearchParams(hash.replace(/^#/, "")).get("t");
}

export function App() {
  const auth = useAuth();
  const [linkToken, setLinkToken] = useState(() => linkTokenIn(window.location.hash));

  useEffect(() => {
    // Out of the address bar and the history, so a shared screen or URL does not leak it.
    if (linkToken) window.history.replaceState(null, "", window.location.pathname);
  }, [linkToken]);

  if (linkToken) {
    return <SignInLink token={linkToken} onDone={() => setLinkToken(null)} />;
  }
  if (auth.status === "loading") {
    return (
      <p className="p-6 text-muted" aria-busy="true">
        Loading…
      </p>
    );
  }
  if (auth.status === "signed-out") {
    return (
      <Routes>
        <Route path="/sign-in" element={<SignIn />} />
        <Route path="*" element={<Navigate to="/sign-in" replace />} />
      </Routes>
    );
  }
  const { me } = auth;
  if (me.needs_welcome) {
    return (
      <Routes>
        <Route path="/welcome" element={<Welcome me={me} />} />
        <Route path="*" element={<Navigate to="/welcome" replace />} />
      </Routes>
    );
  }
  return (
    <Routes>
      <Route path="/" element={<Home me={me} />} />
      <Route path="/courses/:code" element={<Course />} />
      <Route
        path="/attempts/:id"
        element={
          <Suspense fallback={<Loading />}>
            <AttemptPage />
          </Suspense>
        }
      />
      <Route
        path="/questions/:slug"
        element={
          <Suspense fallback={<Loading />}>
            <QuestionPage />
          </Suspense>
        }
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
