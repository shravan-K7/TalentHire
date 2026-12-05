import { useState, useEffect, useRef } from "react";
import {
  Mail,
  Phone,
  MapPin,
  Clock,
  Send,
  CheckCircle2,
  AlertCircle,
  ChevronDown,
  Bot,
  ExternalLink,
  MessageSquare,
} from "lucide-react";
import Navbar from "../components/common/Navbar";
import Footer from "../components/common/Footer";
import useScrollReveal from "../hooks/useScrollReveal";
import { getCsrfToken } from "../services/authService";
import "../css/ContactUs.css";

const CONTACT_CATEGORIES = [
  { value: "general_enquiry", label: "General Enquiry" },
  { value: "booking_issue", label: "Booking Issue" },
  { value: "payment_refund_issue", label: "Payment & Refund Issue" },
  { value: "artist_account_verification", label: "Artist Account & Verification" },
  { value: "collaboration_team_booking", label: "Collaboration & Team Booking" },
  { value: "technical_issue", label: "Technical Issue" },
  { value: "report_problem", label: "Report a Problem" },
  { value: "feedback_suggestions", label: "Feedback & Suggestions" },
  { value: "other", label: "Other" },
];

const CONTACT_FAQS = [
  {
    q: "How do I register as a customer or performing artist?",
    a: "Click Register in the top navigation, choose Customer or Performing Artist, and complete your account details. Artists can then set up their profile, portfolio, and service districts.",
  },
  {
    q: "How does artist discovery and service coverage work?",
    a: "On Explore Artists, you can filter performers by category, state, exact service district, and budget. Only artists who explicitly selected your district in their service coverage appear for that location.",
  },
  {
    q: "How do individual bookings work?",
    a: "Open an artist's profile, select an available date and event details, and submit a booking request. Once the artist accepts, a 24-hour Razorpay payment window locks your event date.",
  },
  {
    q: "How do collaboration team bookings work?",
    a: "Collaboration teams share a strict intersection of their members' service districts. After you book a team package, the team owner reviews first, participating members confirm within 48 hours, and you then have 24 hours to pay.",
  },
  {
    q: "What are the payment and refund rules?",
    a: "Payments are processed securely through Razorpay with an 8% platform commission. Customer cancellations receive 100% (>7 days before event), 50% (3–7 days), or 0% (<3 days), and 100% if cancelled by the artist or admin.",
  },
  {
    q: "How does artist verification work?",
    a: "Administrators review submitted artist profiles and portfolios before marking them verified. Artists can track verification status and any review notes directly in their Artist Dashboard.",
  },
];

