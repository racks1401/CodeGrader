import { Trash2 } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import type { CodeSpan } from "../languages";
import type { SubmissionComment } from "../types";

interface CodeViewProps {
  code: string;
  language: string;
  comments?: SubmissionComment[];
  marked?: number[];
  onAddComment?: (line: number, text: string) => Promise<boolean>;
  onDeleteComment?: (id: number) => void;
}

export function CodeView({ code: source, language, comments = [], marked, onAddComment, onDeleteComment }: CodeViewProps) {
  const code = source.replace(/\r\n/g, "\n").replace(/\n+$/, "");
  const plain = code.split("\n").map((text): CodeSpan[] => [{ text, className: "" }]);
  const [colored, setColored] = useState<{ code: string; lines: CodeSpan[][] } | null>(null);
  const [openLine, setOpenLine] = useState<number | null>(null);
  const [text, setText] = useState("");
  const markedLines = new Set(marked);

  useEffect(() => {
    let active = true;
    void import("../languages").then(({ highlightLines }) => {
      if (active) setColored({ code, lines: highlightLines(code, language) });
    });
    return () => {
      active = false;
    };
  }, [code, language]);

  async function handleAdd(event: FormEvent) {
    event.preventDefault();
    if (openLine && (await onAddComment?.(openLine, text))) {
      setText("");
      setOpenLine(null);
    }
  }

  const lines = colored?.code === code ? colored.lines : plain;
  return (
    <ol className="code-view">
      {lines.map((spans, i) => {
        const line = i + 1;
        return (
          <li key={line}>
            <div className={markedLines.has(line) ? "code-line marked" : "code-line"}>
              {onAddComment ? (
                <button
                  type="button"
                  className="line-number"
                  aria-label={`Comment on line ${line}`}
                  onClick={() => setOpenLine(openLine === line ? null : line)}
                >
                  {line}
                </button>
              ) : (
                <span className="line-number">{line}</span>
              )}
              <code>
                {spans.map((span, j) => (
                  <span key={j} className={span.className}>
                    {span.text}
                  </span>
                ))}
              </code>
            </div>
            {comments
              .filter((c) => c.line_number === line)
              .map((c) => (
                <div key={c.id} className="comment">
                  <p>
                    <span className="muted">{c.author_name}</span>
                    {c.comment_text}
                  </p>
                  {onDeleteComment && (
                    <button type="button" className="icon-btn" aria-label="Delete comment" onClick={() => onDeleteComment(c.id)}>
                      <Trash2 size={16} strokeWidth={1.5} />
                    </button>
                  )}
                </div>
              ))}
            {openLine === line && (
              <form className="comment" onSubmit={handleAdd}>
                <textarea
                  autoFocus
                  required
                  rows={2}
                  maxLength={2000}
                  aria-label={`Comment on line ${line}`}
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                />
                <button className="btn small primary">Add comment</button>
              </form>
            )}
          </li>
        );
      })}
    </ol>
  );
}
