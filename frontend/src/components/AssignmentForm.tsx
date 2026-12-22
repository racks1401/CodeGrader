import { useState, type FormEvent } from "react";
import { COMPARATORS, fromLocalInput, POLICIES, toLocalInput } from "../format";
import { useApp } from "../hooks";
import type { AssignmentSettings, ComparatorType, GradingPolicy } from "../types";
import { Field } from "./ui";

export const NEW_ASSIGNMENT: AssignmentSettings = {
  title: "",
  description: "",
  allowed_languages: ["python"],
  time_limit_ms: 3000,
  due_at: null,
  comparator_type: "whitespace_normalized",
  float_epsilon: 1e-6,
  grace_minutes: 15,
  late_penalty_per_day_pct: 10,
  hard_cutoff_at: null,
  grading_policy: "best",
  starter_code: {},
  max_attempts: null,
};

interface AssignmentFormProps {
  initial: AssignmentSettings;
  submitLabel: string;
  busy: boolean;
  onSave: (settings: AssignmentSettings) => void;
}

export function AssignmentForm({ initial, submitLabel, busy, onSave }: AssignmentFormProps) {
  const { meta } = useApp();
  const [form, setForm] = useState<AssignmentSettings>(() => ({
    title: initial.title,
    description: initial.description,
    allowed_languages: initial.allowed_languages,
    time_limit_ms: initial.time_limit_ms,
    due_at: initial.due_at,
    comparator_type: initial.comparator_type,
    float_epsilon: initial.float_epsilon,
    grace_minutes: initial.grace_minutes,
    late_penalty_per_day_pct: initial.late_penalty_per_day_pct,
    hard_cutoff_at: initial.hard_cutoff_at,
    grading_policy: initial.grading_policy,
    starter_code: initial.starter_code,
    max_attempts: initial.max_attempts,
  }));
  const [problem, setProblem] = useState<string | null>(null);

  function set<K extends keyof AssignmentSettings>(key: K, value: AssignmentSettings[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  function toggleLanguage(id: string) {
    const next = form.allowed_languages.includes(id)
      ? form.allowed_languages.filter((l) => l !== id)
      : [...form.allowed_languages, id];
    set("allowed_languages", next);
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (form.allowed_languages.length === 0) return setProblem("Pick at least one language");
    if (form.due_at && form.hard_cutoff_at && form.hard_cutoff_at < form.due_at) {
      return setProblem("The closing time must be after the due date");
    }
    setProblem(null);
    onSave({
      ...form,
      starter_code: Object.fromEntries(
        form.allowed_languages.filter((l) => form.starter_code[l]?.trim()).map((l) => [l, form.starter_code[l]])
      ),
    });
  }

  return (
    <form onSubmit={handleSubmit} className="stack">
      <section className="panel pad">
        <h2>Problem</h2>
        <Field label="Title">
          <input value={form.title} onChange={(e) => set("title", e.target.value)} required minLength={2} maxLength={200} />
        </Field>
        <Field label="Instructions" hint="Say what comes in on stdin and what to print. Put code between `backticks`.">
          <textarea rows={8} value={form.description} onChange={(e) => set("description", e.target.value)} required />
        </Field>
      </section>

      <section className="panel pad">
        <h2>Languages</h2>
        <div className="checks">
          {meta.languages.map((language) => (
            <label key={language.id} className="check">
              <input
                type="checkbox"
                checked={form.allowed_languages.includes(language.id)}
                disabled={!language.available && !form.allowed_languages.includes(language.id)}
                onChange={() => toggleLanguage(language.id)}
              />
              {language.label}
              {!language.available && <span className="muted">not installed</span>}
            </label>
          ))}
        </div>
        {meta.languages
          .filter((l) => form.allowed_languages.includes(l.id))
          .map((l) => (
            <details key={l.id} className="starter">
              <summary>{l.label} starter code</summary>
              <textarea
                className="mono"
                rows={6}
                spellCheck={false}
                aria-label={`${l.label} starter code`}
                value={form.starter_code[l.id] ?? ""}
                onChange={(e) => set("starter_code", { ...form.starter_code, [l.id]: e.target.value })}
              />
            </details>
          ))}
      </section>

      <section className="panel pad">
        <h2>Checking</h2>
        <div className="fields">
          <Field label="Compare output">
            <select value={form.comparator_type} onChange={(e) => set("comparator_type", e.target.value as ComparatorType)}>
              {Object.entries(COMPARATORS).map(([id, label]) => (
                <option key={id} value={id}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
          {form.comparator_type === "float_tolerance" && (
            <Field label="Tolerance">
              <input type="number" step="any" min={0} required value={form.float_epsilon} onChange={(e) => set("float_epsilon", Number(e.target.value))} />
            </Field>
          )}
          <Field label="Time limit per test (ms)">
            <input type="number" min={100} max={30000} required value={form.time_limit_ms} onChange={(e) => set("time_limit_ms", Number(e.target.value))} />
          </Field>
          <Field label="Which attempt counts">
            <select value={form.grading_policy} onChange={(e) => set("grading_policy", e.target.value as GradingPolicy)}>
              {Object.entries(POLICIES).map(([id, label]) => (
                <option key={id} value={id}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Attempt limit" hint="Leave empty for no limit. Code that does not compile is not counted.">
            <input
              type="number"
              min={1}
              max={1000}
              value={form.max_attempts ?? ""}
              onChange={(e) => set("max_attempts", e.target.value ? Number(e.target.value) : null)}
            />
          </Field>
        </div>
      </section>

      <section className="panel pad">
        <h2>Deadline</h2>
        <div className="fields">
          <Field label="Due">
            <input type="datetime-local" value={toLocalInput(form.due_at)} onChange={(e) => set("due_at", fromLocalInput(e.target.value))} />
          </Field>
          <Field label="Closes" hint="No submissions after this">
            <input type="datetime-local" value={toLocalInput(form.hard_cutoff_at)} onChange={(e) => set("hard_cutoff_at", fromLocalInput(e.target.value))} />
          </Field>
          <Field label="Grace period (minutes)">
            <input type="number" min={0} required value={form.grace_minutes} onChange={(e) => set("grace_minutes", Number(e.target.value))} />
          </Field>
          <Field label="Late penalty per day (%)">
            <input type="number" min={0} max={100} step="any" required value={form.late_penalty_per_day_pct} onChange={(e) => set("late_penalty_per_day_pct", Number(e.target.value))} />
          </Field>
        </div>
      </section>

      <div className="actions">
        <button className="btn primary" disabled={busy}>
          {submitLabel}
        </button>
        {problem && <span className="error-text">{problem}</span>}
      </div>
    </form>
  );
}
