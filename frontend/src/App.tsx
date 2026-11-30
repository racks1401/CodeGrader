import { useState } from "react";
import { clearAuth, getStoredUser } from "./api";
import { AssignmentPage } from "./pages/AssignmentPage";
import { CoursesPage } from "./pages/CoursesPage";
import { InstructorPanel } from "./pages/InstructorPanel";
import { LoginPage } from "./pages/LoginPage";
import type { Course, User } from "./types";

type View =
  | { kind: "courses" }
  | { kind: "assignment"; assignmentId: number }
  | { kind: "instructor"; course: Course };

export function App() {
  const [user, setUser] = useState<User | null>(() => getStoredUser());
  const [view, setView] = useState<View>({ kind: "courses" });

  function handleLogout() {
    clearAuth();
    setUser(null);
    setView({ kind: "courses" });
  }

  return (
    <div>
      <header className="topbar">
        <div className="brand" onClick={() => setView({ kind: "courses" })}>
          <span className="brand-badge">CG</span>
          <span>CodeGrader Portal</span>
        </div>
        {user && (
          <div className="topbar-right">
            <span>
              {user.name} ({user.role})
            </span>
            <button className="btn btn-secondary btn-sm" onClick={handleLogout}>
              Sign Out
            </button>
          </div>
        )}
      </header>

      <main className="container">
        {!user ? (
          <LoginPage onAuthenticated={(u) => setUser(u)} />
        ) : view.kind === "assignment" ? (
          <AssignmentPage
            assignmentId={view.assignmentId}
            user={user}
            onBack={() => setView({ kind: "courses" })}
          />
        ) : view.kind === "instructor" ? (
          <InstructorPanel
            course={view.course}
            onBack={() => setView({ kind: "courses" })}
            onOpenAssignment={(id) => setView({ kind: "assignment", assignmentId: id })}
          />
        ) : (
          <CoursesPage
            user={user}
            onOpenAssignment={(id) => setView({ kind: "assignment", assignmentId: id })}
            onOpenInstructorPanel={(course) => setView({ kind: "instructor", course })}
          />
        )}
      </main>
    </div>
  );
}

export default App;
