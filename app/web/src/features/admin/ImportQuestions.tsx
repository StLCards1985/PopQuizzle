import { useRef, useState } from "react";
import { request, type Difficulty } from "../../api";

type PreviewRow = {
  row: number;
  category: string;
  text: string;
  options: string[];
  correct_answer: string;
  author_name: string;
  difficulty: Difficulty;
};
type Preview = { rows: PreviewRow[]; errors: { row: number; message: string }[] };

const XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
const MAX_FILE_SIZE = 5 * 1024 * 1024;

export default function ImportQuestions({
  csrfToken, onImported, onError,
}: {
  csrfToken: string;
  onImported: () => Promise<void>;
  onError: (reason: unknown) => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);

  function chooseFile(nextFile: File | null) {
    setFile(nextFile);
    setPreview(null);
    setNotice("");
    setError("");
  }

  async function checkFile() {
    if (!file) return;
    setPreview(null); setError(""); setNotice("");
    if (!file.name.toLowerCase().endsWith(".xlsx")) {
      setError("Choose an Excel .xlsx workbook.");
      return;
    }
    if (file.size > MAX_FILE_SIZE) {
      setError("The workbook must be 5 MB or smaller.");
      return;
    }
    setBusy(true);
    try {
      setPreview(await request<Preview>("/admin/import/preview", {
        method: "POST",
        headers: { "Content-Type": XLSX_TYPE, "X-CSRF-Token": csrfToken },
        body: file,
      }));
    } catch (reason) { onError(reason); }
    finally { setBusy(false); }
  }

  async function importFile() {
    if (!file || !preview || preview.errors.length || !preview.rows.length) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await request<{ imported: number }>("/admin/import", {
        method: "POST",
        headers: { "Content-Type": XLSX_TYPE, "X-CSRF-Token": csrfToken },
        body: file,
      });
      setFile(null);
      setPreview(null);
      if (fileInput.current) fileInput.current.value = "";
      setNotice(`${result.imported} question${result.imported === 1 ? "" : "s"} imported and approved.`);
      try {
        await onImported();
      } catch {
        setError("Import succeeded, but the question list could not refresh. Reload the page to see the changes.");
      }
    } catch (reason) { onError(reason); }
    finally { setBusy(false); }
  }

  return (
    <section className="import-section">
      <h2>Import questions from Excel</h2>
      <p>Download the template, enter one question per row, then preview your workbook. Imported questions are approved immediately.</p>
      <p>Choose Easy, Moderate, or Hard, and provide four answer choices and a contributor name or initials for each question. Maximum 1,000 rows and 5 MB. Download a new template if yours has no Difficulty column.</p>
      <a className="secondary-button" href="/api/admin/import-template">Download Excel template</a>
      <div className="import-controls">
        <label className="form-field"><span>Excel workbook (.xlsx)</span>
          <input ref={fileInput} type="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" disabled={busy} onChange={(event) => chooseFile(event.target.files?.[0] ?? null)} />
        </label>
        <button type="button" className="secondary-button" disabled={!file || busy} onClick={() => void checkFile()}>
          {busy ? "Working..." : "Preview workbook"}
        </button>
      </div>
      {error && <div className="error-banner" role="alert">{error}</div>}
      {notice && <div className="success-banner" role="status">{notice}</div>}
      {preview && <div className="import-preview">
        <p><strong>{preview.rows.length}</strong> valid question{preview.rows.length === 1 ? "" : "s"}; <strong>{preview.errors.length}</strong> row error{preview.errors.length === 1 ? "" : "s"}.</p>
        {preview.errors.length > 0 && <>
          <p>Fix every error in Excel and preview the workbook again. No questions have been imported.</p>
          <ul className="import-errors">{preview.errors.map((item, index) => <li key={`${item.row}-${index}`}><strong>Row {item.row}:</strong> {item.message}</li>)}</ul>
        </>}
        {preview.rows.length > 0 && <div className="import-rows" aria-label="Valid question preview">
          {preview.rows.map((row) => <article className="import-row" key={row.row}>
            <p><strong>Row {row.row} · {row.category} · {row.difficulty}</strong> — {row.text}</p>
            <p>Choices: {row.options.join(" · ")}</p>
            <p>Correct: {row.correct_answer} · Contributor: {row.author_name}</p>
          </article>)}
        </div>}
        <button type="button" className="primary-button" disabled={busy || preview.errors.length > 0 || !preview.rows.length} onClick={() => void importFile()}>
          Import and approve {preview.rows.length} question{preview.rows.length === 1 ? "" : "s"}
        </button>
      </div>}
    </section>
  );
}
