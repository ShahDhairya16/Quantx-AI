import type { ReactNode } from "react";

export function PageHeading({ eyebrow, title, subtitle, action }: { eyebrow: string; title: string; subtitle: string; action?: ReactNode }) {
  return <div className="page-heading"><div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{subtitle}</p></div>{action}</div>;
}

export function StatCard({ label, value, delta, positive, detail, icon }: { label: string; value: string; delta: string; positive: boolean; detail: string; icon: string }) {
  return <div className="stat-card"><div className="stat-top"><span>{label}</span><span className="stat-icon">{icon}</span></div><div className="stat-value">{value}</div><div className={`stat-delta ${positive ? "positive" : ""}`}>{delta}</div><div className="stat-detail">{detail}</div></div>;
}
