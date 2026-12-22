import { Plus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api } from "../api";
import { ConfirmButton, Empty, Field, MarkStrip, Messages, PageHeader, Pending, Score, Tabs, Tag } from "../components/ui";
import { formatDate, formatDateTime, formatNumber, lateState, plural, relativeTime } from "../format";
import { useAction, useApp, useLanguageLabel, useLoad, useTitle } from "../hooks";
import { Link, navigate } from "../router";
import type { Assignment, BulkEnrollResult, Course, GradebookEntry } from "../types";

export function CoursePage({ courseId, tab = "assignments" }: { courseId: number; tab?: string }) {
  const { user } = useApp();
  const teaches = user.role === "instructor";
  const { data: course, error, reload, setData } = useLoad(() => api.getCourse(courseId), [courseId]);
  useTitle(course?.code);
  if (!course) return <Pending error={error} retry={reload} />;

  return (
    <>
      <p className="crumbs">
        <Link href="/">Courses</Link>
      </p>
      <PageHeader
        title={course.title}
        meta={
          <>
            <span className="mono">{course.code}</span>
            <span>{teaches ? plural(course.student_count, "student") : course.instructor_name}</span>
          </>
        }
      >
        {teaches && (
          <Link href={`/courses/${courseId}/new`} className="btn primary">
            <Plus size={16} strokeWidth={1.5} aria-hidden />
            New assignment
          </Link>
        )}
      </PageHeader>
      {teaches && (
        <Tabs
          base={`/courses/${courseId}`}
          current={tab}
          items={[
            ["assignments", "Assignments"],
            ["gradebook", "Gradebook"],
            ["students", "Students"],
            ["settings", "Settings"],
          ]}
        />
      )}
      {!teaches ? (
        <StudentAssignments courseId={courseId} />
      ) : tab === "gradebook" ? (
        <Gradebook course={course} />
      ) : tab === "students" ? (
        <Students course={course} onChange={setData} />
      ) : tab === "settings" ? (
        <CourseSettings course={course} onChange={setData} />
      ) : (
        <TaughtAssignments courseId={courseId} />
      )}
    </>
  );
}

function DueText({ assignment }: { assignment: Assignment }) {
  if (!assignment.due_at) return <span>No due date</span>;
  const past = new Date(assignment.due_at).getTime() < Date.now();
  return (
    <span title={formatDateTime(assignment.due_at)}>
      {past ? "Was due" : "Due"} {relativeTime(assignment.due_at)}
    </span>
  );
}

function StudentAssignments({ courseId }: { courseId: number }) {
  const { data, error, reload } = useLoad(
    () => Promise.all([api.listAssignments(courseId), api.getMyGrades(courseId)]),
    [courseId]
  );
  if (!data) return <Pending error={error} retry={reload} />;
  const [assignments, grades] = data;
  if (assignments.length === 0) return <Empty title="No assignments yet" />;
  const total = grades.reduce((sum, g) => sum + g.effective_score, 0);
  const possible = grades.reduce((sum, g) => sum + g.max_score, 0);

  return (
    <>
      <ul className="rows panel">
        {assignments.map((a) => {
          const grade = grades.find((g) => g.assignment_id === a.id);
          const late = lateState(a);
          return (
            <li key={a.id}>
              <Link href={`/assignments/${a.id}`} className="row-link">
                <span className="grow">
                  <span className="row-title">{a.title}</span>
                  <span className="meta">
                    <DueText assignment={a} />
                    {late.kind === "closed" && <span>Closed</span>}
                    {grade && grade.submission_count > 0 && <span>{plural(grade.submission_count, "attempt")}</span>}
                  </span>
                </span>
                {grade && <MarkStrip marks={grade.marks} />}
                {grade?.submission_id ? (
                  <Score value={grade.effective_score} max={grade.max_score} />
                ) : (
                  <span className="score muted">Not submitted</span>
                )}
              </Link>
            </li>
          );
        })}
      </ul>
      <p className="total">
        Total so far <Score value={total} max={possible} />
      </p>
    </>
  );
}

