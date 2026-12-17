import React from "react";

const CATEGORY_ORDER = ["Urgent", "Important", "Promotion", "Other"];

function InsightsPanel({
  activeTab,
  onTabChange,
  summaries,
  categories,
  isLoadingSummaries,
  isLoadingCategories,
  onLoadSummaries,
  onLoadCategories,
}) {
  return (
    <section
      className="card insights-panel"
      aria-label="Summaries and Categories"
    >
      <div className="panel-header">
        <div className="tabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "summaries"}
            className={`tab-btn ${activeTab === "summaries" ? "active" : ""}`}
            onClick={() => onTabChange("summaries")}
          >
            Summaries
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "categories"}
            className={`tab-btn ${activeTab === "categories" ? "active" : ""}`}
            onClick={() => onTabChange("categories")}
          >
            Categories
          </button>
        </div>

        {activeTab === "summaries" ? (
          <button
            type="button"
            className="btn btn-secondary"
            onClick={onLoadSummaries}
            disabled={isLoadingSummaries}
          >
            {isLoadingSummaries ? "Summarizing..." : "Summarize Recent"}
          </button>
        ) : (
          <button
            type="button"
            className="btn btn-secondary"
            onClick={onLoadCategories}
            disabled={isLoadingCategories}
          >
            {isLoadingCategories ? "Categorizing..." : "Categorize Recent"}
          </button>
        )}
      </div>

      {activeTab === "summaries" ? (
        <div className="insights-list">
          {summaries.length === 0 ? (
            <p className="muted-text">
              Click &ldquo;Summarize Recent&rdquo; to generate one-line
              summaries for your indexed emails.
            </p>
          ) : (
            summaries.map((item) => (
              <div key={item.id} className="insight-item">
                <div className="insight-title">{item.subject}</div>
                <div className="insight-meta">
                  {item.sender} • {item.date ? item.date.slice(0, 10) : ""}
                </div>
                <p className="insight-summary">{item.summary}</p>
              </div>
            ))
          )}
        </div>
      ) : (
        <div className="categories-grid">
          {CATEGORY_ORDER.map((cat) => {
            const items = (categories && categories[cat]) || [];
            return (
              <div
                key={cat}
                className={`category-box cat-${cat.toLowerCase()}`}
              >
                <div className="category-header">
                  <strong>{cat}</strong>
                  <span className="badge">{items.length}</span>
                </div>
                {items.length === 0 ? (
                  <p className="muted-text">No emails in this category.</p>
                ) : (
                  <ul className="category-list">
                    {items.map((item) => (
                      <li key={item.id}>
                        <span className="source-subject">{item.subject}</span>
                        <span className="source-meta">{item.sender}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}

export default InsightsPanel;
