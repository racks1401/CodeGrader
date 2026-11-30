import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import type { Assignment, Course, User } from "../types";

interface CoursesPageProps {
  user: User;
  onOpenAssignment: (assignmentId: number) => void;
  onOpenInstructorPanel: (course: Course) => void;
}

export function CoursesPage({
  user,
  onOpenAssignment,
  onOpenInstructorPanel,
}: CoursesPageProps) {
  const [courses, setCourses] = useState<Course[]>([]);
  const [selectedCourse, setSelectedCourse] = useState<Course | null>(null);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [newCode, setNewCode] = useState("");
  const [newTitle, setNewTitle] = useState("");
  const [creating, setCreating] = useState(false);

  async function loadCourses() {
    setLoading(true);
    setError(null);
    try {
      const list = await api.listCourses();
      setCourses(list);
      if (list.length > 0 && !selectedCourse) {
        setSelectedCourse(list[0]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load courses");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadCourses();
  }, []);

  useEffect(() => {
    if (!selectedCourse) {
      setAssignments([]);
      return;
    }
    api
      .listAssignments(selectedCourse.id)
      .then(setAssignments)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load assignments"));
  }, [selectedCourse]);

  async function handleCreateCourse(e: FormEvent) {
    e.preventDefault();
    setCreating(true);
    setError(null);
    try {
      const created = await api.createCourse(newCode, newTitle);
      setCourses((prev) => [...prev, created]);
      setSelectedCourse(created);
      setNewCode("");
      setNewTitle("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create course");
    } finally {
      setCreating(false);
    }
  }

  return (
    <div>
      <div className="between" style={{ marginBottom: "1rem" }}>
        <div>
          <h2 style={{ marginBottom: "0.2rem" }}>
            {user.role === "instructor" ? "Taught Courses" : "Enrolled Courses"}
          </h2>
          <div className="muted">
            Signed in as <strong>{user.name}</strong> ({user.role})
          </div>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {user.role === "instructor" && (
        <div className="card" style={{ marginBottom: "1rem" }}>
          <h3>Create New Course</h3>
          <form onSubmit={handleCreateCourse} className="row">
            <input
              placeholder="Code (e.g. CS201)"
              value={newCode}
              onChange={(e) => setNewCode(e.target.value)}
              required
              style={{ width: "170px" }}
            />
            <input
              placeholder="Course Title"
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              required
              style={{ flex: 1, minWidth: "240px" }}
            />
            <button className="btn" type="submit" disabled={creating}>
              {creating ? "Creating..." : "Create Course"}
            </button>
          </form>
        </div>
      )}

      {loading ? (
        <div className="card">Loading courses...</div>
      ) : courses.length === 0 ? (
        <div className="card">
          No courses found. {user.role === "student" ? "Ask your instructor to enroll you." : "Create one above."}
        </div>
      ) : (
        <div className="grid-2">
          <div className="card">
            <h3>Courses</h3>
            {courses.map((c) => (
              <div
                key={c.id}
                className="test-item"
                style={{
                  borderColor: selectedCourse?.id === c.id ? "var(--primary)" : undefined,
                  background: selectedCourse?.id === c.id ? "#eff6ff" : undefined,
                  cursor: "pointer",
                }}
                onClick={() => setSelectedCourse(c)}
              >
                <div className="between">
                  <div>
                    <strong>{c.code}</strong> — {c.title}
                    <div className="muted">
                      Instructor: {c.instructor_name ?? "Staff"} • {c.student_count} students •{" "}
                      {c.assignment_count} assignments
                    </div>
                  </div>
                  {user.role === "instructor" && (
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={(ev) => {
                        ev.stopPropagation();
                        onOpenInstructorPanel(c);
                      }}
                    >
                      Instructor Panel
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>

          <div className="card">
            <div className="between">
              <h3>
                {selectedCourse ? `${selectedCourse.code} Assignments` : "Assignments"}
              </h3>
              {selectedCourse && user.role === "instructor" && (
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => onOpenInstructorPanel(selectedCourse)}
                >
                  Manage Course & Gradebook
                </button>
              )}
            </div>

            {assignments.length === 0 ? (
              <p className="muted">No published assignments in this course yet.</p>
            ) : (
              assignments.map((a) => (
                <div key={a.id} className="test-item">
                  <div className="between">
                    <div>
                      <strong>{a.title}</strong>
                      <div className="muted">
                        Languages: {a.allowed_languages.join(", ")} • Time Limit: {a.time_limit_ms} ms •{" "}
                        {a.test_cases.length} tests ({a.max_score} pts)
                      </div>
                    </div>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => onOpenAssignment(a.id)}
                    >
                      Open Lab
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
