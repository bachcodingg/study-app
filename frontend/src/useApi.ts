import { useEffect, useState } from "react";
import { api, ApiError } from "./api";

export type Loaded<T> = { status: "loading" } | { status: "error"; error: ApiError } | { status: "ok"; data: T };

/** GET a path when it changes. A null path waits. */
export function useApi<T>(path: string | null): Loaded<T> {
  const [state, setState] = useState<Loaded<T>>({ status: "loading" });
  useEffect(() => {
    if (path === null) return;
    let live = true;
    setState({ status: "loading" });
    api<T>(path)
      .then((data) => live && setState({ status: "ok", data }))
      .catch((error: unknown) => {
        const e = error instanceof ApiError ? error : new ApiError(0, "Something went wrong. Try again.");
        if (live) setState({ status: "error", error: e });
      });
    return () => {
      live = false;
    };
  }, [path]);
  return state;
}
