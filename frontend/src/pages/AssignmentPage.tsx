import { MessageSquare } from "lucide-react";
import { useState } from "react";
import { api } from "../api";
import { AssignmentForm } from "../components/AssignmentForm";
import { AnalyticsTab, RegradeTab, SimilarityTab } from "../components/ReportTabs";
import { TestsTab } from "../components/TestsTab";
import { ConfirmButton, Empty, MarkStrip, Messages, PageHeader, Pending, Prose, Score, Status, Tabs, Tag } from "../components/ui";
import { Workspace } from "../components/Workspace";
import { COMPARATORS, formatDateTime, formatNumber, plural, POLICIES } from "../format";
import { useAction, useApp, useLanguageLabel, useLoad, useTitle } from "../hooks";
import { Link, navigate } from "../router";
import type { Assignment, SubmissionSummary } from "../types";

export function AssignmentPage({ assignmentId, tab = "submissions" }: { assignmentId: number; tab?: string }) {
  const { user } = useApp();
  const { data: assignment, error, reload, setData } = useLoad(() => api.getAssignment(assignmentId), [assignmentId]);
  useTitle(assignment?.title);
  if (!assignment) return <Pending error={error} retry={reload} />;
  return (
    <>
      <p className="crumbs">
        <Link href="/">Courses</Link>
        <Link href={`/courses/${assignment.course_id}`}>{assignment.course_title}</Link>
      </p>
      {user.role === "instructor" ? (
        <Teaching assignment={assignment} tab={tab} reload={reload} onChange={setData} />
      ) : (
        <Solving assignment={assignment} />
      )}
    </>
  );
}

