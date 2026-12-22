import { ChevronLeft, ChevronRight } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api } from "../api";
import { CodeView } from "../components/CodeView";
import { ResultList } from "../components/Results";
import { Field, Messages, PageHeader, Pending, Score, Status } from "../components/ui";
import { formatDateTime, formatNumber, plural } from "../format";
import { useAction, useApp, useLanguageLabel, useLoad, useTitle } from "../hooks";
import { Link, navigate } from "../router";
import type { Submission, SubmissionSummary } from "../types";

export function SubmissionPage({ submissionId }: { submissionId: number }) {
  const { user } = useApp();
  const teaches = user.role === "instructor";
  const languageLabel = useLanguageLabel();
  const { data, error, reload, setData } = useLoad(async () => {
    const submission = await api.getSubmission(submissionId);
    const [assignment, all] = await Promise.all([
      api.getAssignment(submission.assignment_id),
      api.listSubmissions(submission.assignment_id),
    ]);
    return { submission, assignment, all };
  }, [submissionId]);
  const action = useAction();
  useTitle(data && `${data.submission.student_name}, ${data.assignment.title}` || undefined);
  if (!data) return <Pending error={error} retry={reload} />;

  const { submission, assignment, all } = data;
  const show = (next: Submission) => setData({ ...data, submission: next });

  return (
    <>
      <p className="crumbs">
        <Link href="/">Courses</Link>
        <Link href={`/courses/${assignment.course_id}`}>{assignment.course_title}</Link>
        <Link href={`/assignments/${assignment.id}`}>{assignment.title}</Link>
      </p>
      <PageHeader
        title={teaches ? submission.student_name : assignment.title}
        meta={
          <>
            <span>{formatDateTime(submission.submitted_at)}</span>
            <span>{languageLabel(submission.language)}</span>
            {submission.is_late && <span>{plural(submission.late_days, "day")} late</span>}
          </>
        }
      >
        <Attempts current={submission} all={all} />
        {teaches && <StudentPager current={submission} all={all} />}
      </PageHeader>
      <Messages error={action.error} />

      <div className="review">
        <div className="stack">
          <section className="panel">
            <CodeView
              code={submission.source_code}
              language={submission.language}
              comments={submission.comments}
              onAddComment={
                teaches
                  ? (line, text) =>
                      action.run("comment", async () => {
                        const added = await api.addComment(submission.id, line, text);
                        show({ ...submission, comments: [...submission.comments, added] });
                      })
                  : undefined
              }
              onDeleteComment={
                teaches
                  ? (id) =>
                      action.run("comment", async () => {
                        await api.deleteComment(id);
                        show({ ...submission, comments: submission.comments.filter((c) => c.id !== id) });
                      })
                  : undefined
              }
            />
          </section>
          {teaches && <p className="help">Click a line number to comment on it</p>}
          <section className="panel pad">
            <h2>Tests</h2>
            {submission.compile_error_excerpt ? (
              <pre className="error-output">{submission.compile_error_excerpt}</pre>
            ) : (
              <ResultList key={submission.id} results={submission.results} comparator={assignment.comparator_type} />
            )}
          </section>
        </div>
        <aside className="stack">
          <ScoreCard submission={submission} />
          {teaches && <GradeForm key={submission.id} submission={submission} onSaved={show} />}
        </aside>
      </div>
    </>
  );
}

function Attempts({ current, all }: { current: Submission; all: SubmissionSummary[] }) {
  const attempts = all.filter((s) => s.student_id === current.student_id).reverse();
  if (attempts.length < 2) return null;
  return (
    <select aria-label="Attempt" value={current.id} onChange={(e) => navigate(`/submissions/${e.target.value}`)}>
      {attempts.map((s, i) => (
        <option key={s.id} value={s.id}>
          Attempt {i + 1} of {attempts.length}, {formatNumber(s.total_score)} / {formatNumber(s.max_score)}
        </option>
      ))}
    </select>
  );
}

function StudentPager({ current, all }: { current: Submission; all: SubmissionSummary[] }) {
  const latest = [...new Map([...all].reverse().map((s) => [s.student_id, s])).values()].sort((a, b) =>
    a.student_name.localeCompare(b.student_name)
  );
  const index = latest.findIndex((s) => s.student_id === current.student_id);
  const go = (to: number) => navigate(`/submissions/${latest[to].id}`);
  if (latest.length < 2) return null;
  return (
    <div className="pager">
      <button type="button" className="icon-btn" aria-label="Previous student" disabled={index <= 0} onClick={() => go(index - 1)}>
        <ChevronLeft size={18} strokeWidth={1.5} />
      </button>
      <span className="figure">
        {index + 1} of {latest.length}
      </span>
      <button type="button" className="icon-btn" aria-label="Next student" disabled={index === latest.length - 1} onClick={() => go(index + 1)}>
        <ChevronRight size={18} strokeWidth={1.5} />
      </button>
    </div>
  );
}

function ScoreCard({ submission: s }: { submission: Submission }) {
  const rows: [string, string][] = [["Tests", formatNumber(s.raw_score)]];
  if (s.late_penalty_pct > 0) rows.push(["Late", `−${formatNumber(s.raw_score - s.final_score)} (${formatNumber(s.late_penalty_pct)}%)`]);
  if (s.manual_adjustment_points !== 0) {
    rows.push(["Adjustment", `${s.manual_adjustment_points > 0 ? "+" : "−"}${formatNumber(Math.abs(s.manual_adjustment_points))}`]);
  }
  if (s.override_score !== null) rows.push(["Set by hand", formatNumber(s.override_score)]);
  return (
    <section className="panel pad">
      <div className="between">
        <p className="big-score">
          <Score value={s.total_score} max={s.max_score} />
        </p>
        <Status status={s.status} />
      </div>
      <dl className="facts">
        {rows.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {s.override_reason && <p className="reason">{s.override_reason}</p>}
    </section>
  );
}

function GradeForm({ submission, onSaved }: { submission: Submission; onSaved: (s: Submission) => void }) {
  const [adjustment, setAdjustment] = useState(String(submission.manual_adjustment_points));
  const [override, setOverride] = useState(submission.override_score === null ? "" : String(submission.override_score));
  const [reason, setReason] = useState(submission.override_reason);
  const action = useAction();

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    void action.run("save", async () => {
      const saved = await api.saveGrade(submission.id, {
        manual_adjustment_points: Number(adjustment || 0),
        override_score: override === "" ? null : Number(override),
        clear_override: override === "" && submission.override_score !== null,
        override_reason: reason,
      });
      setReason(saved.override_reason);
      onSaved(saved);
      return "Grade saved";
    });
  }

  return (
    <form className="panel pad" onSubmit={handleSubmit}>
      <h2>Adjust grade</h2>
      <Messages error={action.error} notice={action.notice} />
      <Field label="Add or remove points">
        <input type="number" step="any" value={adjustment} onChange={(e) => setAdjustment(e.target.value)} />
      </Field>
      <Field label="Set final score" hint="Leave empty to use the computed score">
        <input type="number" step="any" min={0} value={override} onChange={(e) => setOverride(e.target.value)} />
      </Field>
      <Field label="Reason" hint="The student sees this">
        <textarea rows={2} value={reason} onChange={(e) => setReason(e.target.value)} required={override !== ""} maxLength={2000} />
      </Field>
      <button className="btn primary" disabled={action.busy !== null}>
        Save grade
      </button>
    </form>
  );
}
