import { useState, useEffect, useRef, useCallback } from "react";
import { Bot, Sparkles, Snowflake } from "lucide-react";
import { getCsrfToken } from "../../services/authService";
import "../../css/Chatbot.css";

async function readJsonResponse(response) {
  const text = await response.text();
  try {
    return JSON.parse(text);
  } catch {
    throw new Error(
      `Server returned an unexpected response (HTTP ${response.status}). Please ensure the backend server is restarted.`,
    );
  }
}

const ALLOWED_INTERNAL_LINK_RE =
  /^\/(?:|artists(?:\/\d+)?|book-artist\/\d+|teams\/\d+|customer-dashboard|artist-dashboard|artist-register|about|contact|login|register)(?:\?[^\s)]*)?$/;

function isSafeInternalRoute(path) {
  return typeof path === "string" && ALLOWED_INTERNAL_LINK_RE.test(path.trim());
}

function renderInlineFormatting(text, onNavigate) {
  const tokenRegex =
    /(\*\*[^*]+\*\*|\[[^\]]+\]\(\/[^)\s]+\)|`\/[a-z0-9\-/]+`)/g;
  const parts = String(text).split(tokenRegex);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>;
    }
    const mdLink = part.match(/^\[([^\]]+)\]\((\/[^)\s]+)\)$/);
    if (mdLink && isSafeInternalRoute(mdLink[2]) && onNavigate) {
      return (
        <button
          key={idx}
          type="button"
          className="chatbot-inline-link"
          onClick={() => onNavigate(mdLink[2])}
        >
          {mdLink[1]}
        </button>
      );
    }
    const codeRoute = part.match(/^`(\/[a-z0-9\-/]+)`$/);
    if (codeRoute && isSafeInternalRoute(codeRoute[1]) && onNavigate) {
      return (
        <button
          key={idx}
          type="button"
          className="chatbot-inline-link"
          onClick={() => onNavigate(codeRoute[1])}
        >
          {codeRoute[1]}
        </button>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

function FormattedMessage({ content, onNavigate = null }) {
  const lines = String(content || "").split(/\r?\n/);
  const blocks = [];
  let listItems = [];
  let listType = null;

  const flushList = (keyPrefix) => {
    if (listItems.length === 0) return;
    if (listType === "ol") {
      blocks.push(
        <ol key={`${keyPrefix}-ol`} className="chatbot-fmt-list">
          {listItems.map((item, i) => (
            <li key={i}>{renderInlineFormatting(item, onNavigate)}</li>
          ))}
        </ol>,
      );
    } else {
      blocks.push(
        <ul key={`${keyPrefix}-ul`} className="chatbot-fmt-list">
          {listItems.map((item, i) => (
            <li key={i}>{renderInlineFormatting(item, onNavigate)}</li>
          ))}
        </ul>,
      );
    }
    listItems = [];
    listType = null;
  };

  lines.forEach((rawLine, idx) => {
    const line = rawLine.trim();
    if (!line) {
      flushList(`empty-${idx}`);
      return;
    }

    const headingMatch = line.match(/^#{1,3}\s+(.+)$/);
    if (headingMatch) {
      flushList(`hd-${idx}`);
      blocks.push(
        <div key={`h-${idx}`} className="chatbot-fmt-heading">
          {renderInlineFormatting(headingMatch[1], onNavigate)}
        </div>,
      );
      return;
    }

    const ulMatch = line.match(/^[-*•]\s+(.+)$/);
    if (ulMatch) {
      if (listType === "ol") flushList(`sw-${idx}`);
      listType = "ul";
      listItems.push(ulMatch[1]);
      return;
    }

    const olMatch = line.match(/^\d+[.)]\s+(.+)$/);
    if (olMatch) {
      if (listType === "ul") flushList(`sw-${idx}`);
      listType = "ol";
      listItems.push(olMatch[1]);
      return;
    }

    flushList(`p-${idx}`);
    blocks.push(
      <p key={`p-${idx}`} className="chatbot-fmt-para">
        {renderInlineFormatting(line, onNavigate)}
      </p>,
    );
  });

  flushList("end");
  return <div className="chatbot-fmt-root">{blocks}</div>;
}

const GUEST_FAQ_ITEMS = [
  {
    question: "How do I navigate TalentHire?",
    answer:
      "Browse performers and collaboration teams on [Explore Artists](/artists), create an account on [Register](/register), or sign in at [Login](/login). Once signed in, manage everything from your Customer or Artist Dashboard.",
  },
  {
    question: "How does artist discovery and service coverage work?",
    answer:
      "Visit [Explore Artists](/artists) to filter by category, state, exact service district, and budget. Only artists who selected your district in their service coverage can be booked there.",
  },
  {
    question: "How do individual and team bookings work?",
    answer:
      "Select an artist or collaboration team on [Explore Artists](/artists), pick an available date, and submit a request. Team bookings require team owner approval and 48-hour member confirmations, followed by a 24-hour Razorpay payment window.",
  },
  {
    question: "What are the payment and refund rules?",
    answer:
      "Payments are processed securely via Razorpay with an **8%** platform commission. Customer cancellations receive **100%** (>7 days before event), **50%** (3–7 days), or **0%** (<3 days), and **100%** if cancelled by the artist or admin.",
  },
  {
    question: "How do I register or get account support?",
    answer:
      "Sign up as a Customer or Performing Artist on [Register](/register). For general help or platform contact details, visit [Contact Us](/contact) or [About](/about).",
  },
  {
    question: "Planning a Christmas or New Year event?",
    answer:
      "Peak December dates book quickly! Browse singers, live bands, DJs, and collaboration packages on [Explore Artists](/artists) and check each artist's availability calendar early before sending your request.",
  },
];

const ROLE_CONFIG = {
  customer: {
    subtitle: "Holiday Event Concierge · Customer AI",
    welcome:
      "Season's greetings! I'm the TalentHire AI Assistant. Looking to book live singers, DJs, bands, or teams for a Christmas or New Year celebration? Ask me about active discounts, upcoming performances, artist reviews, bookings, rescheduling, payments, or refunds.",
    suggestions: [
      "Which artists have discounts right now?",
      "Show upcoming performances on TalentHire",
      "Show my upcoming bookings",
      "Check my rescheduling requests",
      "Check my contact submissions",
    ],
  },
  artist: {
    subtitle: "Holiday Event Concierge · Artist AI",
    welcome:
      "Season's greetings! I'm the TalentHire AI Assistant for Performing Artists. Ask me about your offers & discounts, latest reviews, pending bookings, earnings & team payouts, support tickets, or availability.",
    suggestions: [
      "Show my current offers and discounts",
      "What are my latest reviews?",
      "Show my pending booking requests",
      "Show my earnings and team payouts",
      "Check my support tickets",
    ],
  },
};

function Chatbot({ user, navigate }) {
  const [isOpen, setIsOpen] = useState(false);
  const [guestSelectedFaq, setGuestSelectedFaq] = useState(null);
  const [messages, setMessages] = useState([]);
  const [sessionId, setSessionId] = useState(null);
  const [inputValue, setInputValue] = useState("");
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [sending, setSending] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [error, setError] = useState("");

  const messagesEndRef = useRef(null);
  const inputRef = useRef(null);
  const tempIdRef = useRef(0);
  const [headerSparkle, setHeaderSparkle] = useState(false);
  const [holidayFlurry, setHolidayFlurry] = useState(false);
  const sparkleTimerRef = useRef(null);
  const flurryTimerRef = useRef(null);

  useEffect(() => {
    return () => {
      if (sparkleTimerRef.current) clearTimeout(sparkleTimerRef.current);
      if (flurryTimerRef.current) clearTimeout(flurryTimerRef.current);
    };
  }, []);

  const isAuthenticated = Boolean(user);
  const uiRole =
    user?.is_artist || user?.role === "artist" ? "artist" : "customer";
  const roleConfig = ROLE_CONFIG[uiRole];

  useEffect(() => {
    const handleOpenEvent = () => {
      setIsOpen(true);
    };
    window.addEventListener("talenthire:open-chatbot", handleOpenEvent);
    return () =>
      window.removeEventListener("talenthire:open-chatbot", handleOpenEvent);
  }, []);

  const handleInternalNavigate = useCallback(
    (path) => {
      setIsOpen(false);
      if (navigate) navigate(path);
    },
    [navigate],
  );

  const loadHistory = useCallback(async () => {
    if (!isAuthenticated) return;
    setLoadingHistory(true);
    setError("");

    try {
      const response = await fetch("/api/chat/history/", {
        method: "GET",
        credentials: "include",
      });
      const data = await readJsonResponse(response);
      if (!response.ok) {
        throw new Error(data.error || "Unable to load chat history.");
      }
      setSessionId(data.session_id ?? null);
      setMessages(Array.isArray(data.messages) ? data.messages : []);
    } catch (err) {
      setError(err.message || "Unable to load conversation history.");
    } finally {
      setLoadingHistory(false);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    if (isAuthenticated && isOpen) {
      loadHistory();
    }
  }, [isAuthenticated, isOpen, loadHistory]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending, isOpen]);

  useEffect(() => {
    if (isOpen && isAuthenticated) {
      inputRef.current?.focus();
    }
  }, [isOpen, isAuthenticated]);

  async function sendMessageText(rawText) {
    const trimmed = rawText.trim();
    if (!trimmed || sending || resetting || !isAuthenticated) return;

    if (/(abracadabra|jingle|merry\s*christmas|santa|xmas)/i.test(trimmed)) {
      setHeaderSparkle(true);
      if (sparkleTimerRef.current) clearTimeout(sparkleTimerRef.current);
      sparkleTimerRef.current = setTimeout(() => setHeaderSparkle(false), 2600);
    }

    if (/(jingle|merry\s*christmas|santa|xmas|snow)/i.test(trimmed)) {
      setHolidayFlurry(true);
      if (flurryTimerRef.current) clearTimeout(flurryTimerRef.current);
      flurryTimerRef.current = setTimeout(() => setHolidayFlurry(false), 3200);
    }

    setError("");
    setInputValue("");

    tempIdRef.current += 1;
    const tempId = `temp-${tempIdRef.current}`;
    const optimisticUserMsg = {
      id: tempId,
      sender: "user",
      content: trimmed,
    };
    setMessages((prev) => [...prev, optimisticUserMsg]);
    setSending(true);

    try {
      const csrfToken = await getCsrfToken();
      const response = await fetch("/api/chat/message/", {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify({
          message: trimmed,
          ...(sessionId ? { session_id: sessionId } : {}),
        }),
      });

      const data = await readJsonResponse(response);
      if (!response.ok) {
        throw new Error(data.error || "Failed to get a response.");
      }

      setSessionId(data.session_id ?? sessionId);
      setMessages((prev) => {
        const withoutTemp = prev.filter((m) => m.id !== tempId);
        return [...withoutTemp, data.user_message, data.assistant_message];
      });
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id !== tempId));
      setInputValue(trimmed);
      setError(err.message || "Something went wrong. Please try again.");
    } finally {
      setSending(false);
    }
  }

  function handleFormSubmit(e) {
    e.preventDefault();
    sendMessageText(inputValue);
  }

  async function handleResetChat() {
    if (!isAuthenticated || sending || resetting) return;
    setResetting(true);
    setError("");

    try {
      const csrfToken = await getCsrfToken();
      const response = await fetch("/api/chat/reset/", {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
      });
      const data = await readJsonResponse(response);
      if (!response.ok) {
        throw new Error(data.error || "Unable to reset conversation.");
      }
      setSessionId(data.session_id ?? null);
      setMessages([]);
    } catch (err) {
      setError(err.message || "Unable to reset conversation.");
    } finally {
      setResetting(false);
    }
  }

  const lastMessage =
    messages.length > 0 ? messages[messages.length - 1] : null;
  const followupSuggestions =
    lastMessage?.sender === "assistant" &&
    Array.isArray(lastMessage?.metadata?.suggestions)
      ? lastMessage.metadata.suggestions
      : [];

  return (
    <div className="chatbot">
      {isOpen && (
        <section
          className="chatbot-window"
          aria-label="TalentHire AI Assistant"
        >
          <header className={`chatbot-header festive-header ${headerSparkle ? "sparkle-active" : ""}`}>
            <div className="chatbot-header-info">
              <div className="chatbot-header-icon">
                {headerSparkle ? (
                  <Sparkles
                    size={20}
                    color="#FFB74D"
                    strokeWidth={2.2}
                    className="chatbot-sparkle-icon"
                    aria-hidden="true"
                  />
                ) : (
                  <Bot
                    size={20}
                    color="#FF5722"
                    strokeWidth={2.2}
                    aria-hidden="true"
                  />
                )}
              </div>
              <div>
                <strong className="chatbot-header-title-row">
                  TalentHire AI
                  <Snowflake size={13} className="chatbot-header-snowflake" aria-hidden="true" />
                </strong>
                <small>
                  {isAuthenticated ? roleConfig.subtitle : "Holiday Event Concierge"}
                </small>
              </div>
            </div>

            <div className="chatbot-header-actions">
              {isAuthenticated && (
                <button
                  type="button"
                  className="chatbot-reset-btn"
                  onClick={handleResetChat}
                  disabled={sending || resetting}
                  title="Start a new conversation"
                >
                  {resetting ? "..." : "New Chat"}
                </button>
              )}
              <button
                type="button"
                className="chatbot-close"
                onClick={() => setIsOpen(false)}
                aria-label="Close support"
              >
                <svg
                  width="18"
                  height="18"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2.2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <line x1="18" y1="6" x2="6" y2="18" />
                  <line x1="6" y1="6" x2="18" y2="18" />
                </svg>
              </button>
            </div>
          </header>

          <div className={`chatbot-messages${holidayFlurry ? " holiday-flurry" : ""}`}>
            {holidayFlurry && (
              <div className="chatbot-flurry-overlay" aria-hidden="true">
                {Array.from({ length: 12 }).map((_, idx) => (
                  <span key={idx} className={`chatbot-flurry-flake flake-${idx % 6}`}>
                    ❄
                  </span>
                ))}
              </div>
            )}
            {!isAuthenticated ? (
              <div className="chatbot-auth-gate">
                <div className="chat-message assistant">
                  <FormattedMessage
                    content="Season's greetings! Welcome to TalentHire — explore our quick answers below or sign in to find singers, DJs, bands, or entertainers for your holiday and year-end events."
                    onNavigate={handleInternalNavigate}
                  />
                </div>
                <div className="chatbot-suggestions">
                  <span className="chatbot-suggestions-label">
                    Quick guide &amp; FAQ:
                  </span>
                  {GUEST_FAQ_ITEMS.map((item) => (
                    <button
                      type="button"
                      key={item.question}
                      className="chatbot-suggestion-chip"
                      onClick={() => setGuestSelectedFaq(item)}
                    >
                      {item.question}
                    </button>
                  ))}
                </div>
                {guestSelectedFaq && (
                  <div className="chatbot-msg-group">
                    <div className="chat-message user">
                      {guestSelectedFaq.question}
                    </div>
                    <div className="chat-message assistant">
                      <FormattedMessage
                        content={guestSelectedFaq.answer}
                        onNavigate={handleInternalNavigate}
                      />
                    </div>
                  </div>
                )}
                <button
                  type="button"
                  className="chatbot-signin-btn"
                  onClick={() => handleInternalNavigate("/login")}
                >
                  Sign In to Chat
                </button>
              </div>
            ) : loadingHistory ? (
              <div className="chatbot-status-text">Loading conversation...</div>
            ) : (
              <>
                <div className="chat-message assistant">
                  <FormattedMessage
                    content={roleConfig.welcome}
                    onNavigate={handleInternalNavigate}
                  />
                </div>

                {messages.length === 0 && (
                  <div className="chatbot-suggestions">
                    <span className="chatbot-suggestions-label">
                      Suggested questions:
                    </span>
                    {roleConfig.suggestions.map((question) => (
                      <button
                        type="button"
                        key={question}
                        className="chatbot-suggestion-chip"
                        onClick={() => sendMessageText(question)}
                        disabled={sending}
                      >
                        {question}
                      </button>
                    ))}
                  </div>
                )}

                {messages.map((msg) => {
                  const artistCards =
                    msg.sender === "assistant" &&
                    Array.isArray(msg.metadata?.artists)
                      ? msg.metadata.artists
                      : [];
                  return (
                    <div key={msg.id} className="chatbot-msg-group">
                      <div
                        className={`chat-message ${msg.sender === "user" ? "user" : "assistant"}`}
                      >
                        {msg.sender === "user" ? (
                          msg.content
                        ) : (
                          <FormattedMessage
                            content={msg.content}
                            onNavigate={handleInternalNavigate}
                          />
                        )}
                      </div>

                      {artistCards.length > 0 && (
                        <div className="chatbot-artist-cards">
                          {artistCards.map((artist) => {
                            const activeOffer =
                              artist.active_offer && artist.active_offer.status === "active"
                                ? artist.active_offer
                                : null;
                            const hasActiveDiscount = Boolean(
                              activeOffer ||
                                (artist.has_active_offer && artist.discounted_price_inr),
                            );
                            const originalPriceNum = Number(
                              activeOffer?.original_price || artist.starting_price_inr || 0,
                            );
                            const discountedPriceNum = Number(
                              activeOffer?.discounted_price ||
                                artist.discounted_price_inr ||
                                originalPriceNum,
                            );
                            const pctNum = Number(
                              activeOffer?.discount_percentage ||
                                artist.discount_percentage ||
                                0,
                            );
                            const pctLabel =
                              hasActiveDiscount && Number.isFinite(pctNum) && pctNum > 0
                                ? `${pctNum % 1 === 0 ? pctNum.toFixed(0) : pctNum}% OFF`
                                : "";

                            return (
                              <div
                                key={artist.artist_id}
                                className="chatbot-artist-card"
                              >
                                <div className="chatbot-artist-card-top">
                                  <div>
                                    <div className="chatbot-artist-name">
                                      {artist.stage_name}
                                      {artist.is_verified && (
                                        <span
                                          className="chatbot-verified-badge"
                                          title="Verified Artist"
                                        >
                                          ✓ Verified
                                        </span>
                                      )}
                                    </div>
                                    <div className="chatbot-artist-meta">
                                      {artist.category}
                                      {artist.service_coverage_label
                                        ? ` • ${artist.service_coverage_label}`
                                        : artist.location
                                          ? ` • ${artist.location}`
                                          : ""}
                                    </div>
                                  </div>
                                  {originalPriceNum > 0 && (
                                    <div className="chatbot-artist-pricing">
                                      {hasActiveDiscount ? (
                                        <>
                                          <div className="chatbot-artist-price-top">
                                            <span className="chatbot-artist-price-original">
                                              ₹{originalPriceNum.toLocaleString("en-IN")}
                                            </span>
                                            {pctLabel && (
                                              <span className="chatbot-discount-badge">
                                                {pctLabel}
                                              </span>
                                            )}
                                          </div>
                                          <div className="chatbot-artist-price chatbot-artist-price-final">
                                            ₹{discountedPriceNum.toLocaleString("en-IN")}
                                          </div>
                                        </>
                                      ) : (
                                        <div className="chatbot-artist-price">
                                          ₹{originalPriceNum.toLocaleString("en-IN")}
                                        </div>
                                      )}
                                    </div>
                                  )}
                                </div>
                                {navigate && (
                                  <div className="chatbot-artist-card-actions">
                                    <button
                                      type="button"
                                      className="chatbot-artist-link-btn"
                                      onClick={() => {
                                        handleInternalNavigate(`/artists/${artist.artist_id}`);
                                      }}
                                    >
                                      View Profile →
                                    </button>
                                    {uiRole === "customer" && (
                                      <button
                                        type="button"
                                        className="chatbot-artist-link-btn chatbot-artist-link-btn--primary"
                                        onClick={() => {
                                          handleInternalNavigate(`/book-artist/${artist.artist_id}`);
                                        }}
                                      >
                                        Book Now
                                      </button>
                                    )}
                                  </div>
                                )}
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  );
                })}

                {!sending && followupSuggestions.length > 0 && (
                  <div className="chatbot-followups">
                    {followupSuggestions.map((item) => (
                      <button
                        type="button"
                        key={item}
                        className="chatbot-followup-chip"
                        onClick={() => sendMessageText(item)}
                      >
                        {item}
                      </button>
                    ))}
                  </div>
                )}

                {sending && (
                  <div
                    className="chat-message assistant chatbot-typing"
                    aria-live="polite"
                  >
                    <span>Thinking</span>
                    <span className="chatbot-dots">
                      <i />
                      <i />
                      <i />
                    </span>
                  </div>
                )}
              </>
            )}

            <div ref={messagesEndRef} />
          </div>

          {error && (
            <div className="chatbot-error" role="alert">
              <span>{error}</span>
              <button
                type="button"
                className="chatbot-error-dismiss"
                onClick={() => setError("")}
                aria-label="Dismiss error"
              >
                ×
              </button>
            </div>
          )}

          {isAuthenticated && (
            <form className="chatbot-input-form" onSubmit={handleFormSubmit}>
              <input
                ref={inputRef}
                type="text"
                className="chatbot-input"
                placeholder="Ask a TalentHire question..."
                value={inputValue}
                onChange={(e) => setInputValue(e.target.value)}
                maxLength={1000}
                disabled={sending || resetting}
                aria-label="Chat message"
              />
              <button
                type="submit"
                className="chatbot-send-btn"
                disabled={!inputValue.trim() || sending || resetting}
                aria-label="Send message"
              >
                <svg
                  width="18"
                  height="18"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2.2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <line x1="22" y1="2" x2="11" y2="13" />
                  <polygon points="22 2 15 22 11 13 2 9 22 2" />
                </svg>
              </button>
            </form>
          )}
        </section>
      )}

      <button
        type="button"
        className={`chatbot-toggle festive-toggle ${isOpen ? "open" : ""}`}
        onClick={() => setIsOpen((previous) => !previous)}
        aria-label={isOpen ? "Close Support" : "TalentHire AI Assistant"}
        title={isOpen ? "Close Support" : "TalentHire AI Assistant"}
      >
        {isOpen ? (
          <svg
            className="chatbot-toggle-icon"
            width="22"
            height="22"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <line x1="18" y1="6" x2="6" y2="18" />
            <line x1="6" y1="6" x2="18" y2="18" />
          </svg>
        ) : (
          <Bot size={26} strokeWidth={2.1} className="chatbot-toggle-icon" aria-hidden="true" />
        )}
      </button>
    </div>
  );
}

export default Chatbot;