function RuleList({ assignment }: { assignment: Assignment }) {
  const latePolicy =
    assignment.late_penalty_per_day_pct > 0
      ? `${formatNumber(assignment.late_penalty_per_day_pct)}% off per day after ${plural(assignment.grace_minutes, "minute")} of grace`
      : "No penalty";
  const facts: [string, string][] = [
    ...(assignment.due_at ? ([["Due", formatDateTime(assignment.due_at)], ["Late", latePolicy]] as [string, string][]) : []),
    ...(assignment.hard_cutoff_at ? ([["Closes", formatDateTime(assignment.hard_cutoff_at)]] as [string, string][]) : []),
    ["Time limit", `${assignment.time_limit_ms / 1000} s per test`],
    ["Output check", COMPARATORS[assignment.comparator_type]],
    ["Grade", POLICIES[assignment.grading_policy]],
  ];
  return (
    <dl className="facts">
      {facts.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Solving({ assignment }: { assignment: Assignment }) {
  const { data: submissions, error, reload } = useLoad(() => api.listSubmissions(assignment.id), [assignment.id]);
  const used = submissions?.filter((s) => s.status !== "compile_error").length ?? 0;
  const attemptsLeft = assignment.max_attempts === null ? null : Math.max(0, assignment.max_attempts - used);
  const samples = assignment.test_cases.filter((t) => !t.is_hidden);
  const hiddenCount = assignment.test_cases.length - samples.length;

  return (
    <>
      <PageHeader
        title={assignment.title}
        meta={
          <>
            <span>{plural(Number(formatNumber(assignment.max_score)), "point")}</span>
            {attemptsLeft !== null && <span>{plural(attemptsLeft, "attempt")} left</span>}
          </>
        }
      />
      <div className="solve">
        <div className="stack">
          <section className="panel pad">
            <Prose text={assignment.description} />
            <RuleList assignment={assignment} />
          </section>
          <section className="panel pad">
            <h2>Examples</h2>
            {samples.map((t) => (
              <div key={t.id} className="example">
                <h3>{t.name}</h3>
                <div className="pair">
                  <div className="output">
                    <span className="label">Input</span>
                    <pre>{t.stdin_text}</pre>
                  </div>
                  <div className="output">
                    <span className="label">Expected</span>
                    <pre>{t.expected_stdout}</pre>
                  </div>
                </div>
              </div>
            ))}
            {hiddenCount > 0 && (
              <p className="help">
                {plural(hiddenCount, "hidden test")} also {hiddenCount === 1 ? "runs" : "run"} when you submit
              </p>
            )}
          </section>
          <section>
            <h2>Your attempts</h2>
            {!submissions ? (
              <Pending error={error} retry={reload} />
            ) : submissions.length === 0 ? (
              <p className="help">None yet</p>
            ) : (
              <SubmissionRows submissions={submissions} />
            )}
          </section>
        </div>
        <Workspace assignment={assignment} attemptsLeft={attemptsLeft} onSubmitted={reload} />
      </div>
    </>
  );
}

function SubmissionRows({ submissions, showStudent = false }: { submissions: SubmissionSummary[]; showStudent?: boolean }) {
  const languageLabel = useLanguageLabel();
  return (
    <ul className="rows panel">
      {submissions.map((s) => (
        <li key={s.id}>
          <Link href={`/submissions/${s.id}`} className="row-link">
            <span className="grow">
              <span className="row-title">{showStudent ? s.student_name : formatDateTime(s.submitted_at)}</span>
              <span className="meta">
                {showStudent && <span>{formatDateTime(s.submitted_at)}</span>}
                <span>{languageLabel(s.language)}</span>
                {s.is_late && <span>{plural(s.late_days, "day")} late</span>}
                {s.has_override && <span>Score set by hand</span>}
                {s.comment_count > 0 && (
                  <span className="with-icon">
                    <MessageSquare size={14} strokeWidth={1.5} aria-hidden />
                    {plural(s.comment_count, "comment")}
                  </span>
                )}
              </span>
            </span>
            {s.marks.length > 0 ? <MarkStrip marks={s.marks} /> : <Status status={s.status} />}
            <Score value={s.total_score} max={s.max_score} />
          </Link>
        </li>
      ))}
    </ul>
  );
}

const TEACHING_TABS: [string, string][] = [
  ["submissions", "Submissions"],
  ["tests", "Tests"],
  ["try", "Try it"],
  ["analytics", "Analytics"],
  ["similarity", "Similarity"],
  ["regrade", "Re-grade"],
  ["settings", "Settings"],
];

interface TeachingProps {
  assignment: Assignment;
  tab: string;
  reload: () => Promise<void>;
  onChange: (assignment: Assignment) => void;
}

function Teaching({ assignment, tab, reload, onChange }: TeachingProps) {
  const action = useAction();
  const base = `/assignments/${assignment.id}`;
  const noTests = assignment.test_cases.length === 0;

  function setPublished(is_published: boolean) {
    void action.run("publish", async () => onChange(await api.updateAssignment(assignment.id, { is_published })));
  }

  return (
    <>
      <PageHeader
        title={assignment.title}
        meta={
          <>
            <span>{assignment.is_published ? "Published" : "Draft, students cannot see it"}</span>
            <span>{plural(assignment.test_cases.length, "test")}</span>
            <span>{plural(Number(formatNumber(assignment.max_score)), "point")}</span>
            {assignment.due_at && <span>Due {formatDateTime(assignment.due_at)}</span>}
          </>
        }
      >
        {assignment.is_published ? (
          <button type="button" className="btn" disabled={action.busy !== null} onClick={() => setPublished(false)}>
            Unpublish
          </button>
        ) : (
          <button
            type="button"
            className="btn primary"
            disabled={action.busy !== null || noTests}
            title={noTests ? "Add a test first" : undefined}
            onClick={() => setPublished(true)}
          >
            Publish
          </button>
        )}
      </PageHeader>
      <Messages error={action.error} />
      {assignment.stale_submission_count > 0 && tab !== "regrade" && (
        <div className="message warn between">
          <span>
            {plural(assignment.stale_submission_count, "submission was", "submissions were")} graded before the last change to the tests or rules
          </span>
          <Link href={`${base}/regrade`} className="btn small">
            Re-grade
          </Link>
        </div>
      )}
      <Tabs base={base} current={tab} items={TEACHING_TABS} />
      {tab === "tests" ? (
        <TestsTab assignment={assignment} reload={reload} />
      ) : tab === "try" ? (
        <div className="form-page wide">
          {noTests ? <Empty title="Add a test first" /> : <Workspace assignment={assignment} attemptsLeft={null} />}
        </div>
      ) : tab === "analytics" ? (
        <AnalyticsTab assignment={assignment} />
      ) : tab === "similarity" ? (
        <SimilarityTab assignment={assignment} />
      ) : tab === "regrade" ? (
        <RegradeTab assignment={assignment} reload={reload} />
      ) : tab === "settings" ? (
        <SettingsTab assignment={assignment} onChange={onChange} />
      ) : (
        <AllSubmissions assignment={assignment} />
      )}
    </>
  );
}

function AllSubmissions({ assignment }: { assignment: Assignment }) {
  const { data, error, reload } = useLoad(() => api.listSubmissions(assignment.id), [assignment.id]);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [latestOnly, setLatestOnly] = useState(true);
  if (!data) return <Pending error={error} retry={reload} />;
  if (data.length === 0) return <Empty title="No submissions yet" />;

  const seen = new Set<number>();
  const newest = data.filter((s) => !seen.has(s.student_id) && seen.add(s.student_id));
  const needle = query.trim().toLowerCase();
  const visible = (latestOnly ? newest : data).filter(
    (s) => (!status || s.status === status) && `${s.student_name} ${s.student_email}`.toLowerCase().includes(needle)
  );

  return (
    <>
      <div className="toolbar">
        <div className="actions">
          <input type="search" placeholder="Search" aria-label="Search students" value={query} onChange={(e) => setQuery(e.target.value)} />
          <select aria-label="Result" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">Any result</option>
            <option value="passed">Passed</option>
            <option value="partial">Partly passed</option>
            <option value="failed">Failed</option>
            <option value="runtime_error">Crashed</option>
            <option value="timeout">Timed out</option>
            <option value="compile_error">Did not compile</option>
          </select>
          <label className="check">
            <input type="checkbox" checked={latestOnly} onChange={(e) => setLatestOnly(e.target.checked)} />
            Latest per student
          </label>
        </div>
        <span className="muted">
          {visible.length} of {plural(data.length, "submission")}
        </span>
      </div>
      {visible.length === 0 ? <Empty title="Nothing matches these filters" /> : <SubmissionRows submissions={visible} showStudent />}
    </>
  );
}

function SettingsTab({ assignment, onChange }: { assignment: Assignment; onChange: (assignment: Assignment) => void }) {
  const action = useAction();
  return (
    <div className="form-page">
      <AssignmentForm
        initial={assignment}
        submitLabel="Save settings"
        busy={action.busy !== null}
        onSave={(settings) =>
          action.run("save", async () => {
            onChange(await api.updateAssignment(assignment.id, settings));
            return "Settings saved";
          })
        }
      />
      <Messages error={action.error} notice={action.notice} />
      <div className="panel pad between">
        <p>
          Delete this assignment and its submissions {assignment.is_published && <Tag>Published</Tag>}
        </p>
        <ConfirmButton
          label="Delete assignment"
          title={`Delete ${assignment.title}?`}
          body="Its tests, submissions and grades are deleted. This cannot be undone."
          action="Delete assignment"
          onConfirm={() =>
            action.run("delete", async () => {
              await api.deleteAssignment(assignment.id);
              navigate(`/courses/${assignment.course_id}`, { replace: true });
            })
          }
        />
      </div>
    </div>
  );
}
