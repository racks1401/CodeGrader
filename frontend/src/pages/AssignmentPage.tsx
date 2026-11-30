import { useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { api } from "../api";
import type { Assignment, DryRunOut, Submission, User } from "../types";

interface AssignmentPageProps {
  assignmentId: number;
  user: User;
  onBack: () => void;
}

const DEFAULT_SNIPPETS: Record<string, string> = {
  python: "# Read from stdin and print to stdout\n",
  node: "// Read from fd 0 (stdin) and console.log to stdout\nconst fs = require('fs');\n",
  java:
    "import java.util.*;\n\npublic class Main {\n  public static void main(String[] args) {\n    Scanner sc = new Scanner(System.in);\n  }\n}\n",
};

export function AssignmentPage({ assignmentId, user, onBack }: AssignmentPageProps) {
  const [assignment, setAssignment] = useState<Assignment | null>(null);
  const [submissions, setSubmissions] = useState<Submission[]>([]);
  const [activeSub, setActiveSub] = useState<Submission | null>(null);
  const [dryRunResult, setDryRunResult] = useState<DryRunOut | null>(null);
  const [language, setLanguage] = useState("python");
  const [sourceCode, setSourceCode] = useState(DEFAULT_SNIPPETS.python);
  const [submitting, setSubmitting] = useState(false);
  const [dryRunning, setDryRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Instructor manual grading & inline comment state
  const [manualAdj, setManualAdj] = useState<number>(0);
  const [overrideScore, setOverrideScore] = useState<string>("");
  const [overrideReason, setOverrideReason] = useState<string>("");
  const [commentLine, setCommentLine] = useState<number>(1);
  const [commentText, setCommentText] = useState<string>("");

  function templateForLanguage(a: Assignment, lang: string): string {
    return a.starter_code?.[lang] || DEFAULT_SNIPPETS[lang] || "";
  }

  async function loadData() {
    setError(null);
    try {
      const [a, subs] = await Promise.all([
        api.getAssignment(assignmentId),
        api.listSubmissions(assignmentId),
      ]);
      setAssignment(a);
      const initialLang = a.allowed_languages[0] || "python";
      setLanguage(initialLang);
      setSubmissions(subs);
      if (subs.length > 0) {
        setActiveSub(subs[0]);
        setSourceCode(subs[0].source_code);
        setLanguage(subs[0].language);
        syncManualFields(subs[0]);
      } else {
        setSourceCode(templateForLanguage(a, initialLang));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load assignment");
    }
  }

  function syncManualFields(sub: Submission) {
    setManualAdj(sub.manual_adjustment_points);
    setOverrideScore(sub.override_score !== null ? String(sub.override_score) : "");
    setOverrideReason(sub.override_reason || "");
  }

  useEffect(() => {
    void loadData();
  }, [assignmentId]);

  function handleLanguageChange(nextLang: string) {
    setLanguage(nextLang);
    if (assignment && !activeSub) {
      setSourceCode(templateForLanguage(assignment, nextLang));
    }
  }

  function handleLoadStarter() {
    if (!assignment) return;
    setSourceCode(templateForLanguage(assignment, language));
  }

  function handleFileUpload(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    file.text().then(setSourceCode).catch(() => setError("Failed to read uploaded file"));
  }

  async function handleDryRun() {
    setDryRunning(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.dryRun(assignmentId, language, sourceCode);
      setDryRunResult(res);
      setNotice("Dry-run completed on public test cases (no graded attempt consumed).");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Dry-run failed");
    } finally {
      setDryRunning(false);
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const sub = await api.submitSolution(assignmentId, language, sourceCode);
      setActiveSub(sub);
      setDryRunResult(null);
      syncManualFields(sub);
      setSubmissions((prev) => [sub, ...prev]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Submission failed");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleSaveManualGrade(e: FormEvent) {
    e.preventDefault();
    if (!activeSub) return;
    setError(null);
    setNotice(null);
    try {
      const parsedOverride = overrideScore.trim() === "" ? null : Number(overrideScore);
      const updated = await api.updateManualGrade(activeSub.id, {
        manual_adjustment_points: manualAdj,
        override_score: parsedOverride,
        clear_override: parsedOverride === null && activeSub.override_score !== null,
        override_reason: overrideReason,
      });
      setActiveSub(updated);
      setSubmissions((prev) => prev.map((s) => (s.id === updated.id ? updated : s)));
      setNotice("Manual grading adjustments saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save manual grade");
    }
  }

  async function handleAddComment(e: FormEvent) {
    e.preventDefault();
    if (!activeSub) return;
    setError(null);
    try {
      const added = await api.addSubmissionComment(activeSub.id, commentLine, commentText);
      const updated = { ...activeSub, comments: [...activeSub.comments, added] };
      setActiveSub(updated);
      setSubmissions((prev) => prev.map((s) => (s.id === updated.id ? updated : s)));
      setCommentText("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add inline comment");
    }
  }

  async function handleDeleteComment(commentId: number) {
    if (!activeSub) return;
    try {
      await api.deleteSubmissionComment(commentId);
      const updated = {
        ...activeSub,
        comments: activeSub.comments.filter((c) => c.id !== commentId),
      };
      setActiveSub(updated);
      setSubmissions((prev) => prev.map((s) => (s.id === updated.id ? updated : s)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete comment");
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

  const codeLines = activeSub ? activeSub.source_code.split("\n") : [];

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
          Comparator: <strong>{assignment.comparator_type}</strong>
          {assignment.comparator_type === "float_tolerance" ? ` (ε=${assignment.float_epsilon})` : ""}
          {" • "}Time: {assignment.time_limit_ms} ms • Policy: {assignment.grading_policy}
          {assignment.due_at ? ` • Due: ${new Date(assignment.due_at).toLocaleString()}` : ""}
        </div>
      </div>

      {assignment.late_penalty_per_day_pct > 0 && (
        <div className="alert" style={{ background: "#eff6ff", border: "1px solid #bfdbfe" }}>
          Late policy: {assignment.grace_minutes}m grace period,{" "}
          {assignment.late_penalty_per_day_pct}% penalty per late day
          {assignment.hard_cutoff_at
            ? ` • Hard cutoff: ${new Date(assignment.hard_cutoff_at).toLocaleString()}`
            : ""}
        </div>
      )}

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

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
                    Hidden test case — inputs and expected output are masked.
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
                    <th>Lang</th>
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
                      onClick={() => {
                        setActiveSub(s);
                        syncManualFields(s);
                      }}
                    >
                      <td>#{s.id}</td>
                      {user.role === "instructor" && <td>{s.student_name}</td>}
                      <td>{s.language}</td>
                      <td>
                        <span className={`badge badge-${s.status}`}>{s.status}</span>
                        {s.is_late && (
                          <span className="badge badge-partial" style={{ marginLeft: "0.3rem" }}>
                            -{s.late_penalty_pct}%
                          </span>
                        )}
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
                  <select value={language} onChange={(e) => handleLanguageChange(e.target.value)}>
                    {assignment.allowed_languages.map((lang) => (
                      <option key={lang} value={lang}>
                        {lang}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={handleLoadStarter}
                  >
                    Load Starter
                  </button>
                  <label className="btn btn-secondary btn-sm" style={{ cursor: "pointer" }}>
                    Upload
                    <input
                      type="file"
                      accept=".py,.js,.java,.txt"
                      onChange={handleFileUpload}
                      hidden
                    />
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
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={handleDryRun}
                  disabled={dryRunning || submitting}
                >
                  {dryRunning ? "Running Public..." : "Test Public Cases"}
                </button>
                <button className="btn" type="submit" disabled={submitting || dryRunning}>
                  {submitting ? "Grading..." : "Submit Solution"}
                </button>
              </div>
            </form>
          </div>

          {dryRunResult && (
            <div className="card" style={{ borderColor: "#93c5fd" }}>
              <div className="between">
                <h3 style={{ margin: 0 }}>Public Dry-Run Preview ({dryRunResult.language})</h3>
                <div className="row">
                  <span className={`badge badge-${dryRunResult.status}`}>{dryRunResult.status}</span>
                  <strong>
                    {dryRunResult.public_score} / {dryRunResult.public_max_score} public pts
                  </strong>
                </div>
              </div>
              {dryRunResult.compile_error_excerpt && (
                <pre className="mono-box" style={{ color: "var(--danger)" }}>
                  {dryRunResult.compile_error_excerpt}
                </pre>
              )}
              {dryRunResult.results.map((r) => (
                <div key={r.id} className="test-item">
                  <div className="between">
                    <strong>{r.test_case_name}</strong>
                    <div className="row">
                      <span className="muted">{r.duration_ms} ms</span>
                      <span className={`badge badge-${r.status}`}>{r.status}</span>
                    </div>
                  </div>
                  <div className="grid-2" style={{ marginTop: "0.45rem" }}>
                    <div>
                      <span className="muted">Expected</span>
                      <pre className="mono-box">{r.expected_stdout ?? "(empty)"}</pre>
                    </div>
                    <div>
                      <span className="muted">Actual</span>
                      <pre className="mono-box">{r.actual_stdout ?? "(empty)"}</pre>
                    </div>
                  </div>
                  {r.stderr_excerpt && (
                    <pre className="mono-box" style={{ color: "var(--danger)", marginTop: "0.4rem" }}>
                      {r.stderr_excerpt}
                    </pre>
                  )}
                </div>
              ))}
            </div>
          )}

          {activeSub && (
            <div className="card">
              <div className="between">
                <h3 style={{ margin: 0 }}>
                  Submission #{activeSub.id} ({activeSub.language})
                </h3>
                <div className="row">
                  <span className={`badge badge-${activeSub.status}`}>{activeSub.status}</span>
                  <strong>
                    {activeSub.total_score} / {activeSub.max_score} pts
                  </strong>
                </div>
              </div>

              <div className="muted" style={{ marginTop: "0.4rem" }}>
                Raw: <strong>{activeSub.raw_score}</strong> • Late Penalty:{" "}
                <strong>
                  {activeSub.late_penalty_pct}%{activeSub.is_late ? ` (${activeSub.late_days}d late)` : ""}
                </strong>{" "}
                • After Penalty: <strong>{activeSub.final_score}</strong>
                {activeSub.manual_adjustment_points !== 0 &&
                  ` • Manual Adj: ${activeSub.manual_adjustment_points > 0 ? "+" : ""}${activeSub.manual_adjustment_points}`}
                {activeSub.override_score !== null &&
                  ` • Override: ${activeSub.override_score} (${activeSub.override_reason})`}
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
                      {r.output_truncated && (
                        <span className="badge badge-partial">Output Truncated</span>
                      )}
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

              {/* Inline code view & feedback comments */}
              <div style={{ marginTop: "1rem", borderTop: "1px solid var(--border)", paddingTop: "0.85rem" }}>
                <h4>Submitted Source & Inline Feedback ({activeSub.comments.length})</h4>
                <div className="mono-box" style={{ maxHeight: "260px", overflowY: "auto", fontFamily: "var(--mono)", fontSize: "0.8rem", background: "#f8fafc", border: "1px solid var(--border)", borderRadius: "6px", padding: "0.5rem" }}>
                  {codeLines.map((line, i) => {
                    const lineNo = i + 1;
                    const lineComments = activeSub.comments.filter((c) => c.line_number === lineNo);
                    return (
                      <div key={lineNo}>
                        <div style={{ display: "flex", gap: "0.75rem" }}>
                          <span style={{ color: "#94a3b8", minWidth: "28px", textAlign: "right", userSelect: "none" }}>
                            {lineNo}
                          </span>
                          <span style={{ whiteSpace: "pre-wrap" }}>{line || " "}</span>
                        </div>
                        {lineComments.map((c) => (
                          <div
                            key={c.id}
                            style={{
                              margin: "0.2rem 0 0.35rem 2.2rem",
                              padding: "0.35rem 0.6rem",
                              background: "#fef3c7",
                              borderLeft: "3px solid #d97706",
                              borderRadius: "4px",
                              display: "flex",
                              justifyContent: "space-between",
                              alignItems: "center",
                            }}
                          >
                            <span>
                              <strong>{c.author_name}:</strong> {c.comment_text}
                            </span>
                            {user.role === "instructor" && (
                              <button
                                type="button"
                                className="btn btn-danger btn-sm"
                                onClick={() => handleDeleteComment(c.id)}
                              >
                                ×
                              </button>
                            )}
                          </div>
                        ))}
                      </div>
                    );
                  })}
                </div>

                {user.role === "instructor" && (
                  <div style={{ marginTop: "0.9rem" }} className="grid-2">
                    <form onSubmit={handleSaveManualGrade} className="test-item">
                      <strong>Manual Rubric & Score Override</strong>
                      <div className="field" style={{ marginTop: "0.5rem" }}>
                        <label>Code-Quality Adjustment Points</label>
                        <input
                          type="number"
                          step="0.5"
                          value={manualAdj}
                          onChange={(e) => setManualAdj(Number(e.target.value))}
                        />
                      </div>
                      <div className="field">
                        <label>Override Score (optional)</label>
                        <input
                          type="number"
                          step="0.5"
                          placeholder="Leave blank to use computed score"
                          value={overrideScore}
                          onChange={(e) => setOverrideScore(e.target.value)}
                        />
                      </div>
                      <div className="field">
                        <label>Audit Reason (required for override)</label>
                        <input
                          value={overrideReason}
                          onChange={(e) => setOverrideReason(e.target.value)}
                          placeholder="e.g. Partial credit for algorithm"
                        />
                      </div>
                      <button type="submit" className="btn btn-sm">
                        Save Adjustment
                      </button>
                    </form>

                    <form onSubmit={handleAddComment} className="test-item">
                      <strong>Add Inline Feedback Comment</strong>
                      <div className="field" style={{ marginTop: "0.5rem" }}>
                        <label>Line Number</label>
                        <input
                          type="number"
                          min={1}
                          max={Math.max(codeLines.length, 1)}
                          value={commentLine}
                          onChange={(e) => setCommentLine(Number(e.target.value))}
                          required
                        />
                      </div>
                      <div className="field">
                        <label>Comment</label>
                        <textarea
                          rows={2}
                          value={commentText}
                          onChange={(e) => setCommentText(e.target.value)}
                          placeholder="Feedback on this line..."
                          required
                        />
                      </div>
                      <button type="submit" className="btn btn-sm">
                        Attach Comment
                      </button>
                    </form>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
