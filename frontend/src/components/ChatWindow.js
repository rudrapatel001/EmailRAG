import React from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

const SAMPLE_QUESTIONS = [
  "How many emails did I receive?",
  "Summarize my last 50 emails",
  "Find emails about project Apollo",
  "Show important emails from last week",
];

function ChatWindow({
  messages,
  question,
  onQuestionChange,
  onSendQuestion,
  onClearHistory,
  isQuerying,
}) {
  const handleSubmit = (e) => {
    e.preventDefault();
    if (question.trim() && !isQuerying) {
      onSendQuestion(question.trim());
    }
  };

  return (
    <section className="card chat-panel" aria-label="Email Assistant Chat">
      <div className="panel-header">
        <h2>Ask Your Inbox</h2>
        {messages.length > 0 && (
          <button
            type="button"
            className="btn btn-ghost"
            onClick={onClearHistory}
            disabled={isQuerying}
          >
            Clear Chat
          </button>
        )}
      </div>

      <div className="chat-history">
        {messages.length === 0 ? (
          <div className="chat-empty">
            <p>Index your emails and ask a question to get started.</p>
            <div className="sample-prompts">
              {SAMPLE_QUESTIONS.map((sample) => (
                <button
                  key={sample}
                  type="button"
                  className="chip"
                  onClick={() => onQuestionChange(sample)}
                >
                  {sample}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => (
            <article key={msg.id} className={`chat-bubble ${msg.role}`}>
              <div className="bubble-role">
                {msg.role === "user" ? "You" : "Assistant"}
              </div>
              <div className="bubble-content">
                {msg.role === "assistant" ? (
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>
                    {msg.content}
                  </ReactMarkdown>
                ) : (
                  <p>{msg.content}</p>
                )}
              </div>

              {msg.sources && msg.sources.length > 0 && (
                <div className="sources-box">
                  <strong>Sources ({msg.sources.length})</strong>
                  <ul>
                    {msg.sources.map((src, idx) => (
                      <li key={`${src.email_id}-${idx}`}>
                        <span className="source-subject">{src.subject}</span>
                        <span className="source-meta">
                          {src.sender} •{" "}
                          {src.date ? src.date.slice(0, 10) : "Unknown date"} •
                          ID #{src.email_id}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </article>
          ))
        )}

        {isQuerying && (
          <div className="chat-bubble assistant loading-bubble">
            Searching emails and generating answer...
          </div>
        )}
      </div>

      <form onSubmit={handleSubmit} className="chat-input-form">
        <input
          type="text"
          placeholder="Ask anything about your indexed emails..."
          value={question}
          onChange={(e) => onQuestionChange(e.target.value)}
          disabled={isQuerying}
          aria-label="Ask a question"
        />
        <button
          type="submit"
          className="btn btn-primary"
          disabled={isQuerying || !question.trim()}
        >
          {isQuerying ? "Sending..." : "Send"}
        </button>
      </form>
    </section>
  );
}

export default ChatWindow;
