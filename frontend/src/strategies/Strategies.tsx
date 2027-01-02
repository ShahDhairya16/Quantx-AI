import { useEffect, useState } from "react";
import { StrategiesDashboard } from "./StrategiesDashboard";
import { StrategyPage } from "./StrategyPage";
import type { UniverseId } from "./types";
import "./strategies.css";

const keyFromHash = () => /^#\/strategies\/([a-z]+)/.exec(window.location.hash)?.[1] ?? null;

export function Strategies() {
  const [selected, setSelected] = useState(keyFromHash);
  const [universe, setUniverse] = useState<UniverseId>("NIFTY50");

  useEffect(() => {
    const follow = () => { setSelected(keyFromHash()); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", follow);
    return () => window.removeEventListener("hashchange", follow);
  }, []);

  if (selected) return <StrategyPage key={selected} strategyKey={selected} universe={universe} setUniverse={setUniverse} />;
  return <StrategiesDashboard universe={universe} setUniverse={setUniverse} />;
}