function TaughtAssignments({ courseId }: { courseId: number }) {
  const { data: assignments, error, reload } = useLoad(() => api.listAssignments(courseId), [courseId]);
  const languageLabel = useLanguageLabel();
  if (!assignments) return <Pending error={error} retry={reload} />;
  if (assignments.length === 0) {
    return (
      <Empty title="No assignments yet">
        <Link href={`/courses/${courseId}/new`}>Write the first one</Link>
      </Empty>
    );
  }
  return (
    <ul className="rows panel">
      {assignments.map((a) => (
        <li key={a.id}>
          <Link href={`/assignments/${a.id}`} className="row-link">
            <span className="grow">
              <span className="row-title">{a.title}</span>
              <span className="meta">
                <DueText assignment={a} />
                <span>{plural(a.test_cases.length, "test")}</span>
                <span>{a.allowed_languages.map(languageLabel).join(", ")}</span>
              </span>
            </span>
            {a.stale_submission_count > 0 && <Tag tone="warn">Needs re-grading</Tag>}
            {!a.is_published && <Tag>Draft</Tag>}
            <span className="figure muted">{formatNumber(a.max_score)} points</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

function Gradebook({ course }: { course: Course }) {
  const { data: entries, error, reload } = useLoad(() => api.getGradebook(course.id), [course.id]);
  const [query, setQuery] = useState("");
  const action = useAction();
  if (!entries) return <Pending error={error} retry={reload} />;
  if (entries.length === 0) {
    return (
      <Empty title="Nothing to grade yet">
        <p>The gradebook needs at least one student and one published assignment</p>
      </Empty>
    );
  }

  const columns = [...new Map(entries.map((e) => [e.assignment_id, e])).values()];
  const students = new Map<number, GradebookEntry[]>();
  for (const e of entries) students.set(e.student_id, [...(students.get(e.student_id) ?? []), e]);
  const needle = query.trim().toLowerCase();
  const visible = [...students.values()].filter(([first]) =>
    `${first.student_name} ${first.student_email}`.toLowerCase().includes(needle)
  );

  function handleExport(format: "csv" | "grid" | "json") {
    void action.run("export", async () => {
      const url = URL.createObjectURL(await api.exportGradebook(course.id, format));
      const link = document.createElement("a");
      link.href = url;
      link.download = `${course.code}_gradebook${format === "csv" ? "_details" : ""}.${format === "json" ? "json" : "csv"}`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    });
  }

  return (
    <>
      <div className="toolbar">
        <input type="search" placeholder="Search" aria-label="Search students" value={query} onChange={(e) => setQuery(e.target.value)} />
        <div className="actions">
          <button type="button" className="btn small" onClick={() => handleExport("grid")}>
            Export CSV
          </button>
          <button type="button" className="btn small" onClick={() => handleExport("csv")}>
            Detailed CSV
          </button>
          <button type="button" className="btn small" onClick={() => handleExport("json")}>
            JSON
          </button>
        </div>
      </div>
      <Messages error={action.error} />
      <div className="table-wrap panel">
        <table className="gradebook">
          <thead>
            <tr>
              <th scope="col">Student</th>
              {columns.map((c) => (
                <th scope="col" key={c.assignment_id}>
                  <Link href={`/assignments/${c.assignment_id}`}>{c.assignment_title}</Link>
                </th>
              ))}
              <th scope="col" className="num">
                Total
              </th>
            </tr>
          </thead>
          <tbody>
            {visible.map((row) => (
              <tr key={row[0].student_id}>
                <th scope="row">
                  {row[0].student_name}
                  <span className="meta">{row[0].student_email}</span>
                </th>
                {row.map((cell) => (
                  <td key={cell.assignment_id}>
                    {cell.submission_id ? (
                      <Link href={`/submissions/${cell.submission_id}`} className="grade-cell">
                        <Score value={cell.effective_score} max={cell.max_score} />
                        <MarkStrip marks={cell.marks} />
                        {cell.marks.length === 0 && <span className="muted">Did not compile</span>}
                      </Link>
                    ) : (
                      <span className="muted">Not submitted</span>
                    )}
                  </td>
                ))}
                <td className="num">
                  <Score
                    value={row.reduce((sum, c) => sum + c.effective_score, 0)}
                    max={row.reduce((sum, c) => sum + c.max_score, 0)}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {visible.length === 0 && <Empty title="No student matches this search" />}
    </>
  );
}

function enrollSummary(result: BulkEnrollResult): string {
  const parts = [`${plural(result.enrolled.length, "student")} added`];
  if (result.already_enrolled.length) parts.push(`already in the course: ${result.already_enrolled.join(", ")}`);
  if (result.not_found.length) parts.push(`no student account: ${result.not_found.join(", ")}`);
  return parts.join("; ");
}

function Students({ course, onChange }: { course: Course; onChange: (course: Course) => void }) {
  const { data: enrollments, error, reload } = useLoad(() => api.listEnrollments(course.id), [course.id]);
  const [emails, setEmails] = useState("");
  const action = useAction();

  async function refresh() {
    await reload();
    onChange(await api.getCourse(course.id));
  }

  function handleAdd(event: FormEvent) {
    event.preventDefault();
    void action.run("add", async () => {
      const result = await api.enrollStudents(course.id, emails.split(/[\s,;]+/).filter(Boolean));
      setEmails(result.not_found.join("\n"));
      await refresh();
      return enrollSummary(result);
    });
  }

  return (
    <div className="with-aside">
      <section>
        <Messages error={action.error} notice={action.notice} />
        {!enrollments ? (
          <Pending error={error} retry={reload} />
        ) : enrollments.length === 0 ? (
          <Empty title="No students yet">
            <p>Share the join code or add students by email</p>
          </Empty>
        ) : (
          <ul className="rows panel">
            {enrollments.map((e) => (
              <li key={e.id} className="row">
                <span className="grow">
                  <span className="row-title">{e.student_name}</span>
                  <span className="meta">{e.student_email}</span>
                </span>
                <span className="muted">Joined {formatDate(e.created_at)}</span>
                <ConfirmButton
                  className="btn small"
                  label="Remove"
                  title={`Remove ${e.student_name}?`}
                  body="They lose access to the course. Their submissions stay and come back if you add them again."
                  action="Remove student"
                  onConfirm={() =>
                    action.run("remove", async () => {
                      await api.removeEnrollment(course.id, e.student_id);
                      await refresh();
                    })
                  }
                />
              </li>
            ))}
          </ul>
        )}
      </section>
      <aside className="stack">
        <div className="panel pad">
          <h2>Join code</h2>
          <p className="join-code">{course.join_code}</p>
          <div className="actions">
            <button
              type="button"
              className="btn small"
              onClick={() =>
                action.run("copy", async () => {
                  await navigator.clipboard.writeText(course.join_code ?? "");
                  return "Join code copied";
                })
              }
            >
              Copy
            </button>
            <ConfirmButton
              className="btn small"
              label="New code"
              title="Make a new join code?"
              body="The old code stops working right away. Students already in the course are not affected."
              action="Make new code"
              onConfirm={() => action.run("code", async () => onChange(await api.resetJoinCode(course.id)))}
            />
          </div>
        </div>
        <form className="panel pad" onSubmit={handleAdd}>
          <h2>Add by email</h2>
          <Field label="Student emails" hint="Students need an account first. Separate emails with a space, comma or new line.">
            <textarea rows={4} value={emails} onChange={(e) => setEmails(e.target.value)} required />
          </Field>
          <button className="btn primary" disabled={action.busy !== null}>
            Add students
          </button>
        </form>
      </aside>
    </div>
  );
}

function CourseSettings({ course, onChange }: { course: Course; onChange: (course: Course) => void }) {
  const [title, setTitle] = useState(course.title);
  const action = useAction();

  function handleSave(event: FormEvent) {
    event.preventDefault();
    void action.run("save", async () => {
      onChange(await api.renameCourse(course.id, title));
      return "Course saved";
    });
  }

  return (
    <div className="form-page">
      <Messages error={action.error} notice={action.notice} />
      <form className="panel pad" onSubmit={handleSave}>
        <Field label="Title">
          <input value={title} onChange={(e) => setTitle(e.target.value)} required minLength={2} maxLength={200} />
        </Field>
        <button className="btn primary" disabled={action.busy !== null}>
          Save
        </button>
      </form>
      <div className="panel pad between">
        <p>Delete this course with its assignments and every submission</p>
        <ConfirmButton
          label="Delete course"
          title={`Delete ${course.code}?`}
          body="All assignments, submissions and grades in this course are deleted. This cannot be undone."
          action="Delete course"
          onConfirm={() =>
            action.run("delete", async () => {
              await api.deleteCourse(course.id);
              navigate("/", { replace: true });
            })
          }
        />
      </div>
    </div>
  );
}
