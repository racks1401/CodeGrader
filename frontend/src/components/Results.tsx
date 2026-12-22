import { ChevronRight } from "lucide-react";
import { formatMemory, formatNumber } from "../format";
import type { ComparatorType, SubmissionResult } from "../types";
import { MarkStrip, Status, Tag } from "./ui";

function Output({ label, text, compareTo }: { label: string; text: string; compareTo?: string }) {
  const other = compareTo?.replace(/\r/g, "").trimEnd().split("\n");
  const lines = text.replace(/\r/g, "").replace(/\n$/, "").split("\n");
  return (
    <div className="output">
      <span className="label">{label}</span>
      <pre>
        {text === "" ? (
          <span className="muted">Nothing</span>
        ) : (
          lines.map((line, i) => (
            <span key={i} className={other && line.trimEnd() !== (other[i] ?? "").trimEnd() ? "differs" : undefined}>
              {line + "\n"}
            </span>
          ))
        )}
      </pre>
    </div>
  );
}

export function ResultList({ results, comparator }: { results: SubmissionResult[]; comparator: ComparatorType }) {
  const firstProblem = results.findIndex((r) => r.status !== "pass" && r.actual_stdout !== null);
  const byLine = comparator === "exact" || comparator === "whitespace_normalized";
  return (
    <ul className="results">
      {results.map((r, i) => {
        const masked = r.actual_stdout === null;
        const head = (
          <>
            <MarkStrip marks={[{ name: r.test_case_name, status: r.status, is_hidden: r.is_hidden }]} />
            <span className="grow">{r.test_case_name}</span>
            {r.is_hidden && <span className="muted">Hidden</span>}
            <span className="figure muted">{r.duration_ms} ms</span>
            <span className="figure">
              {formatNumber(r.points_awarded)} / {formatNumber(r.max_points)}
            </span>
            <span className="chevron">{!masked && <ChevronRight size={16} strokeWidth={1.5} aria-hidden />}</span>
          </>
        );
        if (masked) {
          return (
            <li key={r.id} className="result-head">
              {head}
            </li>
          );
        }
        return (
          <li key={r.id}>
            <details open={i === firstProblem}>
              <summary className="result-head">{head}</summary>
              <div className="result-body">
                <p className="meta">
                  <Status status={r.status} />
                  {r.peak_memory_kb > 0 && <span>{formatMemory(r.peak_memory_kb)} memory</span>}
                  {r.output_truncated && <Tag tone="warn">Output was cut off</Tag>}
                </p>
                <Output label="Input" text={r.stdin_text ?? ""} />
                <div className="pair">
                  <Output label="Expected" text={r.expected_stdout ?? ""} />
                  <Output
                    label="Program output"
                    text={r.actual_stdout ?? ""}
                    compareTo={r.status === "fail" && byLine ? r.expected_stdout ?? "" : undefined}
                  />
                </div>
                {r.stderr_excerpt && <Output label="Error output" text={r.stderr_excerpt} />}
              </div>
            </details>
          </li>
        );
      })}
    </ul>
  );
}