export default function ContactUs({ user, onLogout, navigate }) {
  const revealRoot = useRef(null);
  useScrollReveal(revealRoot);

  const [contactInfo, setContactInfo] = useState(null);
  const [formData, setFormData] = useState({
    full_name: "",
    email: "",
    category: "general_enquiry",
    message: "",
    website: "",
  });
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [submissionResult, setSubmissionResult] = useState(null);
  const [openFaqIdx, setOpenFaqIdx] = useState(0);
  const [mySubmissions, setMySubmissions] = useState([]);

  useEffect(() => {
    if (user) {
      const fullName =
        user.artist_profile?.stage_name ||
        [user.first_name, user.last_name].filter(Boolean).join(" ") ||
        user.username ||
        "";
      setFormData((prev) => ({
        ...prev,
        full_name: prev.full_name || fullName,
        email: prev.email || user.email || "",
      }));
    }
  }, [user]);

  useEffect(() => {
    let ignore = false;
    fetch("/api/contact/info/")
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!ignore && data) setContactInfo(data);
      })
      .catch(() => {});
    return () => {
      ignore = true;
    };
  }, []);

  useEffect(() => {
    if (!user) {
      setMySubmissions([]);
      return;
    }
    let ignore = false;
    fetch("/api/contact/my-submissions/", { credentials: "include" })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!ignore && Array.isArray(data?.submissions)) {
          setMySubmissions(data.submissions);
        }
      })
      .catch(() => {});
    return () => {
      ignore = true;
    };
  }, [user, submissionResult]);

  function validateForm() {
    const name = formData.full_name.trim();
    const email = formData.email.trim();
    const msg = formData.message.trim();
    if (name.length < 2 || name.length > 150) {
      return "Please enter your full name (2–150 characters).";
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      return "Please enter a valid email address.";
    }
    if (!formData.category) {
      return "Please select an enquiry category.";
    }
    if (msg.length < 10 || msg.length > 4000) {
      return "Please enter a message between 10 and 4000 characters.";
    }
    return "";
  }

  async function handleSubmit(e) {
    e.preventDefault();
    if (submitting) return;

    const validationError = validateForm();
    if (validationError) {
      setErrorMsg(validationError);
      return;
    }

    setSubmitting(true);
    setErrorMsg("");
    try {
      const csrfToken = await getCsrfToken();
      const res = await fetch("/api/contact/submit/", {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify({
          full_name: formData.full_name.trim(),
          email: formData.email.trim(),
          category: formData.category,
          message: formData.message.trim(),
          website: formData.website,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || "Unable to submit your enquiry.");
      }
      setSubmissionResult(data.submission);
      setFormData((prev) => ({
        ...prev,
        message: "",
      }));
    } catch (err) {
      setErrorMsg(err.message || "Something went wrong. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  function handleOpenChatbot() {
    window.dispatchEvent(new CustomEvent("talenthire:open-chatbot"));
  }

  return (
    <div ref={revealRoot} className="contact-page">
      <Navbar user={user} onLogout={onLogout} currentPath="/contact" navigate={navigate} />

      <main className="contact-main">
        {/* Hero Section */}
        <section className="contact-hero">
          <div className="contact-container">
            <span className="contact-eyebrow">TalentHire Support</span>
            <h1 className="contact-hero-title">Let&apos;s Talk!</h1>
            <p className="contact-hero-subtitle">How can we help you?</p>
            <p className="contact-hero-desc">
              Have a question about booking performers, collaboration teams, payments, or your artist profile?
              Reach out to our team and we&apos;ll respond with care.
            </p>
          </div>
        </section>

        {/* Main Grid: Contact Info + Form */}
        <section className="contact-section">
          <div className="contact-container contact-grid">
            {/* Left Column: Contact Info + AI Assistant Card */}
            <aside className="contact-sidebar" data-reveal>
              <div className="contact-card">
                <h2 className="contact-card-title">Contact Information</h2>
                <p className="contact-card-sub">
                  Verified TalentHire support channels and operating hours.
                </p>

                <div className="contact-info-list">
                  {contactInfo?.support_email && (
                    <div className="contact-info-item">
                      <span className="contact-info-icon" aria-hidden="true">
                        <Mail size={18} />
                      </span>
                      <div>
                        <span className="contact-info-label">Official Support Email</span>
                        <a
                          href={`mailto:${contactInfo.support_email}`}
                          className="contact-info-value contact-info-link"
                        >
                          {contactInfo.support_email}
                        </a>
                      </div>
                    </div>
                  )}

                  {contactInfo?.support_phone && (
                    <div className="contact-info-item">
                      <span className="contact-info-icon" aria-hidden="true">
                        <Phone size={18} />
                      </span>
                      <div>
                        <span className="contact-info-label">Support Phone</span>
                        <span className="contact-info-value">{contactInfo.support_phone}</span>
                      </div>
                    </div>
                  )}

                  {contactInfo?.location && (
                    <div className="contact-info-item">
                      <span className="contact-info-icon" aria-hidden="true">
                        <MapPin size={18} />
                      </span>
                      <div>
                        <span className="contact-info-label">Location</span>
                        <span className="contact-info-value">{contactInfo.location}</span>
                      </div>
                    </div>
                  )}

                  {contactInfo?.support_hours && (
                    <div className="contact-info-item">
                      <span className="contact-info-icon" aria-hidden="true">
                        <Clock size={18} />
                      </span>
                      <div>
                        <span className="contact-info-label">Support Hours</span>
                        <span className="contact-info-value">{contactInfo.support_hours}</span>
                      </div>
                    </div>
                  )}
                </div>

                {Array.isArray(contactInfo?.social_links) && contactInfo.social_links.length > 0 && (
                  <div className="contact-social-block">
                    <span className="contact-info-label">Follow TalentHire</span>
                    <div className="contact-social-links">
                      {contactInfo.social_links.map((s) => (
                        <a
                          key={s.name}
                          href={s.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="contact-social-pill"
                        >
                          <span>{s.name}</span>
                          <ExternalLink size={12} aria-hidden="true" />
                        </a>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {/* AI Assistant Quick Help Card */}
              <div className="contact-card contact-ai-card">
                <div className="contact-ai-header">
                  <span className="contact-ai-icon" aria-hidden="true">
                    <Bot size={22} />
                  </span>
                  <div>
                    <h3 className="contact-ai-title">Need immediate answers?</h3>
                    <p className="contact-ai-sub">
                      Chat with the TalentHire AI Assistant for instant help with artists, bookings, and policies.
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  className="contact-ai-btn"
                  onClick={handleOpenChatbot}
                >
                  <MessageSquare size={16} aria-hidden="true" />
                  <span>Open AI Assistant</span>
                </button>
              </div>
            </aside>

            {/* Right Column: Contact Form */}
            <div className="contact-form-wrap" data-reveal>
              <div className="contact-card">
                <h2 className="contact-card-title">Send Us a Message</h2>
                <p className="contact-card-sub">
                  Fill out the form below and you will receive a unique reference number.
                </p>

                {submissionResult && (
                  <div className="contact-alert contact-alert-success" role="status">
                    <CheckCircle2 size={20} className="contact-alert-icon" aria-hidden="true" />
                    <div>
                      <strong>Enquiry Submitted Successfully</strong>
                      <p>
                        Your reference number is{" "}
                        <span className="contact-ref-badge">{submissionResult.reference_number}</span>.
                        An acknowledgement email has been sent to {submissionResult.email}.
                      </p>
                    </div>
                  </div>
                )}

                {errorMsg && (
                  <div className="contact-alert contact-alert-error" role="alert">
                    <AlertCircle size={18} className="contact-alert-icon" aria-hidden="true" />
                    <span>{errorMsg}</span>
                  </div>
                )}

                <form className="contact-form" onSubmit={handleSubmit} noValidate>
                  {/* Honeypot field */}
                  <input
                    type="text"
                    name="website"
                    value={formData.website}
                    onChange={(e) => setFormData({ ...formData, website: e.target.value })}
                    tabIndex={-1}
                    autoComplete="off"
                    className="contact-honeypot"
                    aria-hidden="true"
                  />

                  <div className="contact-form-row">
                    <div className="contact-field">
                      <label htmlFor="contact-full-name" className="contact-label">
                        Full Name *
                      </label>
                      <input
                        id="contact-full-name"
                        type="text"
                        className="contact-input"
                        placeholder="Your full name"
                        value={formData.full_name}
                        onChange={(e) => setFormData({ ...formData, full_name: e.target.value })}
                        maxLength={150}
                        required
                      />
                    </div>

                    <div className="contact-field">
                      <label htmlFor="contact-email" className="contact-label">
                        Email Address *
                      </label>
                      <input
                        id="contact-email"
                        type="email"
                        className="contact-input"
                        placeholder="you@example.com"
                        value={formData.email}
                        onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                        required
                      />
                    </div>
                  </div>

                  <div className="contact-field">
                    <label htmlFor="contact-category" className="contact-label">
                      Subject / Category *
                    </label>
                    <select
                      id="contact-category"
                      className="contact-input"
                      value={formData.category}
                      onChange={(e) => setFormData({ ...formData, category: e.target.value })}
                      required
                    >
                      {CONTACT_CATEGORIES.map((cat) => (
                        <option key={cat.value} value={cat.value}>
                          {cat.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="contact-field">
                    <label htmlFor="contact-message" className="contact-label">
                      Message *
                    </label>
                    <textarea
                      id="contact-message"
                      className="contact-textarea"
                      rows={5}
                      placeholder="Describe your question, booking reference, or feedback..."
                      value={formData.message}
                      onChange={(e) => setFormData({ ...formData, message: e.target.value })}
                      maxLength={4000}
                      required
                    />
                  </div>

                  <button type="submit" className="contact-submit-btn" disabled={submitting}>
                    <Send size={16} aria-hidden="true" />
                    <span>{submitting ? "Sending Enquiry..." : "Send Message"}</span>
                  </button>
                </form>
              </div>

              {/* Authenticated User's Past Submissions */}
              {user && mySubmissions.length > 0 && (
                <div className="contact-card contact-history-card">
                  <h3 className="contact-card-title">Your Recent Enquiries</h3>
                  <div className="contact-history-list">
                    {mySubmissions.map((sub) => (
                      <div key={sub.id} className="contact-history-item">
                        <div className="contact-history-top">
                          <span className="contact-ref-badge">{sub.reference_number}</span>
                          <span className={`contact-status-pill status-${sub.status}`}>
                            {sub.status_display}
                          </span>
                        </div>
                        <div className="contact-history-meta">
                          {sub.category_display} · {sub.created_at}
                        </div>
                        <p className="contact-history-msg">{sub.message}</p>
                        {sub.admin_response && (
                          <div className="contact-admin-reply">
                            <strong>Support Reply:</strong> {sub.admin_response}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </section>

        {/* FAQ Section */}
        <section className="contact-faq-section" data-reveal>
          <div className="contact-container">
            <div className="contact-faq-header">
              <h2 className="contact-section-title">Frequently Asked Questions</h2>
              <p className="contact-section-sub">
                Quick answers about registration, artist discovery, bookings, and refunds.
              </p>
            </div>
            <div className="contact-faq-list">
              {CONTACT_FAQS.map((item, idx) => {
                const isOpen = openFaqIdx === idx;
                return (
                  <div key={item.q} className={`contact-faq-item ${isOpen ? "open" : ""}`}>
                    <button
                      type="button"
                      className="contact-faq-question"
                      onClick={() => setOpenFaqIdx(isOpen ? -1 : idx)}
                      aria-expanded={isOpen}
                    >
                      <span>{item.q}</span>
                      <ChevronDown size={18} className="contact-faq-chevron" aria-hidden="true" />
                    </button>
                    {isOpen && <p className="contact-faq-answer">{item.a}</p>}
                  </div>
                );
              })}
            </div>
          </div>
        </section>
      </main>

      <Footer navigate={navigate} />
    </div>
  );
}
