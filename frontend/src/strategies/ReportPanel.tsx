import { useState } from "react";
import { downloadFile } from "../api";
import { errorMessage } from "./format";
import { ErrorNotice } from "./Parts";

export function ReportPanel({ strategyKey, executionId }: { strategyKey: string; executionId: string }) {
  const [format, setFormat] = useState<"xlsx" | "csv">("xlsx");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function download() {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      setMessage("Downloaded " + await downloadFile("/api/v1/strategies/" + strategyKey + "/report?format=" + format + "&execution_id=" + executionId));
    } catch (reason) {
      setError(errorMessage(reason, "The report could not be created."));
    } finally {
      setBusy(false);
    }
  }

  return <section className="panel report-panel">
    <div><h2>Download report</h2><p className="small-muted">Daily prices, every calculated value and the final ranking for each stock.{format === "xlsx" ? " Includes summary and methodology sheets." : " One flat table."}</p></div>
    <div className="heading-actions">
      <div className="segmented" role="group" aria-label="Report format">
        <button className={format === "xlsx" ? "selected" : ""} aria-pressed={format === "xlsx"} onClick={() => setFormat("xlsx")}>Excel</button>
        <button className={format === "csv" ? "selected" : ""} aria-pressed={format === "csv"} onClick={() => setFormat("csv")}>CSV</button>
      </div>
      <button className="button-primary" onClick={download} disabled={busy}>{busy ? "Creating report…" : "Download report"}</button>
    </div>
    <div className="report-status" aria-live="polite">{message}</div>
    {error && <ErrorNotice title="Download failed" message={error} />}
  </section>;
}
