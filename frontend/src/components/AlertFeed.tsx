import type { AnomalyAlert } from "../types";

interface Props {
  alerts: AnomalyAlert[];
}

function severityClass(s: AnomalyAlert["severity"]): string {
  switch (s) {
    case "high":
      return "alert alert--high";
    case "medium":
      return "alert alert--medium";
    default:
      return "alert alert--low";
  }
}

/**
 * Scrollable anomaly timeline with severity styling and entrance motion.
 */
export function AlertFeed({ alerts }: Props) {
  return (
    <section className="alerts" aria-label="Anomaly alerts">
      <header className="alerts__head">
        <span className="alerts__title">Signal feed</span>
        <span className="alerts__hint">Live anomalies</span>
      </header>
      <div className="alerts__scroll">
        {alerts.length === 0 ? (
          <p className="alerts__empty">No anomalies yet — quiet markets or warming up.</p>
        ) : (
          <ul className="alerts__list">
            {alerts.map((a) => (
              <li key={a.id} className={severityClass(a.severity)}>
                <div className="alert__top">
                  <span className="alert__sym">{a.symbol}</span>
                  <span className={`alert__pill alert__pill--${a.severity}`}>{a.severity}</span>
                  <time className="alert__time" dateTime={a.detected_at}>
                    {new Date(a.detected_at).toLocaleTimeString()}
                  </time>
                </div>
                <p className="alert__msg">{a.message}</p>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
