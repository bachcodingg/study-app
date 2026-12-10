import { render, screen, waitFor } from "@testing-library/react";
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
  routes = { "GET /api/v1/me": () => [401, { detail: "Not signed in" }] };
  sessionStorage.clear();
  window.history.replaceState(null, "", "/");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init: RequestInit) => {
      const method = init.method ?? "GET";
      const body = init.body ? JSON.parse(String(init.body)) : undefined;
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
