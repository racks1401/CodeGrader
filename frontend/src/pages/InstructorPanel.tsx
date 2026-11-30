import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import type { Assignment, Course, Enrollment, GradebookEntry } from "../types";

interface InstructorPanelProps {
  course: Course;
  onBack: () => void;
  onOpenAssignment: (assignmentId: number) => void;
}

interface DraftTestCase {
  name: string;
  stdin_text: string;
  expected_stdout: string;
  is_hidden: boolean;
  points: number;
}

export function InstructorPanel({
  course,
  onBack,
  onOpenAssignment,
}: InstructorPanelProps) {
  const [tab, setTab] = useState<"assignments" | "gradebook" | "students">("assignments");
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [enrollments, setEnrollments] = useState<Enrollment[]>([]);
  const [gradebook, setGradebook] = useState<GradebookEntry[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Enroll student form
  const [studentEmail, setStudentEmail] = useState("");

  // New assignment form
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [timeLimitMs, setTimeLimitMs] = useState(2000);
  const [draftTests, setDraftTests] = useState<DraftTestCase[]>([
    { name: "Public Sample 1", stdin_text: "", expected_stdout: "", is_hidden: false, points: 50 },
    { name: "Hidden Edge Case 1", stdin_text: "", expected_stdout: "", is_hidden: true, points: 50 },
  ]);

  // Add test case to existing assignment
  const [targetAssignmentId, setTargetAssignmentId] = useState<number | null>(null);
  const [tcName, setTcName] = useState("");
  const [tcStdin, setTcStdin] = useState("");
  const [tcStdout, setTcStdout] = useState("");
  const [tcHidden, setTcHidden] = useState(false);
  const [tcPoints, setTcPoints] = useState(20);

  async function loadAll() {
    setError(null);
    try {
      const [aList, eList, gbList] = await Promise.all([
        api.listAssignments(course.id),
        api.listEnrollments(course.id),
        api.getGradebook(course.id),
      ]);
      setAssignments(aList);
      setEnrollments(eList);
      setGradebook(gbList);
      if (aList.length > 0 && !targetAssignmentId) {
        setTargetAssignmentId(aList[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load instructor data");
    }
  }

  useEffect(() => {
    void loadAll();
  }, [course.id]);

  async function handleEnroll(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const enrolled = await api.enrollStudent(course.id, studentEmail);
      setEnrollments((prev) => [...prev, enrolled]);
      setStudentEmail("");
      setNotice(`Enrolled ${enrolled.student_name}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Enrollment failed");
    }
  }

  async function handleRemoveEnrollment(studentId: number) {
    setError(null);
    try {
      await api.removeEnrollment(course.id, studentId);
      setEnrollments((prev) => prev.filter((e) => e.student_id !== studentId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove student");
    }
  }

  async function handleCreateAssignment(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const totalPts = draftTests.reduce((acc, t) => acc + t.points, 0) || 100;
      const created = await api.createAssignment(course.id, {
        title,
        description,
        allowed_languages: ["python"],
        time_limit_ms: timeLimitMs,
        max_score: totalPts,
        due_at: null,
        is_published: true,
        test_cases: draftTests.map((t, idx) => ({ ...t, order_index: idx })),
      });
      setAssignments((prev) => [...prev, created]);
      setTargetAssignmentId(created.id);
      setTitle("");
      setDescription("");
      setNotice(`Created assignment "${created.title}"`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create assignment");
    }
  }

  async function handleAddTestCase(e: FormEvent) {
    e.preventDefault();
    if (!targetAssignmentId) return;
    setError(null);
    setNotice(null);
    try {
      await api.addTestCase(targetAssignmentId, {
        name: tcName,
        stdin_text: tcStdin,
        expected_stdout: tcStdout,
        is_hidden: tcHidden,
        points: tcPoints,
        order_index: 99,
      });
      setTcName("");
      setTcStdin("");
      setTcStdout("");
      setNotice("Test case added");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add test case");
    }
  }

  async function handleDeleteTestCase(testCaseId: number) {
    try {
      await api.deleteTestCase(testCaseId);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete test case");
    }
  }

  return (
    <div>
      <div className="between" style={{ marginBottom: "1rem" }}>
        <div className="row">
          <button className="btn btn-secondary btn-sm" onClick={onBack}>
            ← Courses
          </button>
          <h2 style={{ margin: 0 }}>
            Instructor Panel: {course.code} — {course.title}
          </h2>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="tabs">
        <button
          className={`tab-btn ${tab === "assignments" ? "active" : ""}`}
          onClick={() => setTab("assignments")}
        >
          Assignments & Tests ({assignments.length})
        </button>
        <button
          className={`tab-btn ${tab === "gradebook" ? "active" : ""}`}
          onClick={() => setTab("gradebook")}
        >
          Gradebook
        </button>
        <button
          className={`tab-btn ${tab === "students" ? "active" : ""}`}
          onClick={() => setTab("students")}
        >
          Enrolled Students ({enrollments.length})
        </button>
      </div>

      {tab === "assignments" && (
        <div className="grid-2">
          <div className="card">
            <h3>Create Assignment</h3>
            <form onSubmit={handleCreateAssignment}>
              <div className="field">
                <label>Title</label>
                <input value={title} onChange={(e) => setTitle(e.target.value)} required />
              </div>
              <div className="field">
                <label>Problem Description</label>
                <textarea
                  rows={4}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  required
                />
              </div>
              <div className="field">
                <label>Time Limit (ms)</label>
                <input
                  type="number"
                  value={timeLimitMs}
                  min={100}
                  max={30000}
                  onChange={(e) => setTimeLimitMs(Number(e.target.value))}
                />
              </div>

              <h4>Initial Test Cases</h4>
              {draftTests.map((t, idx) => (
                <div key={idx} className="test-item">
                  <div className="row" style={{ marginBottom: "0.4rem" }}>
                    <input
                      placeholder="Test name"
                      value={t.name}
                      onChange={(e) => {
                        const copy = [...draftTests];
                        copy[idx].name = e.target.value;
                        setDraftTests(copy);
                      }}
                      style={{ flex: 1 }}
                      required
                    />
                    <input
                      type="number"
                      value={t.points}
                      onChange={(e) => {
                        const copy = [...draftTests];
                        copy[idx].points = Number(e.target.value);
                        setDraftTests(copy);
                      }}
                      style={{ width: "80px" }}
                    />
                    <label className="row" style={{ fontSize: "0.82rem" }}>
                      <input
                        type="checkbox"
                        checked={t.is_hidden}
                        onChange={(e) => {
                          const copy = [...draftTests];
                          copy[idx].is_hidden = e.target.checked;
                          setDraftTests(copy);
                        }}
                      />
                      Hidden
                    </label>
                  </div>
                  <div className="grid-2">
                    <textarea
                      rows={2}
                      placeholder="stdin"
                      value={t.stdin_text}
                      onChange={(e) => {
                        const copy = [...draftTests];
                        copy[idx].stdin_text = e.target.value;
                        setDraftTests(copy);
                      }}
                    />
                    <textarea
                      rows={2}
                      placeholder="expected stdout"
                      value={t.expected_stdout}
                      onChange={(e) => {
                        const copy = [...draftTests];
                        copy[idx].expected_stdout = e.target.value;
                        setDraftTests(copy);
                      }}
                    />
                  </div>
                </div>
              ))}

              <div className="row" style={{ marginTop: "0.85rem" }}>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() =>
                    setDraftTests((prev) => [
                      ...prev,
                      {
                        name: `Test ${prev.length + 1}`,
                        stdin_text: "",
                        expected_stdout: "",
                        is_hidden: false,
                        points: 20,
                      },
                    ])
                  }
                >
                  + Add Draft Test
                </button>
                <button type="submit" className="btn">
                  Publish Assignment
                </button>
              </div>
            </form>
          </div>

          <div>
            <div className="card">
              <h3>Add Test Case to Existing Assignment</h3>
              <form onSubmit={handleAddTestCase}>
                <div className="field">
                  <label>Assignment</label>
                  <select
                    value={targetAssignmentId ?? ""}
                    onChange={(e) => setTargetAssignmentId(Number(e.target.value))}
                  >
                    {assignments.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.title}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="row">
                  <input
                    placeholder="Test case name"
                    value={tcName}
                    onChange={(e) => setTcName(e.target.value)}
                    style={{ flex: 1 }}
                    required
                  />
                  <input
                    type="number"
                    value={tcPoints}
                    onChange={(e) => setTcPoints(Number(e.target.value))}
                    style={{ width: "85px" }}
                  />
                  <label className="row">
                    <input
                      type="checkbox"
                      checked={tcHidden}
                      onChange={(e) => setTcHidden(e.target.checked)}
                    />
                    Hidden
                  </label>
                </div>
                <div className="grid-2" style={{ marginTop: "0.6rem" }}>
                  <textarea
                    rows={2}
                    placeholder="stdin"
                    value={tcStdin}
                    onChange={(e) => setTcStdin(e.target.value)}
                  />
                  <textarea
                    rows={2}
                    placeholder="expected stdout"
                    value={tcStdout}
                    onChange={(e) => setTcStdout(e.target.value)}
                  />
                </div>
                <button className="btn btn-sm" type="submit" style={{ marginTop: "0.7rem" }}>
                  Add Test Case
                </button>
              </form>
            </div>

            <div className="card">
              <h3>Course Assignments</h3>
              {assignments.map((a) => (
                <div key={a.id} className="test-item">
                  <div className="between">
                    <strong>{a.title}</strong>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => onOpenAssignment(a.id)}
                    >
                      Inspect / Test
                    </button>
                  </div>
                  <div style={{ marginTop: "0.45rem" }}>
                    {a.test_cases.map((tc) => (
                      <div key={tc.id} className="between" style={{ padding: "0.2rem 0" }}>
                        <span>
                          {tc.name} ({tc.points} pts){" "}
                          <span className={`badge ${tc.is_hidden ? "badge-partial" : "badge-info"}`}>
                            {tc.is_hidden ? "Hidden" : "Public"}
                          </span>
                        </span>
                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          onClick={() => handleDeleteTestCase(tc.id)}
                        >
                          Remove
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {tab === "gradebook" && (
        <div className="card">
          <h3>Course Gradebook</h3>
          <table>
            <thead>
              <tr>
                <th>Student</th>
                <th>Assignment</th>
                <th>Attempts</th>
                <th>Best Score</th>
                <th>Latest Score</th>
                <th>Latest Status</th>
              </tr>
            </thead>
            <tbody>
              {gradebook.map((row, idx) => (
                <tr key={`${row.student_id}-${row.assignment_id}-${idx}`}>
                  <td>
                    <strong>{row.student_name}</strong>
                    <div className="muted">{row.student_email}</div>
                  </td>
                  <td>{row.assignment_title}</td>
                  <td>{row.submission_count}</td>
                  <td>
                    {row.best_score} / {row.max_score}
                  </td>
                  <td>
                    {row.latest_score} / {row.max_score}
                  </td>
                  <td>
                    {row.latest_status ? (
                      <span className={`badge badge-${row.latest_status}`}>{row.latest_status}</span>
                    ) : (
                      <span className="muted">No submission</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "students" && (
        <div className="card">
          <h3>Enroll Student</h3>
          <form onSubmit={handleEnroll} className="row" style={{ marginBottom: "1rem" }}>
            <input
              type="email"
              placeholder="Student email (e.g. alice@codegrader.edu)"
              value={studentEmail}
              onChange={(e) => setStudentEmail(e.target.value)}
              style={{ flex: 1, maxWidth: "360px" }}
              required
            />
            <button className="btn" type="submit">
              Enroll Student
            </button>
          </form>

          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Email</th>
                <th>Enrolled</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {enrollments.map((enr) => (
                <tr key={enr.id}>
                  <td>{enr.student_name}</td>
                  <td>{enr.student_email}</td>
                  <td className="muted">{new Date(enr.created_at).toLocaleDateString()}</td>
                  <td>
                    <button
                      type="button"
                      className="btn btn-danger btn-sm"
                      onClick={() => handleRemoveEnrollment(enr.student_id)}
                    >
                      Remove
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
