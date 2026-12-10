import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from "react";

export function Page({ title, children }: { title: string; children: ReactNode }) {
  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-md flex-col px-5 pt-[max(2.5rem,env(safe-area-inset-top))] pb-10">
      <p className="mb-8 text-sm font-semibold tracking-wide text-accent">Rehearse</p>
      <h1 className="mb-6 text-2xl font-semibold leading-tight">{title}</h1>
      {children}
    </main>
  );
}

export function Button({ className = "", ...props }: ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      {...props}
      className={`w-full rounded-xl bg-accent px-4 py-3 text-base font-semibold text-white transition hover:bg-accent/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:opacity-50 ${className}`}
    />
  );
}

export function LinkButton({ className = "", ...props }: ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type="button"
      {...props}
      className={`text-base font-medium text-accent underline underline-offset-4 hover:text-accent/80 ${className}`}
    />
  );
}

export function Field({ label, hint, ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string; hint?: string }) {
  return (
    <label className="mb-5 block">
      <span className="mb-1.5 block text-sm font-medium">{label}</span>
      <input
        {...props}
        className="block w-full rounded-xl border border-line bg-white px-4 py-3 text-base outline-none focus:border-accent focus:ring-2 focus:ring-accent-soft"
      />
      {hint && <span className="mt-1.5 block text-sm text-muted">{hint}</span>}
    </label>
  );
}

export function ErrorText({ children }: { children: ReactNode }) {
  if (!children) return null;
  return (
    <p role="alert" className="mb-5 rounded-lg bg-danger/5 px-3 py-2 text-sm text-danger">
      {children}
    </p>
  );
}
