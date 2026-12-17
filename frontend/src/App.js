import React, { useEffect, useRef, useState } from "react";
import "./App.css";
import {
  categorizeEmails,
  fetchHealth,
  queryEmails,
  streamIndexing,
  summarizeEmails,
} from "./api";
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
  const abortRef = useRef(null);

  useEffect(() => {
    let active = true;
    fetchHealth()
      .then((data) => {
        if (!active) return;
        if (typeof data.indexed_emails === "number") {
          setIndexedCount(data.indexed_emails);
        }
      })
      .catch(() => {
        if (!active) return;
        setError(
          "Cannot reach the Flask backend at http://localhost:5000. Make sure python app.py is running.",
        );
      });

    return () => {
      active = false;
      if (abortRef.current) {
        abortRef.current.abort();
      }
    };
  }, []);

  const handleStartIndexing = async () => {
    setError("");
    setIsIndexing(true);
    setProgress({
      stage: "collecting",
      percent: 5,
      message: "Starting email indexing...",
    });

    if (abortRef.current) {
      abortRef.current.abort();
    }
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      await streamIndexing({
        email: gmailAddress,
        appPassword,
        apiKey,
        maxEmails,
        signal: controller.signal,
        onProgress: (evt) => {
          setProgress({
            stage: evt.stage || "processing",
            percent: evt.percent ?? 50,
            message: evt.message || "",
          });
        },
        onReady: (evt) => {
          setProgress({
            stage: "ready",
            percent: 100,
            message: evt.message || "Indexing complete.",
          });
          if (typeof evt.total_indexed === "number") {
            setIndexedCount(evt.total_indexed);
          }
        },
        onError: (evt) => {
          const msg = evt.message || "Indexing failed.";
          setProgress({ stage: "error", percent: 100, message: msg });
          setError(msg);
        },
      });
    } catch (err) {
      if (err.name !== "AbortError") {
        const msg = err.message || "Connection lost while indexing.";
        setProgress({ stage: "error", percent: 100, message: msg });
        setError(msg);
      }
    } finally {
      setIsIndexing(false);
    }
  };

  const handleSendQuestion = async (text) => {
    setError("");
    const userMsg = { id: `u-${Date.now()}`, role: "user", content: text };
    setMessages((prev) => [...prev, userMsg]);
    setQuestion("");
    setIsQuerying(true);

    try {
      const data = await queryEmails({ question: text, apiKey });
      const assistantMsg = {
        id: `a-${Date.now()}`,
        role: "assistant",
        content: data.answer || "No answer returned.",
        sources: Array.isArray(data.sources) ? data.sources : [],
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } catch (err) {
      setError(err.message || "Failed to query emails.");
    } finally {
      setIsQuerying(false);
    }
  };

  const handleLoadSummaries = async () => {
    setError("");
    setIsLoadingSummaries(true);
    try {
      const data = await summarizeEmails({ count: 15, apiKey });
      setSummaries(Array.isArray(data.summaries) ? data.summaries : []);
    } catch (err) {
      setError(err.message || "Failed to summarize emails.");
    } finally {
      setIsLoadingSummaries(false);
    }
  };

  const handleLoadCategories = async () => {
    setError("");
    setIsLoadingCategories(true);
    try {
      const data = await categorizeEmails({ count: 25, apiKey });
      if (data.categories) {
        setCategories(data.categories);
      }
    } catch (err) {
      setError(err.message || "Failed to categorize emails.");
    } finally {
      setIsLoadingCategories(false);
    }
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
            onLoadSummaries={handleLoadSummaries}
            onLoadCategories={handleLoadCategories}
          />
        </div>
      </main>
    </div>
  );
}

export default App;
