import { ChevronRight } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api } from "../api";
import { Empty, Field, Messages, PageHeader, Pending } from "../components/ui";
import { plural } from "../format";
import { useAction, useApp, useLoad, useTitle } from "../hooks";
import { Link, navigate } from "../router";

export function CoursesPage() {
  const { user } = useApp();
  const teaches = user.role === "instructor";
  const { data: courses, error, reload } = useLoad(api.listCourses, []);
  const [code, setCode] = useState("");
  const [title, setTitle] = useState("");
  const action = useAction();
  useTitle("Courses");

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    void action.run("add", async () => {
      const course = teaches ? await api.createCourse(code, title) : await api.joinCourse(code);
      navigate(`/courses/${course.id}`);
    });
  }

  return (
    <>
      <PageHeader title={teaches ? "Courses you teach" : "Your courses"} />
      <div className="with-aside">
        <section>
          {!courses ? (
            <Pending error={error} retry={reload} />
          ) : courses.length === 0 ? (
            <Empty title="No courses yet">
              <p>{teaches ? "Create your first course to add assignments" : "Join one with the code from your instructor"}</p>
            </Empty>
          ) : (
            <ul className="rows panel">
              {courses.map((course) => (
                <li key={course.id}>
                  <Link href={`/courses/${course.id}`} className="row-link">
                    <span className="course-code">{course.code}</span>
                    <span className="grow">
                      <span className="row-title">{course.title}</span>
                      <span className="meta">
                        {!teaches && <span>{course.instructor_name}</span>}
                        <span>{plural(course.assignment_count, "assignment")}</span>
                        {teaches && <span>{plural(course.student_count, "student")}</span>}
                      </span>
                    </span>
                    <ChevronRight size={18} strokeWidth={1.5} aria-hidden />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
        <aside className="panel pad">
          <h2>{teaches ? "New course" : "Join a course"}</h2>
          <Messages error={action.error} />
          <form onSubmit={handleSubmit}>
            <Field label={teaches ? "Course code" : "Join code"} hint={teaches ? "For example CS201" : "Eight letters and digits"}>
              <input
                className="mono"
                value={code}
                onChange={(e) => setCode(e.target.value.toUpperCase())}
                required
                minLength={teaches ? 2 : 4}
                maxLength={teaches ? 40 : 12}
              />
            </Field>
            {teaches && (
              <Field label="Title">
                <input value={title} onChange={(e) => setTitle(e.target.value)} required minLength={2} maxLength={200} />
              </Field>
            )}
            <button className="btn primary" disabled={action.busy !== null}>
              {teaches ? "Create course" : "Join course"}
            </button>
          </form>
        </aside>
      </div>
    </>
  );
}
