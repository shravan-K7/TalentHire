import {
  Bot,
  X,
  Search,
  CalendarCheck,
  Users,
  ShieldCheck,
  MapPin,
  TrendingUp,
  ArrowRight,
  LayoutDashboard,
} from "lucide-react";

const ROLE_INTRO_CONTENT = {
  customer: {
    heading: "Welcome to TalentHire!",
    successText: "Your customer account is ready. Meet your TalentHire AI Assistant.",
    description:
      "I can help you discover verified artists, check service coverage, and manage your bookings in seconds.",
    capabilities: [
      {
        icon: Search,
        text: "Find artists by category, budget, and exact service district or state.",
      },
      {
        icon: CalendarCheck,
        text: "Check live availability and track your individual or team bookings.",
      },
      {
        icon: Users,
        text: "Discover collaboration teams covering your event location.",
      },
      {
        icon: ShieldCheck,
        text: "Get clear answers on Razorpay payments, cancellations, and refunds.",
      },
    ],
  },
  artist: {
    heading: "Welcome to TalentHire!",
    successText: "Your artist account is ready. Meet your TalentHire AI Assistant.",
    description:
      "I can help you navigate your profile, service coverage, collaboration invitations, and incoming bookings.",
    capabilities: [
      {
        icon: MapPin,
        text: "Review your profile verification status and covered states and districts.",
      },
      {
        icon: Users,
        text: "Find eligible collaboration partners who share your exact service districts.",
      },
      {
        icon: CalendarCheck,
        text: "Track incoming individual and team booking requests and confirmations.",
      },
      {
        icon: TrendingUp,
        text: "Check completed earnings, pending payouts, and blocked dates.",
      },
    ],
  },
};

export default function ChatbotIntroModal({
  isOpen,
  role = "customer",
  onStartChatting,
  onExploreDashboard,
  onClose,
}) {
  if (!isOpen) return null;

  const content = ROLE_INTRO_CONTENT[role === "artist" ? "artist" : "customer"];

  return (
    <div
      className="chatbot-intro-overlay"
      role="dialog"
      aria-modal="true"
      aria-labelledby="chatbot-intro-title"
      onClick={onClose}
    >
      <div className="chatbot-intro-modal" onClick={(e) => e.stopPropagation()}>
        <button
          type="button"
          className="chatbot-intro-close"
          onClick={onClose}
          aria-label="Close welcome modal"
        >
          <X size={18} />
        </button>

        <div className="chatbot-intro-header">
          <div className="chatbot-intro-bot-badge" aria-hidden="true">
            <Bot size={26} color="#FF5722" />
          </div>
          <span className="chatbot-intro-pill">
            {role === "artist" ? "Artist Account Created" : "Customer Account Created"}
          </span>
          <h2 id="chatbot-intro-title" className="chatbot-intro-title">
            {content.heading}
          </h2>
          <p className="chatbot-intro-subtitle">{content.successText}</p>
        </div>

        <div className="chatbot-intro-body">
          <p className="chatbot-intro-desc">{content.description}</p>
          <ul className="chatbot-intro-list">
            {content.capabilities.map((cap, idx) => {
              const Icon = cap.icon;
              return (
                <li key={idx} className="chatbot-intro-item">
                  <span className="chatbot-intro-item-icon" aria-hidden="true">
                    <Icon size={16} />
                  </span>
                  <span>{cap.text}</span>
                </li>
              );
            })}
          </ul>
        </div>

        <div className="chatbot-intro-actions">
          <button
            type="button"
            className="chatbot-intro-btn-primary"
            onClick={onStartChatting}
          >
            <span>Start Chatting</span>
            <ArrowRight size={16} aria-hidden="true" />
          </button>
          <button
            type="button"
            className="chatbot-intro-btn-secondary"
            onClick={onExploreDashboard}
          >
            <LayoutDashboard size={16} aria-hidden="true" />
            <span>Explore Dashboard</span>
          </button>
        </div>
      </div>
    </div>
  );
}
