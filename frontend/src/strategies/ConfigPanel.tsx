import { useState } from "react";
import type { FormEvent } from "react";
import { requestJson } from "../api";
import { errorMessage } from "./format";
import { ErrorNotice } from "./Parts";
import type { Configuration, ParameterValue } from "./types";

const OPTION_LABELS: Record<string, string> = {
  reentry: "Close back inside the bands", reentry_rsi: "Back inside, after an extreme RSI", none: "None (signal on the breach)",
};

export function ConfigPanel({ strategyKey, configuration, busy, onSaved }: {
  strategyKey: string; configuration: Configuration; busy: boolean; onSaved: () => void;
}) {
  // Numbers stay text while typing, so a half-typed or empty field is not turned into 0.
  const [draft, setDraft] = useState<Record<string, string | boolean>>(() =>
    Object.fromEntries(Object.entries(configuration.parameters).map(([key, value]) => [key, typeof value === "boolean" ? value : String(value)])));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const path = "/api/v1/strategies/" + strategyKey + "/config";

  async function send(method: "PUT" | "DELETE", body?: Record<string, ParameterValue>) {
    setSaving(true);
    setError("");
    try {
      await requestJson(path, { method, ...(body ? { body: JSON.stringify(body) } : {}) });
      onSaved();
    } catch (reason) {
      setError(errorMessage(reason, "The settings could not be saved."));
    } finally {
      setSaving(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const body = Object.fromEntries(Object.entries(draft).map(([key, value]) =>
      [key, typeof configuration.parameters[key] === "number" ? Number(value) : value]));
    void send("PUT", body);
  }

  return <section className="panel">
    <div className="panel-heading"><h2>Configuration</h2><span className="data-label">{configuration.customised ? "Your settings" : "Defaults"}</span></div>
    {error && <ErrorNotice title="Check these settings" message={error} />}
    <form onSubmit={submit}>
      <div className="form-grid config-grid">
        {Object.entries(configuration.schema).map(([key, field]) => {
          const value = draft[key];
          if (typeof value === "boolean") {
            return <label key={key} className="config-check"><input type="checkbox" checked={value} onChange={(event) => setDraft({ ...draft, [key]: event.target.checked })} />{field.title}</label>;
          }
          return <label key={key}>{field.title}
            {field.enum
              ? <select value={value} onChange={(event) => setDraft({ ...draft, [key]: event.target.value })}>{field.enum.map((option) => <option key={option} value={option}>{OPTION_LABELS[option] ?? option}</option>)}</select>
              : <input type="number" required min={field.minimum} max={field.maximum} step={field.type === "integer" ? 1 : "any"} value={value} onChange={(event) => setDraft({ ...draft, [key]: event.target.value })} />}
          </label>;
        })}
      </div>
      <div className="config-actions">
        <button className="button-primary" type="submit" disabled={saving || busy}>{saving ? "Saving…" : "Save and run"}</button>
        <button className="button-quiet" type="button" disabled={saving || busy || !configuration.customised} onClick={() => void send("DELETE")}>Reset to defaults</button>
      </div>
    </form>
  </section>;
}
