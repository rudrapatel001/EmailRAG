import React from "react";

function CredentialsPanel({
  gmailAddress,
  onGmailChange,
  appPassword,
  onAppPasswordChange,
  apiKey,
  onApiKeyChange,
  maxEmails,
  onMaxEmailsChange,
  isIndexing,
  indexedCount,
  onStartIndexing,
}) {
  const handleSubmit = (e) => {
    e.preventDefault();
    onStartIndexing();
  };

  return (
    <section
      className="card credentials-panel"
      aria-label="Email Indexing Settings"
    >
      <div className="panel-header">
        <h2>Gmail &amp; API Setup</h2>
        <span className="badge">{indexedCount} indexed</span>
      </div>

      <p className="privacy-note">
        Emails are stored and embedded locally. Only relevant excerpts are sent
        to the NVIDIA / Groq LLM API when you ask questions, summarize, or
        categorize. Your Gmail App Password is never saved to disk.
      </p>

      <form onSubmit={handleSubmit} className="credentials-form">
        <label className="field">
          <span>Gmail Address</span>
          <input
            type="email"
            placeholder="you@gmail.com"
            value={gmailAddress}
            onChange={(e) => onGmailChange(e.target.value)}
            disabled={isIndexing}
            required
          />
        </label>

        <label className="field">
          <span>Gmail IMAP App Password (2FA)</span>
          <input
            type="password"
            placeholder="16-character app password"
            value={appPassword}
            onChange={(e) => onAppPasswordChange(e.target.value)}
            disabled={isIndexing}
            required
          />
        </label>

        <label className="field">
          <span>NVIDIA / Groq API Key</span>
          <input
            type="password"
            placeholder="nvapi-... or gsk_... (optional if set in .env)"
            value={apiKey}
            onChange={(e) => onApiKeyChange(e.target.value)}
            disabled={isIndexing}
          />
        </label>

        <label className="field">
          <span>Max Recent Emails to Index</span>
          <input
            type="number"
            min={1}
            max={200}
            value={maxEmails}
            onChange={(e) => onMaxEmailsChange(Number(e.target.value) || 50)}
            disabled={isIndexing}
          />
        </label>

        <button
          type="submit"
          className="btn btn-primary"
          disabled={isIndexing || !gmailAddress.trim() || !appPassword.trim()}
        >
          {isIndexing ? "Indexing..." : "Start Indexing"}
        </button>
      </form>
    </section>
  );
}

export default CredentialsPanel;
