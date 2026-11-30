import { useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { api } from "../api";
import type { Assignment, Submission, User } from "../types";

interface AssignmentPageProps {
  assignmentId: number;
  user: User;
  onBack: () => void;
}

export function AssignmentPage({ assignmentId, user, onBack }: AssignmentPageProps) {
  const [assignment, setAssignment] = useState<Assignment | null>(null);
  const [submissions, setSubmissions] = useState<Submission[]>([]);
  const [activeSub, setActiveSub] = useState<Submission | null>(null);
  const [language, setLanguage] = useState("python");
  const [sourceCode, setSourceCode] = useState(
    "# Write your solution reading from stdin and printing to stdout\n"
  );
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadData() {
    setError(null);
    try {
      const [a, subs] = await Promise.all([
        api.getAssignment(assignmentId),
        api.listSubmissions(assignmentId),
      ]);
      setAssignment(a);
      if (a.allowed_languages.length > 0) {
        setLanguage(a.allowed_languages[0]);
      }
      setSubmissions(subs);
      if (subs.length > 0) {
        setActiveSub(subs[0]);
        setSourceCode(subs[0].source_code);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load assignment");
    }
  }

  useEffect(() => {
    void loadData();
  }, [assignmentId]);

  function handleFileUpload(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    file.text().then(setSourceCode).catch(() => setError("Failed to read uploaded file"));
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const sub = await api.submitSolution(assignmentId, language, sourceCode);
      setActiveSub(sub);
      setSubmissions((prev) => [sub, ...prev]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Submission failed");
    } finally {
      setSubmitting(false);
    }
  }

  if (!assignment) {
    return (
      <div className="card">
        <button className="btn btn-secondary btn-sm" onClick={onBack}>
          ← Back to Courses
        </button>
        <p>{error ? error : "Loading assignment..."}</p>
      </div>
    );
  }

  return (
    <div>
      <div className="between" style={{ marginBottom: "1rem" }}>
        <div className="row">
          <button className="btn btn-secondary btn-sm" onClick={onBack}>
            ← Back
          </button>
          <h2 style={{ margin: 0 }}>{assignment.title}</h2>
        </div>
        <div className="muted">
          Time limit: {assignment.time_limit_ms} ms • Max score: {assignment.max_score}
          {assignment.due_at ? ` • Due: ${new Date(assignment.due_at).toLocaleString()}` : ""}
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      <div className="split-workspace">
        <div>
          <div className="card">
            <h3>Problem Specification</h3>
            <div style={{ whiteSpace: "pre-wrap" }}>{assignment.description}</div>

            <h4 style={{ marginTop: "1.1rem", marginBottom: "0.4rem" }}>
              Test Cases ({assignment.test_cases.length})
            </h4>
            {assignment.test_cases.map((tc) => (
              <div key={tc.id} className="test-item">
                <div className="between">
                  <strong>{tc.name}</strong>
                  <span className={`badge ${tc.is_hidden ? "badge-partial" : "badge-info"}`}>
                    {tc.is_hidden ? "Hidden" : "Public"} • {tc.points} pts
                  </span>
                </div>
                {!tc.is_hidden || user.role === "instructor" ? (
                  <div className="grid-2" style={{ marginTop: "0.5rem" }}>
                    <div>
                      <span className="muted">stdin</span>
                      <pre className="mono-box">{tc.stdin_text || "(empty)"}</pre>
                    </div>
                    <div>
                      <span className="muted">expected stdout</span>
                      <pre className="mono-box">{tc.expected_stdout || "(empty)"}</pre>
                    </div>
                  </div>
                ) : (
                  <div className="muted" style={{ marginTop: "0.35rem" }}>
                    Hidden test case — inputs and expected output are masked for students.
                  </div>
                )}
              </div>
            ))}
          </div>

          <div className="card">
            <h3>Submission History ({submissions.length})</h3>
            {submissions.length === 0 ? (
              <p className="muted">No submissions yet.</p>
            ) : (
              <table>
                <thead>
                  <tr>
                    <th>#</th>
                    {user.role === "instructor" && <th>Student</th>}
                    <th>Status</th>
                    <th>Score</th>
                    <th>Submitted</th>
                  </tr>
                </thead>
                <tbody>
                  {submissions.map((s) => (
                    <tr
                      key={s.id}
                      style={{
                        cursor: "pointer",
                        background: activeSub?.id === s.id ? "#eff6ff" : undefined,
                      }}
                      onClick={() => setActiveSub(s)}
                    >
                      <td>#{s.id}</td>
                      {user.role === "instructor" && <td>{s.student_name}</td>}
                      <td>
                        <span className={`badge badge-${s.status}`}>{s.status}</span>
                      </td>
                      <td>
                        {s.total_score} / {s.max_score}
                      </td>
                      <td className="muted">{new Date(s.submitted_at).toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>

        <div>
          <div className="card">
            <form onSubmit={handleSubmit}>
              <div className="between" style={{ marginBottom: "0.75rem" }}>
                <h3 style={{ margin: 0 }}>Code Editor</h3>
                <div className="row">
                  <select value={language} onChange={(e) => setLanguage(e.target.value)}>
                    {assignment.allowed_languages.map((lang) => (
                      <option key={lang} value={lang}>
                        {lang}
                      </option>
                    ))}
                  </select>
                  <label className="btn btn-secondary btn-sm" style={{ cursor: "pointer" }}>
                    Upload File
                    <input type="file" accept=".py,.txt" onChange={handleFileUpload} hidden />
                  </label>
                </div>
              </div>

              <div className="field">
                <textarea
                  className="code-editor"
                  value={sourceCode}
                  onChange={(e) => setSourceCode(e.target.value)}
                  spellCheck={false}
                  required
                />
              </div>

              <div className="between">
                <span className="muted">Executed in an isolated temporary directory</span>
                <button className="btn" type="submit" disabled={submitting}>
                  {submitting ? "Grading..." : "Submit Solution"}
                </button>
              </div>
            </form>
          </div>

          {activeSub && (
            <div className="card">
              <div className="between">
                <h3 style={{ margin: 0 }}>
                  Submission #{activeSub.id} Results
                </h3>
                <div className="row">
                  <span className={`badge badge-${activeSub.status}`}>{activeSub.status}</span>
                  <strong>
                    {activeSub.total_score} / {activeSub.max_score} pts
                  </strong>
                </div>
              </div>

              {activeSub.compile_error_excerpt && (
                <pre className="mono-box" style={{ borderColor: "#fecaca", color: "var(--danger)" }}>
                  {activeSub.compile_error_excerpt}
                </pre>
              )}

              {activeSub.results.map((r) => (
                <div key={r.id} className="test-item">
                  <div className="between">
                    <strong>
                      {r.test_case_name} {r.is_hidden ? "(Hidden)" : "(Public)"}
                    </strong>
                    <div className="row">
                      <span className="muted">{r.duration_ms} ms</span>
                      <span>
                        {r.points_awarded} / {r.max_points} pts
                      </span>
                      <span className={`badge badge-${r.status}`}>{r.status}</span>
                    </div>
                  </div>

                  {r.is_hidden && user.role !== "instructor" ? (
                    <div className="muted" style={{ marginTop: "0.35rem" }}>
                      Hidden test details are masked.
                    </div>
                  ) : (
                    <>
                      <div className="grid-2" style={{ marginTop: "0.5rem" }}>
                        <div>
                          <span className="muted">Expected stdout</span>
                          <pre className="mono-box">{r.expected_stdout ?? "(empty)"}</pre>
                        </div>
                        <div>
                          <span className="muted">Actual stdout</span>
                          <pre className="mono-box">{r.actual_stdout ?? "(empty)"}</pre>
                        </div>
                      </div>
                      {r.stderr_excerpt && (
                        <div style={{ marginTop: "0.45rem" }}>
                          <span className="muted">stderr</span>
                          <pre className="mono-box" style={{ color: "var(--danger)" }}>
                            {r.stderr_excerpt}
                          </pre>
                        </div>
                      )}
                    </>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
