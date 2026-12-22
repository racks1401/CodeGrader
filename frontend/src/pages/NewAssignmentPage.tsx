import { api } from "../api";
import { AssignmentForm, NEW_ASSIGNMENT } from "../components/AssignmentForm";
import { Messages, PageHeader } from "../components/ui";
import { useAction, useTitle } from "../hooks";
import { Link, navigate } from "../router";

export function NewAssignmentPage({ courseId }: { courseId: number }) {
  const action = useAction();
  useTitle("New assignment");
  return (
    <div className="form-page">
      <p className="crumbs">
        <Link href={`/courses/${courseId}`}>Back to course</Link>
      </p>
      <PageHeader title="New assignment" meta="Saved as a draft, students see it once you add tests and publish" />
      <Messages error={action.error} />
      <AssignmentForm
        initial={NEW_ASSIGNMENT}
        submitLabel="Save and add tests"
        busy={action.busy !== null}
        onSave={(settings) =>
          action.run("create", async () => {
            const created = await api.createAssignment(courseId, { ...settings, is_published: false });
            navigate(`/assignments/${created.id}/tests`, { replace: true });
          })
        }
      />
    </div>
  );
}
