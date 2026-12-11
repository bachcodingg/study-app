import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import { AuthProvider } from "./auth";

type Call = { path: string; method: string; body: unknown; headers: Headers };
let calls: Call[];
let routes: Record<string, (body: unknown) => [number, unknown]>;

const ME = {
  id: "u1",
  email: "ada@example.org",
  first_name: "Ada",
  timezone: "Europe/Berlin",
  adult_confirmed: true,
  needs_welcome: false,
};

beforeEach(() => {
  calls = [];
  routes = {
    "GET /api/v1/me": () => [401, { detail: "Not signed in" }],
    "GET /api/v1/courses": () => [200, []],
  };
  sessionStorage.clear();
  window.history.replaceState(null, "", "/");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init: RequestInit) => {
      const method = init.method ?? "GET";
      const body = typeof init.body === "string" ? JSON.parse(init.body) : init.body;
      calls.push({ path, method, body, headers: new Headers(init.headers) });
      const handler = routes[`${method} ${path}`];
      const [status, data] = handler ? handler(body) : [404, { detail: "Not found" }];
      return new Response(status === 204 ? null : JSON.stringify(data), {
        status,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

function start(path = "/") {
  render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </MemoryRouter>,
  );
}

test("signs in with the code from the email", async () => {
  routes["POST /api/v1/auth/link"] = () => [202, { request_id: "r1" }];
  routes["POST /api/v1/auth/verify"] = () => [200, { user: ME, new_account: false }];
  const user = userEvent.setup();
  start();

  await user.type(await screen.findByLabelText("Email"), "Ada@Example.org");
  await user.click(screen.getByRole("button", { name: "Email me a sign-in link" }));
  expect(await screen.findByText("ada@example.org")).toBeInTheDocument();

  await user.type(screen.getByLabelText("Code"), "123 456");
  await user.click(screen.getByRole("button", { name: "Sign in" }));

  expect(await screen.findByRole("heading", { name: "Hello, Ada." })).toBeInTheDocument();
  const verify = calls.find((c) => c.path === "/api/v1/auth/verify")!;
  expect(verify.body).toEqual({ request_id: "r1", code: "123 456" });
  expect(verify.headers.get("X-Requested-With")).toBe("rehearse");
});

test("shows why a code was refused", async () => {
  sessionStorage.setItem("rehearse.sign-in", JSON.stringify({ email: "ada@example.org", requestId: "r1" }));
  routes["POST /api/v1/auth/verify"] = () => [400, { detail: "That code is not right. 4 tries left." }];
  const user = userEvent.setup();
  start();

  await user.type(await screen.findByLabelText("Code"), "000000");
  await user.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("4 tries left");
});

test("the emailed link waits for a tap, then signs in", async () => {
  window.history.replaceState(null, "", "/sign-in#t=link-token-from-the-email");
  routes["POST /api/v1/auth/verify"] = () => [200, { user: { ...ME, first_name: null, needs_welcome: true }, new_account: true }];
  const user = userEvent.setup();
  start("/sign-in");

  const button = await screen.findByRole("button", { name: "Sign in" });
  await waitFor(() => expect(window.location.hash).toBe(""));
  expect(calls.some((c) => c.path === "/api/v1/auth/verify")).toBe(false);

  await user.click(button);
  expect(await screen.findByRole("heading", { name: "Welcome" })).toBeInTheDocument();
  expect(calls.find((c) => c.path === "/api/v1/auth/verify")!.body).toEqual({ token: "link-token-from-the-email" });
});

test("welcome asks for a first name and age, then opens the app", async () => {
  routes["GET /api/v1/me"] = () => [200, { ...ME, first_name: null, adult_confirmed: false, needs_welcome: true }];
  routes["PATCH /api/v1/me"] = (body) => [200, { ...ME, first_name: (body as { first_name: string }).first_name }];
  const user = userEvent.setup();
  start();

  const submit = await screen.findByRole("button", { name: "Continue" });
  await user.type(screen.getByLabelText(/First name/), "Grace");
  expect(submit).toBeDisabled();
  await user.click(screen.getByLabelText("I am 18 or older."));
  await user.click(submit);

  expect(await screen.findByRole("heading", { name: "Hello, Grace." })).toBeInTheDocument();
  expect(calls.find((c) => c.method === "PATCH")!.body).toMatchObject({ first_name: "Grace", adult: true });
});

test("signs out", async () => {
  routes["GET /api/v1/me"] = () => [200, ME];
  routes["POST /api/v1/auth/logout"] = () => [204, null];
  const user = userEvent.setup();
  start();

  await user.click(await screen.findByRole("button", { name: "Sign out" }));
  expect(await screen.findByRole("heading", { name: "Sign in or create an account" })).toBeInTheDocument();
});

const CALCULUS = { code: "calculus", name: "Calculus", description: "Limits, derivatives and integrals." };
const SUMMARY = { slug: "calc-13", title: "Integration by parts", points: 6, minutes: 8, skill: { code: "parts", name: "Integration by parts" } };

const CRITERIA = [
  { key: "a", text: "Chooses $u = x$.", points: 1, final: false, alternatives: ["Tabular integration."], skill: SUMMARY.skill },
  { key: "b", text: "The value is $(e^2+1)/4$.", points: 2, final: true, alternatives: [], skill: SUMMARY.skill },
];
const QUESTION = {
  ...SUMMARY,
  points: 3,
  course: { code: "calculus", name: "Calculus" },
  body_md: "Evaluate $\\int_0^1 x e^{2x}\\,dx$.",
  steps: 2,
  attempts: [],
};
const OPEN = {
  id: "a1",
  status: "open",
  question: QUESTION,
  started_at: "2026-12-11T10:00:00Z",
  submitted_at: null,
  marked_at: null,
  seen_before: false,
  photos: [],
  max_score: 3,
  score: null,
  marker: null,
  please_check: false,
  final_answer: null,
  self_reason: null,
  model_marks: false,
  scheme: null,
  marks: null,
};

function signedInWithCourse() {
  routes["GET /api/v1/me"] = () => [200, ME];
  routes["GET /api/v1/courses"] = () => [200, [CALCULUS]];
  routes["GET /api/v1/courses/calculus"] = () => [
    200,
    {
      ...CALCULUS,
      skills: [
        { code: "limits", name: "Limits", description: "" },
        { code: "parts", name: "Integration by parts", description: "" },
      ],
    },
  ];
  routes["GET /api/v1/courses/calculus/questions"] = () => [200, [SUMMARY]];
  routes["GET /api/v1/questions/calc-13"] = () => [200, QUESTION];
}

test("browses to a question, photographs an answer, and marks it against the scheme", async () => {
  signedInWithCourse();
  const withPhoto = { ...OPEN, photos: [{ id: "p1", warnings: ["The photo is dark. More light makes the writing easier to read."] }] };
  const handedIn = { ...withPhoto, status: "self", self_reason: "off", scheme: { solution_md: "By parts with $u = x$.", criteria: CRITERIA } };
  routes["POST /api/v1/attempts"] = () => [200, OPEN];
  routes["GET /api/v1/attempts/a1"] = () => [200, OPEN];
  routes["POST /api/v1/attempts/a1/photos"] = () => [200, withPhoto];
  routes["POST /api/v1/attempts/a1/submit"] = () => [200, handedIn];
  routes["POST /api/v1/attempts/a1/self-marks"] = () => [
    200,
    {
      ...handedIn,
      status: "marked",
      marker: "self",
      score: 1,
      marks: [
        { key: "a", verdict: "yes", points: 1, earned: 1, quote: "", reason: "", error_type: null },
        { key: "b", verdict: "no", points: 2, earned: 0, quote: "", reason: "", error_type: null },
      ],
    },
  ];
  const user = userEvent.setup();
  start();

  await user.click(await screen.findByRole("link", { name: /Calculus/ }));
  expect(await screen.findByRole("heading", { name: "Calculus" })).toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Limits" })).not.toBeInTheDocument(); // no questions

  await user.click(screen.getByRole("link", { name: /Integration by parts.*6 marks · about 8 min/ }));
  expect(await screen.findByRole("heading", { name: "Integration by parts" })).toBeInTheDocument();
  expect(document.querySelector(".katex")).not.toBeNull();
  expect(calls.some((c) => c.path.includes("scheme"))).toBe(false);

  await user.click(screen.getByRole("button", { name: "Start" }));
  const photo = await screen.findByLabelText("Photograph your answer");
  const handIn = screen.getByRole("button", { name: "Hand in and mark it yourself" });
  expect(handIn).toBeDisabled();

  await user.upload(photo, new File(["jpeg bytes"], "page.jpg", { type: "image/jpeg" }));
  expect(await screen.findByText(/The photo is dark/)).toBeInTheDocument();
  expect(screen.getByRole("img", { name: "Page 1 of your answer" })).toBeInTheDocument();
  const upload = calls.find((c) => c.path === "/api/v1/attempts/a1/photos")!;
  expect(upload.headers.get("Content-Type")).toBe("image/jpeg");
  expect(upload.headers.get("X-Requested-With")).toBe("rehearse");

  await user.click(handIn);
  expect(await screen.findByText(/Automatic marking is not switched on yet/)).toBeInTheDocument();
  const save = screen.getByRole("button", { name: "Save my marks" });
  expect(save).toBeDisabled();
  await user.click(within(screen.getByRole("radiogroup", { name: "Step a" })).getByRole("radio", { name: /Earned/ }));
  await user.click(within(screen.getByRole("radiogroup", { name: "Step b" })).getByRole("radio", { name: /Not earned/ }));
  expect(screen.getByText("Tabular integration.")).toBeInTheDocument();
  await user.click(save);

  expect(await screen.findByRole("heading", { name: "1 of 3" })).toBeInTheDocument();
  expect(screen.getByText(/marked by you/)).toBeInTheDocument();
  expect(calls.find((c) => c.path.endsWith("/self-marks"))!.body).toEqual({ verdicts: { a: "yes", b: "no" } });
  expect(screen.getByRole("heading", { name: "Worked solution" })).toBeInTheDocument();
});

test("the result of model marking shows what was read and why", async () => {
  routes["GET /api/v1/me"] = () => [200, ME];
  routes["GET /api/v1/attempts/a1"] = () => [
    200,
    {
      ...OPEN,
      status: "marked",
      marker: "model",
      score: 1,
      please_check: true,
      final_answer: ["0.5"],
      scheme: { solution_md: "By parts.", criteria: CRITERIA },
      marks: [
        { key: "a", verdict: "yes", points: 1, earned: 1, quote: "u = x", reason: "Right choice.", error_type: null },
        { key: "b", verdict: "unreadable", points: 2, earned: 0, quote: "", reason: "The last line is smudged.", error_type: "other" },
      ],
    },
  ];
  start("/attempts/a1");
  expect(await screen.findByRole("heading", { name: "1 of 3" })).toBeInTheDocument();
  expect(screen.getByText(/marked by the model/)).toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent("read your answer as 0.5");
  expect(screen.getByText("Could not be read · 0/2")).toBeInTheDocument();
  expect(screen.getByText("The last line is smudged.")).toBeInTheDocument();
  expect(screen.queryByText("Right choice.")).not.toBeInTheDocument(); // reasons only for lost marks
});

test("while the model marks, the page asks again until the marks are there", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  routes["GET /api/v1/me"] = () => [200, ME];
  let polls = 0;
  routes["GET /api/v1/attempts/a1"] = () => {
    polls += 1;
    if (polls < 2) return [200, { ...OPEN, status: "marking", model_marks: true }];
    return [200, { ...OPEN, status: "self", self_reason: "failed", scheme: { solution_md: "x", criteria: CRITERIA } }];
  };
  start("/attempts/a1");
  expect(await screen.findByText(/Marking your answer/)).toBeInTheDocument();
  await act(() => vi.advanceTimersByTimeAsync(2100));
  expect(await screen.findByText(/did not work this time/)).toBeInTheDocument();
  vi.useRealTimers();
});

test("an unknown question says so", async () => {
  routes["GET /api/v1/me"] = () => [200, ME];
  routes["GET /api/v1/questions/nope-01"] = () => [404, { detail: "No such question" }];
  start("/questions/nope-01");
  expect(await screen.findByRole("alert")).toHaveTextContent("No such question");
});
