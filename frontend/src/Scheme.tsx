import type { ReactNode } from "react";
import type { Criterion } from "./api";
import { Rich, RichInline } from "./Rich";

export function points(n: number): string {
  return `${n} ${n === 1 ? "mark" : "marks"}`;
}

/** One step of the scheme, with room below it for marks or buttons. */
export function StepCard({ c, aside, children }: { c: Criterion; aside?: ReactNode; children?: ReactNode }) {
  return (
    <li className="rounded-2xl border border-line bg-white p-4">
      <div className="mb-1.5 flex items-baseline justify-between gap-3 text-sm">
        <span className="font-semibold">
          Step {c.key}
          {c.final && <span className="ml-2 font-normal text-muted">final answer</span>}
        </span>
        <span className="shrink-0 text-muted">{aside ?? points(c.points)}</span>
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
      {children}
      <p className="mt-2 text-xs text-muted">{c.skill.name}</p>
    </li>
  );
}

export const RULES =
  "Each step earns all its marks or none. After a mistake, later steps still count if they are right for your values, except a final answer.";

export function Solution({ text }: { text: string }) {
  return (
    <section aria-labelledby="solution" className="mb-8">
      <h2 id="solution" className="mb-3 font-semibold">
        Worked solution
      </h2>
      <div className="rounded-2xl border border-line bg-white p-5">
        <Rich text={text} />
      </div>
    </section>
  );
}
