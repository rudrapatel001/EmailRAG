import React, { useState } from "react";
import "./App.css";
import ChatWindow from "./components/ChatWindow";
import CredentialsPanel from "./components/CredentialsPanel";
import InsightsPanel from "./components/InsightsPanel";
import ProgressTracker from "./components/ProgressTracker";

function App() {
  const [gmailAddress, setGmailAddress] = useState("");
  const [appPassword, setAppPassword] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [maxEmails, setMaxEmails] = useState(50);

  const [indexedCount, setIndexedCount] = useState(0);
  const [isIndexing, setIsIndexing] = useState(false);
  const [progress, setProgress] = useState({
    stage: "idle",
    percent: 0,
    message: "",
  });

  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");
  const [isQuerying, setIsQuerying] = useState(false);

  const [activeTab, setActiveTab] = useState("summaries");
  const [summaries, setSummaries] = useState([]);
  const [categories, setCategories] = useState({
    Urgent: [],
    Important: [],
    Promotion: [],
    Other: [],
  });
  const [isLoadingSummaries, setIsLoadingSummaries] = useState(false);
  const [isLoadingCategories, setIsLoadingCategories] = useState(false);

  const [error, setError] = useState("");

  // Phase 5 will wire these handlers to the live Flask API & SSE stream
  const handleStartIndexing = () => {
    setError("");
    setProgress({
      stage: "ready",
      percent: 100,
      message:
        "UI preview ready. Backend SSE integration will be connected in Phase 5.",
    });
  };

  const handleSendQuestion = (text) => {
    setError("");
    const userMsg = { id: `u-${Date.now()}`, role: "user", content: text };
    const assistantMsg = {
      id: `a-${Date.now() + 1}`,
      role: "assistant",
      content:
        "Backend `/api/query` integration will be connected in **Phase 5**.",
      sources: [],
    };
    setMessages((prev) => [...prev, userMsg, assistantMsg]);
    setQuestion("");
  };

  return (
    <div className="app-shell">
      <header className="app-header">
        <div>
          <h1>Local Email RAG Assistant</h1>
          <p>Index Gmail locally with ChromaDB and query with Meta Llama</p>
        </div>
      </header>

      {error && (
        <div className="error-banner" role="alert">
          <span>{error}</span>
          <button
            type="button"
            onClick={() => setError("")}
            aria-label="Dismiss error"
          >
            ×
          </button>
        </div>
      )}

      <main className="app-grid">
        <aside className="sidebar-column">
          <CredentialsPanel
            gmailAddress={gmailAddress}
            onGmailChange={setGmailAddress}
            appPassword={appPassword}
            onAppPasswordChange={setAppPassword}
            apiKey={apiKey}
            onApiKeyChange={setApiKey}
            maxEmails={maxEmails}
            onMaxEmailsChange={setMaxEmails}
            isIndexing={isIndexing}
            indexedCount={indexedCount}
            onStartIndexing={handleStartIndexing}
          />
          <ProgressTracker
            stage={progress.stage}
            percent={progress.percent}
            message={progress.message}
          />
        </aside>

        <div className="main-column">
          <ChatWindow
            messages={messages}
            question={question}
            onQuestionChange={setQuestion}
            onSendQuestion={handleSendQuestion}
            onClearHistory={() => setMessages([])}
            isQuerying={isQuerying}
          />

          <InsightsPanel
            activeTab={activeTab}
            onTabChange={setActiveTab}
            summaries={summaries}
            categories={categories}
            isLoadingSummaries={isLoadingSummaries}
            isLoadingCategories={isLoadingCategories}
            onLoadSummaries={() =>
              setError("Summaries will be connected in Phase 5.")
            }
            onLoadCategories={() =>
              setError("Categories will be connected in Phase 5.")
            }
          />
        </div>
      </main>
    </div>
  );
}

export default App;
