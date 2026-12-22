import { Upload } from "lucide-react";
import { lazy, Suspense, useState, type ChangeEvent } from "react";
import { api } from "../api";
import { formatNumber, lateState } from "../format";
import { useAction, useApp } from "../hooks";
import { Link } from "../router";
import type { Assignment, CustomRun, DryRunOut, Submission } from "../types";
import { ResultList } from "./Results";
import { Messages, Score, Status } from "./ui";

const CodeEditor = lazy(() => import("./CodeEditor"));

const TEMPLATES: Record<string, string> = {
  python: "# Read from input() and print the answer\n",
  node: "const lines = require('fs').readFileSync(0, 'utf8').split('\\n');\n",
  java: "import java.util.*;\n\npublic class Main {\n    public static void main(String[] args) {\n        Scanner in = new Scanner(System.in);\n    }\n}\n",
  cpp: "#include <iostream>\nusing namespace std;\n\nint main() {\n    return 0;\n}\n",
  c: "#include <stdio.h>\n\nint main(void) {\n    return 0;\n}\n",
};

const EXTENSIONS: Record<string, string> = { py: "python", js: "node", java: "java", cpp: "cpp", cc: "cpp", c: "c" };
const MAX_FILE_BYTES = 131072;

type Outcome =
  | { kind: "tests"; run: DryRunOut }
  | { kind: "custom"; run: CustomRun }
  | { kind: "graded"; submission: Submission };

interface WorkspaceProps {
  assignment: Assignment;
  attemptsLeft: number | null;
  onSubmitted?: (submission: Submission) => void;
}

export function Workspace({ assignment, attemptsLeft, onSubmitted }: WorkspaceProps) {
  const { user, meta } = useApp();
  const draftKey = (part: string) => `codegrader_draft_${user.id}_${assignment.id}_${part}`;
  const starterFor = (id: string) => assignment.starter_code[id] || TEMPLATES[id] || "";
  const loadDraft = (id: string) => localStorage.getItem(draftKey(id)) ?? starterFor(id);

  const [language, setLanguage] = useState(() => {
    const saved = localStorage.getItem(draftKey("language"));
    return saved && assignment.allowed_languages.includes(saved) ? saved : assignment.allowed_languages[0];
  });
  const [code, setCode] = useState(() => loadDraft(language));
  const [customInput, setCustomInput] = useState<string | null>(null);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const action = useAction();

  const canSubmit = onSubmitted !== undefined;
  const late = lateState(assignment);
  const blocked = late.kind === "closed" || attemptsLeft === 0;
  const running = action.busy !== null;

  function changeCode(next: string) {
    setCode(next);
    try {
      localStorage.setItem(draftKey(language), next);
    } catch {
      // Storage is full or blocked, the code stays in the editor
    }
  }

  function changeLanguage(next: string) {
    localStorage.setItem(draftKey("language"), next);
    setLanguage(next);
    setCode(loadDraft(next));
  }

  function handleFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    void action.run("file", async () => {
      if (file.size > MAX_FILE_BYTES) throw new Error("This file is larger than 128 KB");
      const text = await file.text();
      const detected = EXTENSIONS[file.name.split(".").pop()?.toLowerCase() ?? ""];
      if (detected && !assignment.allowed_languages.includes(detected)) {
        throw new Error(`${file.name} is not in a language this assignment accepts`);
      }
      const target = detected ?? language;
      localStorage.setItem(draftKey(target), text);
      localStorage.setItem(draftKey("language"), target);
      setLanguage(target);
      setCode(text);
    });
  }

  function handleRun() {
    if (running || !code.trim()) return;
    void action.run("run", async () => {
      if (customInput !== null) {
        setOutcome({ kind: "custom", run: await api.runCustom(assignment.id, language, code, customInput) });
      } else {
        setOutcome({ kind: "tests", run: await api.dryRun(assignment.id, language, code) });
      }
    });
  }

  function handleSubmit() {
    void action.run("submit", async () => {
      const submission = await api.submit(assignment.id, language, code);
      setOutcome({ kind: "graded", submission });
      onSubmitted?.(submission);
    });
  }

  return (
    <section className="workspace">
      <div className="panel">
        <div className="editor-bar">
          <select aria-label="Language" value={language} onChange={(e) => changeLanguage(e.target.value)}>
            {assignment.allowed_languages.map((id) => (
              <option key={id} value={id}>
                {meta.languages.find((l) => l.id === id)?.label ?? id}
              </option>
            ))}
          </select>
          <div className="actions">
            <button type="button" className="btn small quiet" onClick={() => changeCode(starterFor(language))} disabled={code === starterFor(language)}>
              Reset to starter
            </button>
            <label className="btn small">
              <Upload size={16} strokeWidth={1.5} aria-hidden />
              Open file
              <input type="file" className="visually-hidden" accept=".py,.js,.java,.cpp,.cc,.c,.txt" onChange={handleFile} />
            </label>
          </div>
        </div>
        <Suspense fallback={<div className="editor pending">Loading</div>}>
          <CodeEditor value={code} language={language} onChange={changeCode} onRun={handleRun} />
        </Suspense>
        {customInput !== null && (
          <div className="custom-input">
            <label className="field">
              <span className="label">Your input</span>
              <textarea className="mono" rows={3} spellCheck={false} value={customInput} onChange={(e) => setCustomInput(e.target.value)} />
            </label>
          </div>
        )}
        <div className="editor-bar foot">
          <label className="check">
            <input type="checkbox" checked={customInput !== null} onChange={(e) => setCustomInput(e.target.checked ? "" : null)} />
            Use my own input
          </label>
          <div className="actions">
            <button type="button" className="btn" onClick={handleRun} disabled={running || !code.trim()}>
              {action.busy === "run" ? "Running" : customInput !== null ? "Run" : "Run tests"}
              <kbd>Ctrl ↵</kbd>
            </button>
            {canSubmit && (
              <button type="button" className="btn primary" onClick={handleSubmit} disabled={running || blocked || !code.trim()}>
                {action.busy === "submit" ? "Grading" : "Submit"}
              </button>
            )}
          </div>
        </div>
      </div>

      {canSubmit && late.kind === "closed" && <p className="message warn">This assignment is closed, you can still run your code</p>}
      {canSubmit && late.kind === "late" && (
        <p className="message warn">The due date has passed, a submission now loses {formatNumber(late.penalty)}%</p>
      )}
      {canSubmit && attemptsLeft === 0 && <p className="message warn">You have used all your attempts</p>}
      <Messages error={action.error} />
      {outcome && !running && <OutcomePanel outcome={outcome} assignment={assignment} />}
    </section>
  );
}

