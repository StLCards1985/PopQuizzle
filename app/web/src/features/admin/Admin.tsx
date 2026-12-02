import { type FormEvent, useCallback, useEffect, useState } from "react";
import { ApiError, DIFFICULTIES, request, type Difficulty } from "../../api";
import ImportQuestions from "./ImportQuestions";

type AdminSession = { username: string; role: "owner" | "admin"; csrf_token: string };
type Status = "pending" | "approved" | "rejected";
type Question = {
  id: number;
  category: string;
  text: string;
  options: string[];
  correct_answer: string;
  author_name: string | null;
  status: Status;
  difficulty: Difficulty;
};
type AdminUser = { id: number; username: string; role: "owner" | "admin" };

function message(error: unknown): string {
  return error instanceof Error ? error.message : "An unexpected error occurred.";
}

export default function Admin({ onQuestionsChanged }: { onQuestionsChanged: () => Promise<void> }) {
  const [session, setSession] = useState<AdminSession | null>(null);
  const [checking, setChecking] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [newUsername, setNewUsername] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [status, setStatus] = useState<Status>("pending");
  const [questions, setQuestions] = useState<Question[]>([]);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [editing, setEditing] = useState<Question | null>(null);

  const loadQuestions = useCallback(async (filter: Status) => {
    setQuestions(await request<Question[]>(`/admin/questions?status=${filter}`));
  }, []);

  const handleError = useCallback((reason: unknown) => {
    if (reason instanceof ApiError && reason.status === 401) {
      setSession(null); setUsers([]); setQuestions([]); setEditing(null);
      setError("Your session has expired. Please sign in again.");
    } else {
      setError(message(reason));
    }
  }, []);

  useEffect(() => {
    request<AdminSession>("/auth/me")
      .then(setSession)
      .catch((reason: unknown) => {
        if (!(reason instanceof ApiError && reason.status === 401)) setError(message(reason));
      })
      .finally(() => setChecking(false));
  }, []);

  useEffect(() => {
    if (!session) return;
    setQuestions([]);
    setEditing(null);
    loadQuestions(status).catch(handleError);
    if (session.role === "owner") {
      request<AdminUser[]>("/admin/users").then(setUsers).catch(handleError);
    }
  }, [session, status, loadQuestions, handleError]);

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(""); setNotice("");
    try {
      setSession(await request<AdminSession>("/auth/login", { method: "POST", body: JSON.stringify({ username, password }) }));
      setPassword("");
    } catch (reason) { setError(message(reason)); }
    finally { setBusy(false); }
  }

  async function mutate(path: string, method: string, body?: unknown) {
    if (!session) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await request(path, {
        method,
        headers: { "X-CSRF-Token": session.csrf_token },
        ...(body === undefined ? {} : { body: JSON.stringify(body) }),
      });
      if (path === "/auth/logout") {
        setSession(null); setUsers([]); setQuestions([]); setEditing(null);
        setNotice("Signed out.");
      } else if (path === "/admin/users") {
        setUsers(await request<AdminUser[]>("/admin/users"));
        setNewUsername(""); setNewPassword("");
        setNotice("Administrator created.");
      } else {
        setEditing(null);
        await Promise.all([loadQuestions(status), onQuestionsChanged()]);
        setNotice("Question updated.");
      }
    } catch (reason) { handleError(reason); }
    finally { setBusy(false); }
  }

  function saveQuestion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editing) return;
    void mutate(`/questions/${editing.id}`, "PUT", {
      category: editing.category, text: editing.text, difficulty: editing.difficulty,
      options: editing.options, correct_answer: editing.correct_answer,
    });
  }

  return (
    <section className="admin-page">
      <div className="page-heading"><p className="eyebrow">Manage PopQuizzle</p><h1>Administration</h1>
        <p>Review submitted questions and manage the question library.</p></div>
      {error && <div className="error-banner" role="alert">{error}</div>}
      {notice && <div className="success-banner" role="status">{notice}</div>}
      {checking ? <p>Checking your session...</p> : !session ? (
        <form className="question-form admin-login" onSubmit={(event) => void login(event)}>
          <h2>Administrator sign in</h2>
          <label className="form-field"><span>Username</span><input autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} maxLength={32} required /></label>
          <label className="form-field"><span>Password</span><input type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} maxLength={128} required /></label>
          <button className="primary-button" disabled={busy}>{busy ? "Signing in..." : "Sign in"}</button>
        </form>
      ) : (
        <>
          <div className="admin-toolbar"><p>Signed in as <strong>{session.username}</strong> ({session.role})</p>
            <div className="admin-actions"><a className="secondary-button" href="/docs" target="_blank" rel="noreferrer">API docs</a>
              <button className="secondary-button" disabled={busy} onClick={() => void mutate("/auth/logout", "POST")}>Sign out</button></div>
          </div>
          <ImportQuestions
            csrfToken={session.csrf_token}
            onError={handleError}
            onImported={async () => { await Promise.all([loadQuestions(status), onQuestionsChanged()]); }}
          />
          <label className="form-field admin-filter"><span>Questions</span>
            <select value={status} onChange={(event) => setStatus(event.target.value as Status)}>
              <option value="pending">Awaiting approval</option><option value="approved">Approved</option><option value="rejected">Rejected</option>
            </select>
          </label>
          {questions.length === 0 ? <p className="empty-state">No {status} questions.</p> : (
            <div className="admin-list">{questions.map((question) => (
              <article className="admin-card" key={question.id}>
                {editing?.id === question.id ? (
                  <form className="admin-edit" onSubmit={saveQuestion}>
                    <label className="form-field"><span>Topic</span><input maxLength={80} required value={editing.category} onChange={(event) => setEditing({ ...editing, category: event.target.value })} /></label>
                    <label className="form-field"><span>Difficulty</span><select value={editing.difficulty} onChange={(event) => setEditing({ ...editing, difficulty: event.target.value as Difficulty })}>{DIFFICULTIES.map((level) => <option key={level}>{level}</option>)}</select></label>
                    <label className="form-field"><span>Question</span><textarea maxLength={500} required value={editing.text} onChange={(event) => setEditing({ ...editing, text: event.target.value })} /></label>
                    <fieldset className="choice-fieldset"><legend>Answer choices <span>Select the correct answer.</span></legend>
                      <div className="choice-list">{editing.options.map((option, index) => (
                        <label className="choice-input" key={index}>
                          <input type="radio" name={`correct-${editing.id}`} aria-label={`Mark choice ${index + 1} as correct`} checked={editing.correct_answer === option} onChange={() => setEditing({ ...editing, correct_answer: option })} />
                          <input type="text" maxLength={200} required value={option} onChange={(event) => {
                            const value = event.target.value;
                            const options = editing.options.map((item, i) => i === index ? value : item);
                            setEditing({ ...editing, options, correct_answer: editing.correct_answer === option ? value : editing.correct_answer });
                          }} />
                        </label>
                      ))}</div>
                    </fieldset>
                    <div className="admin-actions"><button className="primary-button" disabled={busy}>Save changes</button><button type="button" className="secondary-button" onClick={() => setEditing(null)}>Cancel</button></div>
                  </form>
                ) : (
                  <>
                    <p className="admin-meta">{question.category} · {question.difficulty} · Submitted by {question.author_name || "Original question"}</p>
                    <h2>{question.text}</h2>
                    <ul>{question.options.map((option, index) => <li key={index}>{option}{option === question.correct_answer && <strong> (correct)</strong>}</li>)}</ul>
                    <div className="admin-actions">
                      {status === "pending" && <><button className="primary-button" disabled={busy} onClick={() => void mutate(`/admin/questions/${question.id}/approve`, "POST")}>Approve</button>
                        <button className="secondary-button" disabled={busy} onClick={() => void mutate(`/admin/questions/${question.id}/reject`, "POST")}>Reject</button></>}
                      <button className="secondary-button" disabled={busy} onClick={() => setEditing(question)}>Edit</button>
                      <button className="secondary-button" disabled={busy} onClick={() => { if (window.confirm("Delete this question?")) void mutate(`/questions/${question.id}`, "DELETE"); }}>Delete</button>
                    </div>
                  </>
                )}
              </article>
            ))}</div>
          )}
          {session.role === "owner" && <div className="admin-accounts">
            <h2>Administrators</h2>
            <p>Only the owner can add administrator accounts.</p>
            <ul>{users.map((user) => <li key={user.id}>{user.username} ({user.role})</li>)}</ul>
            <form className="question-form" onSubmit={(event) => { event.preventDefault(); void mutate("/admin/users", "POST", { username: newUsername, password: newPassword }); }}>
              <label className="form-field"><span>New username</span><input autoComplete="off" minLength={3} maxLength={32} pattern={"[a-zA-Z0-9._\\-]+"} value={newUsername} onChange={(event) => setNewUsername(event.target.value)} required /></label>
              <label className="form-field"><span>New password (at least 12 characters)</span><input type="password" autoComplete="new-password" minLength={12} maxLength={128} value={newPassword} onChange={(event) => setNewPassword(event.target.value)} required /></label>
              <button className="primary-button" disabled={busy}>Add administrator</button>
            </form>
          </div>}
        </>
      )}
    </section>
  );
}
