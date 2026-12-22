import { Check, Clock, TriangleAlert, X } from "lucide-react";
import { useRef, type ReactNode } from "react";
import { formatNumber, plural, statusLabel, statusTone, type Tone } from "../format";
import { Link } from "../router";
import type { Mark } from "../types";

const MARK_ICONS: Record<string, typeof Check> = {
  pass: Check,
  fail: X,
  timeout: Clock,
  runtime_error: TriangleAlert,
};

/** One box per test, the way a paper gets ticked. */
export function MarkStrip({ marks }: { marks: Mark[] }) {
  if (marks.length === 0) return null;
  const passed = marks.filter((m) => m.status === "pass").length;
  return (
    <span className="marks" role="img" aria-label={`${passed} of ${plural(marks.length, "test")} passed`}>
      {marks.map((mark, i) => {
        const Icon = MARK_ICONS[mark.status] ?? X;
        return (
          <span key={i} className={`mark ${statusTone(mark.status)}`} title={`${mark.name}: ${statusLabel(mark.status)}`}>
            <Icon size={12} strokeWidth={2} aria-hidden />
          </span>
        );
      })}
    </span>
  );
}

export function Status({ status }: { status: string }) {
  return <Tag tone={statusTone(status)}>{statusLabel(status)}</Tag>;
}

export function Tag({ tone, children }: { tone?: Tone; children: ReactNode }) {
  return <span className={`tag ${tone ?? ""}`}>{children}</span>;
}

export function Score({ value, max }: { value: number; max: number }) {
  return (
    <span className="score">
      {formatNumber(value)}
      <span className="out-of"> / {formatNumber(max)}</span>
    </span>
  );
}

export function Messages({ error, notice }: { error?: string | null; notice?: string | null }) {
  return (
    <div aria-live="polite">
      {error && <p className="message bad">{error}</p>}
      {notice && <p className="message good">{notice}</p>}
    </div>
  );
}

/** Shows the loading or error state until the data is there. */
export function Pending({ error, retry }: { error: string | null; retry?: () => void }) {
  if (!error) return <p className="pending">Loading</p>;
  return (
    <div className="message bad between">
      <span>{error}</span>
      {retry && (
        <button type="button" className="btn small" onClick={retry}>
          Try again
        </button>
      )}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <h3>{title}</h3>
      {children}
    </div>
  );
}

export function PageHeader({ title, meta, children }: { title: ReactNode; meta?: ReactNode; children?: ReactNode }) {
  return (
    <header className="page-header">
      <div>
        <h1>{title}</h1>
        {meta && <p className="meta">{meta}</p>}
      </div>
      {children && <div className="actions">{children}</div>}
    </header>
  );
}

export function Tabs({ base, current, items }: { base: string; current: string; items: [string, string][] }) {
  return (
    <nav className="tabs" aria-label="Sections">
      {items.map(([id, label]) => (
        <Link key={id} href={`${base}/${id}`} aria-current={id === current ? "page" : undefined}>
          {label}
        </Link>
      ))}
    </nav>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="field">
      <span className="label">{label}</span>
      {children}
      {hint && <span className="hint">{hint}</span>}
    </label>
  );
}

export function ConfirmButton(props: {
  label: ReactNode;
  title: string;
  body: string;
  action: string;
  onConfirm: () => void;
  className?: string;
  ariaLabel?: string;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  return (
    <>
      <button
        type="button"
        className={props.className ?? "btn danger"}
        aria-label={props.ariaLabel}
        onClick={() => dialog.current?.showModal()}
      >
        {props.label}
      </button>
      <dialog ref={dialog}>
        <form method="dialog">
          <h2>{props.title}</h2>
          <p>{props.body}</p>
          <div className="actions end">
            <button className="btn">Cancel</button>
            <button className="btn danger" onClick={props.onConfirm}>
              {props.action}
            </button>
          </div>
        </form>
      </dialog>
    </>
  );
}

/** Assignment text with `code` spans and blank-line paragraphs. */
export function Prose({ text }: { text: string }) {
  return (
    <div className="prose">
      {text.split(/\n{2,}/).map((block, i) => (
        <p key={i}>
          {block.split(/`([^`\n]+)`/).map((part, j) => (j % 2 ? <code key={j}>{part}</code> : part))}
        </p>
      ))}
    </div>
  );
}
