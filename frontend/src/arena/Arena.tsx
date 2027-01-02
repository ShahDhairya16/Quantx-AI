import { useEffect, useState } from "react";
import { getJson } from "../api";
import { errorMessage } from "../strategies/format";
import { ErrorNotice } from "../strategies/Parts";
import { PageHeading } from "../ui";
import { BattleTab } from "./BattleTab";
import { SeasonTab } from "./SeasonTab";
import type { ArenaInfo } from "./types";
import "../strategies/strategies.css";
import "./arena.css";

const tabFromHash = () => window.location.hash === "#/arena/ai" ? "ai" : "strategies";

export function Arena() {
  const [tab, setTab] = useState(tabFromHash);
  const [info, setInfo] = useState<ArenaInfo | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const follow = () => setTab(tabFromHash());
    window.addEventListener("hashchange", follow);
    return () => window.removeEventListener("hashchange", follow);
  }, []);
  useEffect(() => {
    getJson<ArenaInfo>("/api/v1/arena").then(setInfo).catch((reason) => setError(errorMessage(reason, "Could not load the Arena.")));
  }, []);

  return <>
    <PageHeading eyebrow="SAME STOCKS · SAME MONEY · SAME RULES" title="AI vs AI Arena"
      subtitle={tab === "ai" ? "AI models trade a paper portfolio from today onwards." : "Your strategies trade the same past period against each other."}
      action={<nav className="segmented arena-tabs" aria-label="Arena mode">
        <a href="#/arena" className={tab === "strategies" ? "selected" : ""} aria-current={tab === "strategies" ? "page" : undefined}>Strategy battle</a>
        <a href="#/arena/ai" className={tab === "ai" ? "selected" : ""} aria-current={tab === "ai" ? "page" : undefined}>AI season</a>
      </nav>} />
    {error && <ErrorNotice title="The Arena could not be loaded" message={error} />}
    {!info && !error && <div className="panel skeleton table-skeleton" aria-busy="true" />}
    {info && (tab === "ai" ? <SeasonTab info={info} /> : <BattleTab info={info} />)}
  </>;
}
