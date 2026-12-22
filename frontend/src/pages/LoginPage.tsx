import { useState, type FormEvent, type ReactNode } from "react";
import { api } from "../api";
import { CodeView } from "../components/CodeView";
import { Field, MarkStrip, Messages, Score } from "../components/ui";
import { useAction, useTitle } from "../hooks";
import type { Mark, Meta, Role, User } from "../types";

const DEMO_ACCOUNTS = [
  { label: "Instructor", email: "instructor@codegrader.edu", password: "instructor123" },
  { label: "Student Alice", email: "alice@codegrader.edu", password: "student123" },
  { label: "Student Bob", email: "bob@codegrader.edu", password: "student123" },
];

const SAMPLE_CODE = `target = int(input())
nums = list(map(int, input().split()))
for i in range(len(nums)):
    for j in range(i + 1, len(nums)):
        if nums[i] + nums[j] == target:
            print(i, j)
            raise SystemExit(0)`;

const SAMPLE_MARKS: Mark[] = [
  { name: "Basic pair", status: "pass", is_hidden: false },
  { name: "Negative numbers", status: "pass", is_hidden: false },
  { name: "Duplicate value", status: "pass", is_hidden: true },
  { name: "No solution", status: "fail", is_hidden: true },
  { name: "Larger input", status: "pass", is_hidden: true },
];

const SAMPLE_COMMENT = {
  id: 1,
  submission_id: 1,
  author_id: 1,
  author_name: "Ada Lovelace",
  line_number: 7,
  comment_text: "What gets printed when no pair adds up to the target?",
  created_at: "",
};

interface LoginPageProps {
  meta: Meta;
  ended: boolean;
  onSignIn: (token: string, user: User) => void;
  themeButton: ReactNode;
}

export function LoginPage({ meta, ended, onSignIn, themeButton }: LoginPageProps) {
  const [registering, setRegistering] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<Role>("student");
  const [instructorCode, setInstructorCode] = useState("");
  const { busy, error, run } = useAction();
  useTitle(registering ? "Create account" : "Sign in");

  async function signIn(withEmail: string, withPassword: string) {
    const res = await api.login(withEmail, withPassword);
    onSignIn(res.access_token, res.user);
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    void run("submit", async () => {
      if (!registering) return signIn(email, password);
      const res = await api.register({ name, email, password, role, instructor_code: instructorCode });
      onSignIn(res.access_token, res.user);
    });
  }

  return (
    <div className="login">
      <header className="topbar">
        <span className="logo">CodeGrader</span>
        {themeButton}
      </header>
      <main className="login-main">
        <section className="login-form">
          <h1>Programming assignments, tested and marked</h1>
          <p className="lead">Students submit code, every test runs on it, and instructors comment line by line</p>

          <Messages error={error ?? (ended ? "Your session ended, sign in again" : null)} />
          <form onSubmit={handleSubmit}>
            {registering && (
              <>
                <Field label="Full name">
                  <input value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" required maxLength={120} />
                </Field>
                <Field label="I am a">
                  <select value={role} onChange={(e) => setRole(e.target.value as Role)}>
                    <option value="student">Student</option>
                    <option value="instructor">Instructor</option>
                  </select>
                </Field>
                {role === "instructor" && meta.instructor_code_required && (
                  <Field label="Instructor code" hint="Ask whoever runs this server">
                    <input value={instructorCode} onChange={(e) => setInstructorCode(e.target.value)} required />
                  </Field>
                )}
              </>
            )}
            <Field label="Email">
              <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required />
            </Field>
            <Field label="Password" hint={registering ? "At least 8 characters" : undefined}>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete={registering ? "new-password" : "current-password"}
                minLength={registering ? 8 : undefined}
                required
              />
            </Field>
            <div className="actions">
              <button className="btn primary" disabled={busy !== null}>
                {registering ? "Create account" : "Sign in"}
              </button>
              <button type="button" className="btn quiet" onClick={() => setRegistering(!registering)}>
                {registering ? "I have an account" : "Create account"}
              </button>
            </div>
          </form>

          {meta.demo_accounts && !registering && (
            <div className="demo">
              <p className="label">Try a demo account</p>
              <div className="actions">
                {DEMO_ACCOUNTS.map((demo) => (
                  <button
                    key={demo.email}
                    type="button"
                    className="btn small"
                    disabled={busy !== null}
                    onClick={() => run("demo", () => signIn(demo.email, demo.password))}
                  >
                    {demo.label}
                  </button>
                ))}
              </div>
            </div>
          )}
        </section>

        <figure className="sample" aria-label="Example of a marked submission">
          <div className="sample-head">
            <div>
              <h2>Two Sum I/O</h2>
              <p className="meta">Bob Patel, attempt 2</p>
            </div>
            <Score value={80} max={100} />
          </div>
          <CodeView code={SAMPLE_CODE} language="python" comments={[SAMPLE_COMMENT]} />
          <figcaption>
            <MarkStrip marks={SAMPLE_MARKS} />
            <span>4 of 5 tests passed</span>
          </figcaption>
        </figure>
      </main>
    </div>
  );
}
