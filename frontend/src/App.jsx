import { useMemo, useRef, useState } from "react";
import "./App.css";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

const SUGGESTIONS = [
  { label: "Fixed Deposits", question: "What is the minimum fixed deposit amount?" },
  { label: "UPI refunds", question: "My UPI transaction failed but money was deducted. When will I receive a refund?" },
  { label: "Credit cards", question: "What is the foreign currency markup on the FinBase Luxe card?" },
  { label: "Savings", question: "What is the minimum balance required for a FinBase Digital Savings Account?" },
  { label: "Personal loans", question: "What is the foreclosure charge if I close my personal loan in 18 months?" },
  { label: "KYC", question: "What Officially Valid Documents are accepted for KYC?" },
];

function createConversationId() {
  return `conv-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function cleanAnswer(text) {
  return (text || "")
    .replace(/\*\*(.*?)\*\*/g, "$1")
    .replace(/^\s*\*\s+/gm, "• ");
}

export default function App() {
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      content:
        "Hello. Ask about FinBase fixed deposits, payments, cards, savings, loans, or KYC. Answers are grounded in the official policy documents.",
      sources: [],
      grounded: true,
    },
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [conversationId, setConversationId] = useState(createConversationId);
  const listRef = useRef(null);

  const canSend = useMemo(() => !loading, [loading]);

  async function sendQuestion(rawQuestion) {
    const question = rawQuestion.trim();
    if (!question || loading) {
      if (!question) setError("Please enter a question.");
      return;
    }

    setError("");
    setLoading(true);
    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: question }]);

    try {
      const response = await fetch(`${API_BASE}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, conversation_id: conversationId }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(payload.detail || "The assistant could not answer right now.");
      }
      if (payload.conversation_id) setConversationId(payload.conversation_id);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: payload.answer,
          sources: payload.sources || [],
          grounded: payload.grounded,
        },
      ]);
    } catch (err) {
      setError(err.message || "Network error. Please try again.");
    } finally {
      setLoading(false);
      requestAnimationFrame(() => {
        listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
      });
    }
  }

  function resetConversation() {
    setConversationId(createConversationId());
    setError("");
    setMessages([
      {
        role: "assistant",
        content:
          "Hello. Ask about FinBase fixed deposits, payments, cards, savings, loans, or KYC. Answers are grounded in the official policy documents.",
        sources: [],
        grounded: true,
      },
    ]);
  }

  return (
    <div className="page">
      <header className="header">
        <div>
          <p className="eyebrow">FinBase Support</p>
          <h1>Customer Support Assistant</h1>
          <p className="subtitle">Grounded answers from the official FinBase knowledge base.</p>
        </div>
        <button className="ghost" type="button" onClick={resetConversation}>
          New conversation
        </button>
      </header>

      <section className="suggestions" aria-label="Suggested questions">
        {SUGGESTIONS.map((item) => (
          <button key={item.label} type="button" onClick={() => sendQuestion(item.question)}>
            {item.label}
          </button>
        ))}
      </section>

      <main className="chat" ref={listRef}>
        {messages.map((message, index) => (
          <article key={`${message.role}-${index}`} className={`bubble ${message.role}`}>
            <p>{cleanAnswer(message.content)}</p>
            {message.role === "assistant" && message.grounded === false && (
              <p className="notice">This question is not covered by the supplied FinBase documents.</p>
            )}
            {message.sources?.length > 0 && (
              <div className="sources">
                <h2>Sources</h2>
                {message.sources.map((source, sourceIndex) => (
                  <div className="source-card" key={`${source.pdf}-${source.page}-${sourceIndex}`}>
                    <strong>{source.pdf}</strong>
                    <span>Page {source.page}</span>
                    <span>{source.section}</span>
                  </div>
                ))}
              </div>
            )}
          </article>
        ))}
        {loading && <p className="loading">Retrieving policy context and drafting a grounded answer…</p>}
      </main>

      {error && <p className="error">{error}</p>}

      <form
        className="composer"
        onSubmit={(event) => {
          event.preventDefault();
          sendQuestion(input);
        }}
      >
        <input
          value={input}
          onChange={(event) => setInput(event.target.value)}
          placeholder="Ask a FinBase policy question"
          aria-label="Question"
        />
        <button type="submit" disabled={!canSend}>
          Send
        </button>
      </form>
    </div>
  );
}
