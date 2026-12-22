import { LogOut, Moon, Sun, UserRound } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "./api";
import { Empty, Pending } from "./components/ui";
import { AppContext, useLoad, useTitle } from "./hooks";
import { AccountPage } from "./pages/AccountPage";
import { AssignmentPage } from "./pages/AssignmentPage";
import { ComparePage } from "./pages/ComparePage";
import { CoursePage } from "./pages/CoursePage";
import { CoursesPage } from "./pages/CoursesPage";
import { LoginPage } from "./pages/LoginPage";
import { NewAssignmentPage } from "./pages/NewAssignmentPage";
import { SubmissionPage } from "./pages/SubmissionPage";
import { Link, navigate, usePath } from "./router";
import { clearSession, getUser, saveSession, SESSION_ENDED } from "./session";
import type { User } from "./types";

const THEME_KEY = "codegrader_theme";

function useTheme() {
  const [dark, setDark] = useState(() => {
    const saved = localStorage.getItem(THEME_KEY);
    return saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
  });
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
  }, [dark]);
  return {
    dark,
    toggle: () => {
      localStorage.setItem(THEME_KEY, dark ? "light" : "dark");
      setDark(!dark);
    },
  };
}

function Page({ path }: { path: string }) {
  const [section, id, tab, other] = path.split("/").filter(Boolean);
  const number = Number(id);

  if (!section) return <CoursesPage />;
  if (section === "account") return <AccountPage />;
  if (Number.isInteger(number) && number > 0) {
    if (section === "courses" && tab === "new") return <NewAssignmentPage key={id} courseId={number} />;
    if (section === "courses") return <CoursePage key={id} courseId={number} tab={tab} />;
    if (section === "compare") return <ComparePage key={path} assignmentId={number} a={Number(tab)} b={Number(other)} />;
    if (section === "assignments") return <AssignmentPage key={id} assignmentId={number} tab={tab} />;
    if (section === "submissions") return <SubmissionPage submissionId={number} />;
  }
  return <NotFound />;
}

function NotFound() {
  useTitle("Page not found");
  return (
    <Empty title="Page not found">
      <Link href="/">Go to your courses</Link>
    </Empty>
  );
}

export function App() {
  const [user, setUser] = useState<User | null>(getUser);
  const [ended, setEnded] = useState(false);
  const { data: meta, error, reload } = useLoad(api.meta, []);
  const { dark, toggle } = useTheme();
  const path = usePath();

  useEffect(() => {
    function handleEnd() {
      setUser(null);
      setEnded(true);
    }
    window.addEventListener(SESSION_ENDED, handleEnd);
    return () => window.removeEventListener(SESSION_ENDED, handleEnd);
  }, []);

  function handleSignIn(token: string, next: User) {
    saveSession(token, next);
    setEnded(false);
    setUser(next);
  }

  function handleSignOut() {
    clearSession();
    setUser(null);
    navigate("/");
  }

  const themeButton = (
    <button
      type="button"
      className="icon-btn"
      onClick={toggle}
      aria-label={dark ? "Use light theme" : "Use dark theme"}
    >
      {dark ? <Sun size={18} strokeWidth={1.5} /> : <Moon size={18} strokeWidth={1.5} />}
    </button>
  );

  if (!meta) {
    return (
      <main className="page">
        <Pending error={error} retry={reload} />
      </main>
    );
  }
  if (!user) return <LoginPage meta={meta} ended={ended} onSignIn={handleSignIn} themeButton={themeButton} />;

  return (
    <AppContext.Provider value={{ user, meta }}>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <header className="topbar">
        <Link href="/" className="logo">
          CodeGrader
        </Link>
        <div className="actions">
          <Link href="/account" className="user-link">
            <UserRound size={18} strokeWidth={1.5} aria-hidden />
            <span>{user.name}</span>
          </Link>
          {themeButton}
          <button type="button" className="icon-btn" onClick={handleSignOut} aria-label="Sign out">
            <LogOut size={18} strokeWidth={1.5} />
          </button>
        </div>
      </header>
      <main className="page" id="main">
        <Page path={path} />
      </main>
    </AppContext.Provider>
  );
}
