import { useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { api } from "../api";
import type {
  Assignment,
  AssignmentAnalytics,
  ComparatorType,
  Course,
  Enrollment,
  GradebookEntry,
  GradingPolicy,
  RegradeRun,
  SimilarityPair,
} from "../types";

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
  const [tab, setTab] = useState<
    "assignments" | "gradebook" | "regrade" | "similarity" | "analytics" | "students"
  >("assignments");
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [enrollments, setEnrollments] = useState<Enrollment[]>([]);
  const [gradebook, setGradebook] = useState<GradebookEntry[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Enroll student form
  const [studentEmail, setStudentEmail] = useState("");

  // New assignment form (V2 fields)
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [timeLimitMs, setTimeLimitMs] = useState(3000);
  const [selectedLangs, setSelectedLangs] = useState<string[]>(["python", "node", "java"]);
  const [comparatorType, setComparatorType] = useState<ComparatorType>("whitespace_normalized");
  const [floatEpsilon, setFloatEpsilon] = useState(1e-6);
  const [dueAt, setDueAt] = useState("");
  const [graceMinutes, setGraceMinutes] = useState(15);
  const [latePenaltyPct, setLatePenaltyPct] = useState(10);
  const [hardCutoffAt, setHardCutoffAt] = useState("");
  const [gradingPolicy, setGradingPolicy] = useState<GradingPolicy>("best");
  const [starterPy, setStarterPy] = useState("");
  const [draftTests, setDraftTests] = useState<DraftTestCase[]>([
    { name: "Public Sample 1", stdin_text: "", expected_stdout: "", is_hidden: false, points: 50 },
    { name: "Hidden Edge Case 1", stdin_text: "", expected_stdout: "", is_hidden: true, points: 50 },
  ]);

  // Existing assignment target for test management / ZIP / regrade / similarity / analytics
  const [targetAssignmentId, setTargetAssignmentId] = useState<number | null>(null);
  const [tcName, setTcName] = useState("");
  const [tcStdin, setTcStdin] = useState("");
  const [tcStdout, setTcStdout] = useState("");
  const [tcHidden, setTcHidden] = useState(false);
  const [tcPoints, setTcPoints] = useState(20);

  // ZIP upload
  const [zipFile, setZipFile] = useState<File | null>(null);
  const [zipReplace, setZipReplace] = useState(false);

  // Regrade, Similarity, Analytics
  const [regradeReason, setRegradeReason] = useState("Updated test cases");
  const [regradeRuns, setRegradeRuns] = useState<RegradeRun[]>([]);
  const [regrading, setRegrading] = useState(false);
  const [similarityPairs, setSimilarityPairs] = useState<SimilarityPair[]>([]);
  const [analytics, setAnalytics] = useState<AssignmentAnalytics | null>(null);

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

  useEffect(() => {
    if (!targetAssignmentId) return;
    if (tab === "regrade") {
      api.listRegradeRuns(targetAssignmentId).then(setRegradeRuns).catch(() => {});
    } else if (tab === "similarity") {
      api.getSimilarity(targetAssignmentId, 0.25).then(setSimilarityPairs).catch(() => {});
    } else if (tab === "analytics") {
      api.getAnalytics(targetAssignmentId).then(setAnalytics).catch(() => {});
    }
  }, [tab, targetAssignmentId]);

  function toggleLang(lang: string) {
    setSelectedLangs((prev) =>
      prev.includes(lang) ? prev.filter((l) => l !== lang) : [...prev, lang]
    );
  }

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
      const starter: Record<string, string> = {};
      if (starterPy.trim()) starter.python = starterPy;
      const created = await api.createAssignment(course.id, {
        title,
        description,
        allowed_languages: selectedLangs.length > 0 ? selectedLangs : ["python"],
        time_limit_ms: timeLimitMs,
        max_score: totalPts,
        due_at: dueAt ? new Date(dueAt).toISOString() : null,
        is_published: true,
        comparator_type: comparatorType,
        float_epsilon: floatEpsilon,
        grace_minutes: graceMinutes,
        late_penalty_per_day_pct: latePenaltyPct,
        hard_cutoff_at: hardCutoffAt ? new Date(hardCutoffAt).toISOString() : null,
        grading_policy: gradingPolicy,
        starter_code: starter,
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

  async function handleUploadZip(e: FormEvent) {
    e.preventDefault();
    if (!targetAssignmentId || !zipFile) return;
    setError(null);
    setNotice(null);
    try {
      const added = await api.uploadTestCasesZip(targetAssignmentId, zipFile, zipReplace);
      setZipFile(null);
      setNotice(`Imported ${added.length} test cases from ZIP`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "ZIP upload failed");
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

  async function handleTriggerRegrade() {
    if (!targetAssignmentId) return;
    setRegrading(true);
    setError(null);
    setNotice(null);
    try {
      const run = await api.triggerRegrade(targetAssignmentId, regradeReason);
      setRegradeRuns((prev) => [run, ...prev]);
      setNotice(`Re-graded ${run.total_submissions} submissions (${run.changed_count} changed).`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Re-grade failed");
    } finally {
      setRegrading(false);
    }
  }

  async function handleExportCsv() {
    try {
      const csv = await api.exportGradebookCsv(course.id);
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${course.code}_gradebook.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "CSV export failed");
    }
  }

  async function handleExportJson() {
    try {
      const data = await api.exportGradebookJson(course.id);
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${course.code}_gradebook.json`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "JSON export failed");
    }
  }

  function renderAssignmentSelector() {
    return (
      <div className="row" style={{ marginBottom: "0.9rem" }}>
        <label style={{ fontWeight: 600 }}>Assignment:</label>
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
    );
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
          Gradebook & Export
        </button>
        <button
          className={`tab-btn ${tab === "regrade" ? "active" : ""}`}
          onClick={() => setTab("regrade")}
        >
          Batch Re-Grade
        </button>
        <button
          className={`tab-btn ${tab === "similarity" ? "active" : ""}`}
          onClick={() => setTab("similarity")}
        >
          Similarity Checker
        </button>
        <button
          className={`tab-btn ${tab === "analytics" ? "active" : ""}`}
          onClick={() => setTab("analytics")}
        >
          Test Analytics
        </button>
        <button
          className={`tab-btn ${tab === "students" ? "active" : ""}`}
          onClick={() => setTab("students")}
        >
          Students ({enrollments.length})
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
                  rows={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  required
                />
              </div>

              <div className="field">
                <label>Allowed Languages</label>
                <div className="row">
                  {["python", "node", "java"].map((lang) => (
                    <label key={lang} className="row">
                      <input
                        type="checkbox"
                        checked={selectedLangs.includes(lang)}
                        onChange={() => toggleLang(lang)}
                      />
                      {lang}
                    </label>
                  ))}
                </div>
              </div>

              <div className="grid-2">
                <div className="field">
                  <label>Comparator</label>
                  <select
                    value={comparatorType}
                    onChange={(e) => setComparatorType(e.target.value as ComparatorType)}
                  >
                    <option value="whitespace_normalized">whitespace_normalized</option>
                    <option value="exact">exact</option>
                    <option value="unordered_lines">unordered_lines</option>
                    <option value="float_tolerance">float_tolerance</option>
                  </select>
                </div>
                <div className="field">
                  <label>Float Epsilon</label>
                  <input
                    type="number"
                    step="any"
                    value={floatEpsilon}
                    onChange={(e) => setFloatEpsilon(Number(e.target.value))}
                  />
                </div>
              </div>

              <div className="grid-2">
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
                <div className="field">
                  <label>Grading Policy</label>
                  <select
                    value={gradingPolicy}
                    onChange={(e) => setGradingPolicy(e.target.value as GradingPolicy)}
                  >
                    <option value="best">Best Attempt</option>
                    <option value="latest">Latest Attempt</option>
                  </select>
                </div>
              </div>

              <div className="grid-2">
                <div className="field">
                  <label>Due Date (optional)</label>
                  <input
                    type="datetime-local"
                    value={dueAt}
                    onChange={(e) => setDueAt(e.target.value)}
                  />
                </div>
                <div className="field">
                  <label>Hard Cutoff (optional)</label>
                  <input
                    type="datetime-local"
                    value={hardCutoffAt}
                    onChange={(e) => setHardCutoffAt(e.target.value)}
                  />
                </div>
              </div>

              <div className="grid-2">
                <div className="field">
                  <label>Grace Minutes</label>
                  <input
                    type="number"
                    min={0}
                    value={graceMinutes}
                    onChange={(e) => setGraceMinutes(Number(e.target.value))}
                  />
                </div>
                <div className="field">
                  <label>Late Penalty % / Day</label>
                  <input
                    type="number"
                    min={0}
                    max={100}
                    value={latePenaltyPct}
                    onChange={(e) => setLatePenaltyPct(Number(e.target.value))}
                  />
                </div>
              </div>

              <div className="field">
                <label>Python Starter Template (optional)</label>
                <textarea
                  rows={2}
                  placeholder="# Starter code..."
                  value={starterPy}
                  onChange={(e) => setStarterPy(e.target.value)}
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
              <h3>Add Single Test Case</h3>
              {renderAssignmentSelector()}
              <form onSubmit={handleAddTestCase}>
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
              <h3>Bulk Upload Test Cases (ZIP)</h3>
              <p className="muted">
                Upload a ZIP containing <code>manifest.json</code> and{" "}
                <code>input_*.txt</code> / <code>output_*.txt</code> files.
              </p>
              <form onSubmit={handleUploadZip} className="row">
                <input
                  type="file"
                  accept=".zip"
                  onChange={(e: ChangeEvent<HTMLInputElement>) =>
                    setZipFile(e.target.files?.[0] ?? null)
                  }
                  required
                />
                <label className="row">
                  <input
                    type="checkbox"
                    checked={zipReplace}
                    onChange={(e) => setZipReplace(e.target.checked)}
                  />
                  Replace existing
                </label>
                <button type="submit" className="btn btn-sm" disabled={!zipFile}>
                  Upload ZIP
                </button>
              </form>
            </div>

            <div className="card">
              <h3>Course Assignments</h3>
              {assignments.map((a) => (
                <div key={a.id} className="test-item">
                  <div className="between">
                    <div>
                      <strong>{a.title}</strong>
                      <div className="muted">
                        {a.allowed_languages.join(", ")} • {a.comparator_type}
                      </div>
                    </div>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => onOpenAssignment(a.id)}
                    >
                      Inspect / Grade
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
          <div className="between" style={{ marginBottom: "0.85rem" }}>
            <h3 style={{ margin: 0 }}>Course Gradebook</h3>
            <div className="row">
              <button type="button" className="btn btn-secondary btn-sm" onClick={handleExportCsv}>
                Export CSV
              </button>
              <button type="button" className="btn btn-secondary btn-sm" onClick={handleExportJson}>
                Export JSON
              </button>
            </div>
          </div>
          <table>
            <thead>
              <tr>
                <th>Student</th>
                <th>Assignment</th>
                <th>Attempts</th>
                <th>Raw</th>
                <th>Penalty</th>
                <th>Manual Adj</th>
                <th>Effective Score</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {gradebook.map((row, idx) => (
                <tr key={`${row.student_id}-${row.assignment_id}-${idx}`}>
                  <td>
                    <strong>{row.student_name}</strong>
                    <div className="muted">{row.student_email}</div>
                  </td>
                  <td>
                    {row.assignment_title}
                    <div className="muted">policy: {row.grading_policy}</div>
                  </td>
                  <td>{row.submission_count}</td>
                  <td>{row.raw_score}</td>
                  <td>{row.late_penalty_pct}%</td>
                  <td>{row.manual_adjustment_points}</td>
                  <td>
                    <strong>
                      {row.effective_score} / {row.max_score}
                    </strong>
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

      {tab === "regrade" && (
        <div className="card">
          <h3>Batch Re-Grading Pipeline</h3>
          {renderAssignmentSelector()}
          <div className="row" style={{ marginBottom: "1rem" }}>
            <input
              value={regradeReason}
              onChange={(e) => setRegradeReason(e.target.value)}
              placeholder="Audit reason for re-grade"
              style={{ flex: 1, maxWidth: "360px" }}
            />
            <button
              type="button"
              className="btn"
              onClick={handleTriggerRegrade}
              disabled={regrading}
            >
              {regrading ? "Re-Grading..." : "Run Batch Re-Grade"}
            </button>
          </div>

          {regradeRuns.length === 0 ? (
            <p className="muted">No re-grade runs recorded for this assignment yet.</p>
          ) : (
            regradeRuns.map((run) => (
              <div key={run.id} className="test-item">
                <div className="between">
                  <strong>
                    Run #{run.id} — {run.reason}
                  </strong>
                  <span className="muted">
                    {run.changed_count} / {run.total_submissions} changed •{" "}
                    {new Date(run.created_at).toLocaleString()}
                  </span>
                </div>
                {run.diffs.length > 0 && (
                  <table style={{ marginTop: "0.5rem" }}>
                    <thead>
                      <tr>
                        <th>Student</th>
                        <th>Sub #</th>
                        <th>Status Change</th>
                        <th>Raw Score</th>
                        <th>Final Score</th>
                      </tr>
                    </thead>
                    <tbody>
                      {run.diffs.map((d) => (
                        <tr key={d.id}>
                          <td>{d.student_name}</td>
                          <td>#{d.submission_id}</td>
                          <td>
                            {d.old_status} → <strong>{d.new_status}</strong>
                          </td>
                          <td>
                            {d.old_raw_score} → <strong>{d.new_raw_score}</strong>
                          </td>
                          <td>
                            {d.old_final_score} → <strong>{d.new_final_score}</strong>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            ))
          )}
        </div>
      )}

      {tab === "similarity" && (
        <div className="card">
          <h3>AST / Token Code Similarity Report</h3>
          {renderAssignmentSelector()}
          {similarityPairs.length === 0 ? (
            <p className="muted">No pairs above similarity threshold (0.25).</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Student A</th>
                  <th>Student B</th>
                  <th>Languages</th>
                  <th>Shared Shingles</th>
                  <th>Similarity</th>
                </tr>
              </thead>
              <tbody>
                {similarityPairs.map((p, idx) => (
                  <tr key={idx}>
                    <td>
                      {p.student_a_name} (#{p.submission_a_id})
                    </td>
                    <td>
                      {p.student_b_name} (#{p.submission_b_id})
                    </td>
                    <td>
                      {p.language_a} / {p.language_b}
                    </td>
                    <td>{p.shared_shingles}</td>
                    <td>
                      <span
                        className={`badge ${
                          p.similarity_score >= 0.75 ? "badge-fail" : "badge-partial"
                        }`}
                      >
                        {(p.similarity_score * 100).toFixed(1)}%
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {tab === "analytics" && (
        <div className="card">
          <h3>Test Pass-Rate Analytics</h3>
          {renderAssignmentSelector()}
          {analytics && (
            <>
              <div className="muted" style={{ marginBottom: "0.75rem" }}>
                Total Submissions: <strong>{analytics.total_submissions}</strong>
                {analytics.hardest_test_case_name && (
                  <>
                    {" • "}Hardest Test Case:{" "}
                    <strong>
                      {analytics.hardest_test_case_name} ({analytics.hardest_test_pass_rate_pct}%
                      pass)
                    </strong>
                  </>
                )}
              </div>
              <table>
                <thead>
                  <tr>
                    <th>Test Case</th>
                    <th>Visibility</th>
                    <th>Runs</th>
                    <th>Pass</th>
                    <th>Fail</th>
                    <th>Timeout</th>
                    <th>Runtime Err</th>
                    <th>Pass Rate</th>
                    <th>Avg ms</th>
                  </tr>
                </thead>
                <tbody>
                  {analytics.test_stats.map((st) => (
                    <tr key={st.test_case_id}>
                      <td>{st.name}</td>
                      <td>{st.is_hidden ? "Hidden" : "Public"}</td>
                      <td>{st.total_runs}</td>
                      <td>{st.pass_count}</td>
                      <td>{st.fail_count}</td>
                      <td>{st.timeout_count}</td>
                      <td>{st.runtime_error_count}</td>
                      <td>
                        <strong>{st.pass_rate_pct}%</strong>
                      </td>
                      <td>{st.avg_duration_ms} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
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
