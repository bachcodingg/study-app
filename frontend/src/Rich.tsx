import katex from "katex";
import "katex/dist/katex.min.css";
import type { ReactNode } from "react";

/*
 * The text of questions and schemes: paragraphs, $inline$ and $$display$$ maths, *emphasis*
 * and **bold**. That is all the bank uses, so there is no Markdown library. Lines inside a
 * paragraph are joined, except a line that starts a part, such as "(b) ...".
 */

const PART = /^\([a-z]\)\s/;
const TOKEN = /(\$\$[^$]+\$\$|\$[^$]+\$|\*\*[^*]+\*\*|\*[^*]+\*)/g;

export function mathHtml(tex: string, display: boolean): string {
  // A typo shows the source in red instead of breaking the page.
  return katex.renderToString(tex, { displayMode: display, throwOnError: false, output: "htmlAndMathml" });
}

function inline(text: string, keyPrefix: string): ReactNode[] {
  return text.split(TOKEN).map((part, i) => {
    const key = `${keyPrefix}-${i}`;
    if (part.startsWith("$$") && part.endsWith("$$") && part.length > 4) {
      return <span key={key} className="my-3 block overflow-x-auto overflow-y-hidden py-1" dangerouslySetInnerHTML={{ __html: mathHtml(part.slice(2, -2), true) }} />;
    }
    if (part.startsWith("$") && part.endsWith("$") && part.length > 2) {
      return <span key={key} dangerouslySetInnerHTML={{ __html: mathHtml(part.slice(1, -1), false) }} />;
    }
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) return <strong key={key}>{part.slice(2, -2)}</strong>;
    if (part.startsWith("*") && part.endsWith("*") && part.length > 2) return <em key={key}>{part.slice(1, -1)}</em>;
    return part;
  });
}

function lines(paragraph: string): string[] {
  const out: string[] = [];
  for (const line of paragraph.split("\n").map((l) => l.trim())) {
    if (!line) continue;
    if (out.length === 0 || PART.test(line)) out.push(line);
    else out[out.length - 1] += ` ${line}`;
  }
  return out;
}

/** Block text: one <p> per paragraph. */
export function Rich({ text, className = "" }: { text: string; className?: string }) {
  const paragraphs = text.trim().split(/\n\s*\n/);
  return (
    <div className={`space-y-3 leading-relaxed ${className}`}>
      {paragraphs.map((paragraph, p) => (
        <p key={p} className="overflow-x-auto overflow-y-hidden py-0.5">
          {lines(paragraph).map((line, l) => (
            <span key={l} className={l > 0 ? "mt-1 block" : undefined}>
              {inline(line, `${p}-${l}`)}
            </span>
          ))}
        </p>
      ))}
    </div>
  );
}

/** One line of text, such as a marking step. */
export function RichInline({ text }: { text: string }) {
  return <>{inline(text, "i")}</>;
}
