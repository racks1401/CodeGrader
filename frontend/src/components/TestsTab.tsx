import { ArrowDown, ArrowUp, ChevronRight } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api } from "../api";
import { formatNumber, plural } from "../format";
import { useAction } from "../hooks";
import type { Assignment, TestCase, TestCaseInput } from "../types";
import { ConfirmButton, Empty, Field, Messages } from "./ui";

const BLANK: TestCaseInput = { name: "", stdin_text: "", expected_stdout: "", is_hidden: false, points: 10 };

function TestForm(props: { initial: TestCaseInput; label: string; busy: boolean; onSave: (test: TestCaseInput) => Promise<boolean> }) {
  const [test, setTest] = useState(props.initial);
  const set = (part: Partial<TestCaseInput>) => setTest((prev) => ({ ...prev, ...part }));

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if ((await props.onSave(test)) && !props.initial.name) setTest(BLANK);
  }

  return (
    <form onSubmit={handleSubmit}>
      <div className="fields">
        <Field label="Name">
          <input value={test.name} onChange={(e) => set({ name: e.target.value })} required maxLength={120} />
        </Field>
        <Field label="Points">
          <input type="number" min={0} max={10000} step="any" required value={test.points} onChange={(e) => set({ points: Number(e.target.value) })} />
        </Field>
      </div>
      <div className="pair">
        <Field label="Input">
          <textarea className="mono" rows={4} spellCheck={false} value={test.stdin_text} onChange={(e) => set({ stdin_text: e.target.value })} />
        </Field>
        <Field label="Expected output">
          <textarea className="mono" rows={4} spellCheck={false} value={test.expected_stdout} onChange={(e) => set({ expected_stdout: e.target.value })} />
        </Field>
      </div>
      <div className="between">
        <label className="check">
          <input type="checkbox" checked={test.is_hidden} onChange={(e) => set({ is_hidden: e.target.checked })} />
          Hide input and output from students
        </label>
        <button className="btn primary" disabled={props.busy}>
          {props.label}
        </button>
      </div>
    </form>
  );
}

export function TestsTab({ assignment, reload }: { assignment: Assignment; reload: () => Promise<void> }) {
  const action = useAction();
  const [zip, setZip] = useState<File | null>(null);
  const [replace, setReplace] = useState(false);
  const [zipKey, setZipKey] = useState(0);
  const tests = assignment.test_cases;
  const busy = action.busy !== null;

  const change = (name: string, work: () => Promise<string | void>) =>
    action.run(name, async () => {
      const notice = await work();
      await reload();
      return notice;
    });

  function move(from: number, to: number) {
    const order = [...tests];
    order.splice(to, 0, ...order.splice(from, 1));
    void change("move", async () => {
      await Promise.all(
        order.flatMap((t, i) => (t.order_index === i ? [] : [api.updateTestCase(t.id, { order_index: i })]))
      );
    });
  }

  function handleZip(event: FormEvent) {
    event.preventDefault();
    if (!zip) return;
    void change("zip", async () => {
      const added = await api.uploadTestCasesZip(assignment.id, zip, replace);
      setZip(null);
      setZipKey((k) => k + 1);
      return `${plural(added.length, "test")} imported`;
    });
  }

  return (
    <div className="stack">
      <Messages error={action.error} notice={action.notice} />
      {tests.length === 0 ? (
        <Empty title="No tests yet">
          <p>Add one below or import a ZIP. Students can submit once there is at least one.</p>
        </Empty>
      ) : (
        <ul className="results panel">
          {tests.map((test: TestCase, i) => (
            <li key={test.id}>
              <details>
                <summary className="result-head">
                  <span className="grow">{test.name}</span>
                  {test.is_hidden && <span className="muted">Hidden</span>}
                  <span className="figure">{plural(Number(formatNumber(test.points)), "point")}</span>
                  <span className="chevron">
                    <ChevronRight size={16} strokeWidth={1.5} aria-hidden />
                  </span>
                </summary>
                <div className="result-body">
                  <TestForm
                    key={JSON.stringify(test)}
                    initial={{
                      name: test.name,
                      stdin_text: test.stdin_text ?? "",
                      expected_stdout: test.expected_stdout ?? "",
                      is_hidden: test.is_hidden,
                      points: test.points,
                    }}
                    label="Save test"
                    busy={busy}
                    onSave={(next) =>
                      change("save", async () => {
                        await api.updateTestCase(test.id, next);
                        return `${next.name} saved`;
                      })
                    }
                  />
                  <div className="actions test-tools">
                    <button type="button" className="icon-btn" aria-label="Move up" disabled={busy || i === 0} onClick={() => move(i, i - 1)}>
                      <ArrowUp size={16} strokeWidth={1.5} />
                    </button>
                    <button type="button" className="icon-btn" aria-label="Move down" disabled={busy || i === tests.length - 1} onClick={() => move(i, i + 1)}>
                      <ArrowDown size={16} strokeWidth={1.5} />
                    </button>
                    <ConfirmButton
                      className="btn small"
                      label="Delete"
                      title={`Delete ${test.name}?`}
                      body="Results students already have for this test are deleted too."
                      action="Delete test"
                      onConfirm={() => change("delete", () => api.deleteTestCase(test.id))}
                    />
                  </div>
                </div>
              </details>
            </li>
          ))}
        </ul>
      )}
      <div className="panel pad">
        <h2>Add a test</h2>
        <TestForm
          initial={BLANK}
          label="Add test"
          busy={busy}
          onSave={(test) =>
            change("add", async () => {
              await api.addTestCase(assignment.id, test);
              return `${test.name} added`;
            })
          }
        />
      </div>
      <form className="panel pad" onSubmit={handleZip}>
        <h2>Import a ZIP</h2>
        <p className="help">
          Name the files <code>input_1.txt</code> and <code>output_1.txt</code>, or <code>1.in</code> and <code>1.out</code>. Files in a
          folder named <code>hidden</code> become hidden tests. A <code>manifest.json</code> can set names and points.
        </p>
        <div className="between">
          <input key={zipKey} type="file" accept=".zip" aria-label="ZIP file" onChange={(e) => setZip(e.target.files?.[0] ?? null)} />
          <div className="actions">
            <label className="check">
              <input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} />
              Replace current tests
            </label>
            <button className="btn" disabled={!zip || busy}>
              Import
            </button>
          </div>
        </div>
      </form>
    </div>
  );
}
