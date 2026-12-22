import { api } from "../api";
import { CodeView } from "../components/CodeView";
import { PageHeader, Pending } from "../components/ui";
import { formatDateTime, plural } from "../format";
import { useLoad, useTitle } from "../hooks";
import { Link } from "../router";

export function ComparePage({ assignmentId, a, b }: { assignmentId: number; a: number; b: number }) {
  const { data, error, reload } = useLoad(() => api.compare(assignmentId, a, b), [assignmentId, a, b]);
  useTitle("Compare submissions");
  if (!data) return <Pending error={error} retry={reload} />;
  return (
    <>
      <p className="crumbs">
        <Link href={`/assignments/${assignmentId}/similarity`}>Back to similarity</Link>
      </p>
      <PageHeader
        title={`${data.a.student_name} and ${data.b.student_name}`}
        meta={`${Math.round(data.similarity_score * 100)}% match, matching lines are marked. A match is a reason to look closer, not proof of copying.`}
      />
      <div className="pair compare">
        {[data.a, data.b].map((side) => (
          <section key={side.submission_id} className="panel">
            <div className="pad between">
              <div>
                <h2>
                  <Link href={`/submissions/${side.submission_id}`}>{side.student_name}</Link>
                </h2>
                <p className="meta">{formatDateTime(side.submitted_at)}</p>
              </div>
              <span className="muted">{plural(side.matching_lines.length, "matching line")}</span>
            </div>
            <CodeView code={side.source_code} language={data.language} marked={side.matching_lines} />
          </section>
        ))}
      </div>
    </>
  );
}
