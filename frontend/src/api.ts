// JSON in and out. The session is an HttpOnly cookie, so this code never sees it.

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const headers = new Headers(init.headers);
  // Required by the API on every change: other sites cannot add it, so they cannot post as you.
  headers.set("X-Requested-With", "rehearse");
  let body = init.body;
  if (init.json !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(init.json);
  }
  let res: Response;
  try {
    res = await fetch(`/api/v1${path}`, { ...init, headers, body, credentials: "same-origin" });
  } catch {
    throw new ApiError(0, "No connection. Check your internet and try again.");
  }
  if (!res.ok) {
    let detail = "Something went wrong. Try again.";
    try {
      const data = await res.json();
      if (typeof data.detail === "string") detail = data.detail;
      else if (Array.isArray(data.detail) && data.detail[0]?.msg) detail = String(data.detail[0].msg).replace(/^Value error, /, "");
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export type Me = {
  id: string;
  email: string;
  first_name: string | null;
  timezone: string;
  adult_confirmed: boolean;
  needs_welcome: boolean;
};

export type Course = { code: string; name: string; description: string };
export type Skill = { code: string; name: string; description: string };
export type CourseDetail = Course & { skills: Skill[] };
export type SkillRef = { code: string; name: string };

export type QuestionSummary = {
  slug: string;
  title: string;
  points: number;
  minutes: number;
  skill: SkillRef;
};

export type Question = QuestionSummary & {
  course: { code: string; name: string };
  body_md: string;
  steps: number;
};

export type Criterion = {
  key: string;
  text: string;
  points: number;
  final: boolean;
  alternatives: string[];
  skill: SkillRef;
};

export type Scheme = { solution_md: string; criteria: Criterion[] };