function OutcomePanel({ outcome, assignment }: { outcome: Outcome; assignment: Assignment }) {
  const run = outcome.kind === "graded" ? outcome.submission : outcome.run;
  const title =
    outcome.kind === "graded" ? "Submitted and graded" : outcome.kind === "custom" ? "Output for your input" : "Test run, not graded";
  return (
    <div className="panel pad" aria-live="polite">
      <div className="between">
        <h2>{title}</h2>
        <div className="actions">
          <Status status={run.status} />
          {outcome.kind === "tests" && <Score value={outcome.run.public_score} max={outcome.run.public_max_score} />}
          {outcome.kind === "graded" && <Score value={outcome.submission.total_score} max={outcome.submission.max_score} />}
        </div>
      </div>
      {run.compile_error_excerpt && <pre className="error-output">{run.compile_error_excerpt}</pre>}
      {outcome.kind === "custom" ? (
        !run.compile_error_excerpt && (
          <>
            <pre>{outcome.run.stdout || "Nothing was printed"}</pre>
            {outcome.run.stderr && <pre className="error-output">{outcome.run.stderr}</pre>}
            <p className="meta">
              <span>{outcome.run.duration_ms} ms</span>
              {outcome.run.output_truncated && <span>Output was cut off</span>}
            </p>
          </>
        )
      ) : (
        <ResultList results={outcome.kind === "tests" ? outcome.run.results : outcome.submission.results} comparator={assignment.comparator_type} />
      )}
      {outcome.kind === "graded" && <Link href={`/submissions/${outcome.submission.id}`}>Open submission</Link>}
    </div>
  );
}
