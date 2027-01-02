import { useCallback, useEffect, useRef, useState } from "react";
import { getJson, postJson } from "../api";
import { errorMessage } from "./format";
import type { Execution, UniverseId } from "./types";

const POLL_MS = 1500;
const wait = (ms: number) => new Promise((resolve) => window.setTimeout(resolve, ms));

/** Starts a backend run and follows it until it finishes. Returns null if it failed or was abandoned. */
export function useRun() {
  const [progress, setProgress] = useState<{ key: string; done: number; total: number } | null>(null);
  const [error, setError] = useState("");
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  const run = useCallback(async (key: string, universe: UniverseId, force = false): Promise<Execution | null> => {
    setError("");
    setProgress({ key, done: 0, total: 0 });
    try {
      const base = "/api/v1/strategies/" + key;
      let state = await postJson<Execution>(base + "/run", { universe, force });
      while (state.status === "RUNNING") {
        await wait(POLL_MS);
        if (!mounted.current) return null;
        state = await getJson<Execution>(base + "/executions/" + state.execution_id);
        setProgress({ key, done: state.processed_stocks, total: state.total_stocks });
      }
      if (state.status === "FAILED") throw new Error(state.error ?? "The run failed.");
      return state;
    } catch (reason) {
      if (mounted.current) setError(errorMessage(reason, "The run failed."));
      return null;
    } finally {
      if (mounted.current) setProgress(null);
    }
  }, []);

  return { run, progress, error };
}

export function progressText(progress: { done: number; total: number }): string {
  return progress.total ? "Loading prices " + progress.done + "/" + progress.total : "Starting…";
}
