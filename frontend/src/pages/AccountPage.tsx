import { useState, type FormEvent } from "react";
import { api } from "../api";
import { Field, Messages, PageHeader } from "../components/ui";
import { useAction, useApp, useTitle } from "../hooks";

export function AccountPage() {
  const { user } = useApp();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const action = useAction();
  useTitle("Account");

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    void action.run("save", async () => {
      await api.changePassword(current, next);
      setCurrent("");
      setNext("");
      return "Password changed";
    });
  }

  return (
    <>
      <PageHeader
        title={user.name}
        meta={
          <>
            <span>{user.email}</span>
            <span>{user.role === "instructor" ? "Instructor" : "Student"}</span>
          </>
        }
      />
      <form className="panel pad form-page" onSubmit={handleSubmit}>
        <h2>Change password</h2>
        <Messages error={action.error} notice={action.notice} />
        <Field label="Current password">
          <input type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} required />
        </Field>
        <Field label="New password" hint="At least 8 characters">
          <input type="password" autoComplete="new-password" minLength={8} maxLength={128} value={next} onChange={(e) => setNext(e.target.value)} required />
        </Field>
        <button className="btn primary" disabled={action.busy !== null}>
          Change password
        </button>
      </form>
    </>
  );
}
