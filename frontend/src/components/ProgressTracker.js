import React from "react";

const STAGES = [
  { key: "collecting", label: "Collecting emails" },
  { key: "processing", label: "Processing emails" },
  { key: "indexing", label: "Creating vector index" },
  { key: "ready", label: "Ready" },
];

function getStageIndex(stage) {
  return STAGES.findIndex((s) => s.key === stage);
}

function ProgressTracker({ stage, percent, message }) {
  if (!stage || stage === "idle") {
    return null;
  }

  const activeIdx = getStageIndex(stage);

  return (
    <section className="card progress-panel" aria-live="polite">
      <div className="progress-header">
        <strong>Indexing Progress</strong>
        <span>{percent}%</span>
      </div>

      <div
        className="progress-bar-track"
        role="progressbar"
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div
          className={`progress-bar-fill ${stage === "error" ? "is-error" : ""}`}
          style={{ width: `${Math.min(100, Math.max(0, percent))}%` }}
        />
      </div>

      <ol className="progress-steps">
        {STAGES.map((step, idx) => {
          let stateClass = "pending";
          if (stage === "ready" || (activeIdx > idx && stage !== "error")) {
            stateClass = "done";
          } else if (activeIdx === idx) {
            stateClass = "active";
          }
          return (
            <li key={step.key} className={`progress-step ${stateClass}`}>
              <span className="step-dot" aria-hidden="true" />
              <span>{step.label}</span>
            </li>
          );
        })}
      </ol>

      {message && <p className="progress-message">{message}</p>}
    </section>
  );
}

export default ProgressTracker;
