import { useState, type FormEvent } from "react";
import { api } from "../api";
import { formatDateTime, formatNumber, plural, statusLabel, statusTone } from "../format";
import { useAction, useLanguageLabel, useLoad } from "../hooks";
import { Link } from "../router";
import type { Assignment } from "../types";
import { Empty, Field, Messages, Pending, Tag } from "./ui";

export function RegradeTab({ assignment, reload }: { assignment: Assignment; reload: () => Promise<void> }) {
  const runs = useLoad(() => api.listRegradeRuns(assignment.id), [assignment.id]);
  const [reason, setReason] = useState("");
  const action = useAction();

  function handleRegrade(event: FormEvent) {
    event.preventDefault();
    void action.run("regrade", async () => {
      const run = await api.regrade(assignment.id, reason);
      setReason("");
      await Promise.all([runs.reload(), reload()]);
      return `${plural(run.total_submissions, "submission")} re-graded, ${run.changed_count} changed`;
    });
  }

  return (
    <div className="stack">
      <form className="panel pad" onSubmit={handleRegrade}>
        <h2>Run every submission again</h2>
        <p className="help">Uses the current tests and deadline. Scores you set by hand stay as they are.</p>
        <Messages error={action.error} notice={action.notice} />
        <Field label="Reason">
          <input value={reason} onChange={(e) => setReason(e.target.value)} required maxLength={255} placeholder="Fixed expected output in test 3" />
        </Field>
        <button className="btn primary" disabled={action.busy !== null}>
          {action.busy ? "Re-grading" : "Re-grade all"}
        </button>
      </form>

      {!runs.data ? (
        <Pending error={runs.error} retry={runs.reload} />
      ) : runs.data.length === 0 ? (
        <Empty title="No re-grades yet" />
      ) : (
        runs.data.map((run) => (
          <section key={run.id} className="panel">
            <div className="pad between">
              <div>
                <h3>{run.reason}</h3>
                <p className="meta">
                  <span>{formatDateTime(run.created_at)}</span>
                  <span>{run.triggered_by_name}</span>
                </p>
              </div>
              <span className="figure">
                {run.changed_count} of {run.total_submissions} changed
              </span>
            </div>
            {run.diffs.length > 0 && (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Student</th>
                      <th scope="col">Before</th>
                      <th scope="col">After</th>
                      <th scope="col" className="num">
                        Score
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {run.diffs.map((d) => (
                      <tr key={d.id}>
                        <td>
                          <Link href={`/submissions/${d.submission_id}`}>{d.student_name}</Link>
                        </td>
                        <td>{statusLabel(d.old_status)}</td>
                        <td>{statusLabel(d.new_status)}</td>
                        <td className="num figure">
                          {formatNumber(d.old_final_score)} to {formatNumber(d.new_final_score)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        ))
      )}
    </div>
  );
}

export function SimilarityTab({ assignment }: { assignment: Assignment }) {
  const [minimum, setMinimum] = useState(0.5);
  const { data: pairs, error, reload } = useLoad(() => api.getSimilarity(assignment.id, minimum), [assignment.id, minimum]);
  const languageLabel = useLanguageLabel();

  return (
    <>
      <div className="toolbar">
        <p className="help">Compares the latest submission of each student and ignores names, comments and starter code</p>
        <select aria-label="Minimum match" value={minimum} onChange={(e) => setMinimum(Number(e.target.value))}>
          {[0.25, 0.5, 0.75, 0.9].map((v) => (
            <option key={v} value={v}>
              {v * 100}% match or more
            </option>
          ))}
        </select>
      </div>
      {!pairs ? (
        <Pending error={error} retry={reload} />
      ) : pairs.length === 0 ? (
        <Empty title="No similar submissions" />
      ) : (
        <ul className="rows panel">
          {pairs.map((p) => (
            <li key={`${p.submission_a_id}-${p.submission_b_id}`}>
              <Link href={`/compare/${assignment.id}/${p.submission_a_id}/${p.submission_b_id}`} className="row-link">
                <span className="grow">
                  <span className="row-title">
                    {p.student_a_name} and {p.student_b_name}
                  </span>
                  <span className="meta">{languageLabel(p.language_a)}</span>
                </span>
                <Tag tone={p.similarity_score >= 0.75 ? "bad" : "warn"}>{Math.round(p.similarity_score * 100)}% match</Tag>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

export function AnalyticsTab({ assignment }: { assignment: Assignment }) {
  const { data, error, reload } = useLoad(() => api.getAnalytics(assignment.id), [assignment.id]);
  if (!data) return <Pending error={error} retry={reload} />;
  if (data.total_submissions === 0) return <Empty title="No submissions to analyse yet" />;

  const highest = Math.max(...data.score_buckets);
  const medianBucket = data.median_score_pct === null ? -1 : Math.min(9, Math.floor(data.median_score_pct / 10));
  const statuses = Object.entries(data.status_counts).sort((a, b) => b[1] - a[1]);

  return (
    <div className="stack">
      <div className="with-aside">
        <section className="panel pad">
          <div className="between">
            <h2>Scores</h2>
            {data.median_score_pct !== null && (
              <span className="figure">
                Median {formatNumber(data.median_score_pct)}%, average {formatNumber(data.average_score_pct ?? 0)}%
              </span>
            )}
          </div>
          <div className="histogram" role="img" aria-label="Number of students in each score range">
            {data.score_buckets.map((count, i) => (
              <div
                key={i}
                className={i === medianBucket ? "bucket median" : "bucket"}
                title={`${plural(count, "student")} scored ${i * 10} to ${i === 9 ? 100 : i * 10 + 9}%`}
              >
                <span className="bucket-area">
                  {count > 0 && <span className="figure">{count}</span>}
                  <span className="bucket-bar" style={{ height: `${(count / highest) * 100}%` }} />
                </span>
                <span className="bucket-label">{i * 10}</span>
              </div>
            ))}
          </div>
          <p className="meta">Students by score in percent, the blue bar holds the median</p>
        </section>
        <aside className="panel pad">
          <h2>Submissions</h2>
          <dl className="facts">
            <div>
              <dt>Students who submitted</dt>
              <dd>
                {data.submitted_count} of {data.enrolled_count}
              </dd>
            </div>
            <div>
              <dt>Attempts</dt>
              <dd>{data.total_submissions}</dd>
            </div>
            {statuses.map(([status, count]) => (
              <div key={status}>
                <dt>
                  <span className={`dot ${statusTone(status)}`} />
                  {statusLabel(status)}
                </dt>
                <dd>{count}</dd>
              </div>
            ))}
          </dl>
        </aside>
      </div>
      <section className="panel">
        <h2 className="pad">Tests</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Test</th>
                <th scope="col">Passed</th>
                <th scope="col" className="num">
                  Wrong
                </th>
                <th scope="col" className="num">
                  Crashed
                </th>
                <th scope="col" className="num">
                  Timed out
                </th>
                <th scope="col" className="num">
                  Average time
                </th>
              </tr>
            </thead>
            <tbody>
              {data.test_stats.map((t) => (
                <tr key={t.test_case_id}>
                  <td>{t.name}</td>
                  <td>
                    <span className="rate">
                      <span className="rate-track">
                        <span className={t.name === data.hardest_test_case_name ? "hardest" : undefined} style={{ width: `${t.pass_rate_pct}%` }} />
                      </span>
                      <span className="figure">{Math.round(t.pass_rate_pct)}%</span>
                    </span>
                  </td>
                  <td className="num figure">{t.fail_count}</td>
                  <td className="num figure">{t.runtime_error_count}</td>
                  <td className="num figure">{t.timeout_count}</td>
                  <td className="num figure">{Math.round(t.avg_duration_ms)} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
