import { useState, useMemo } from "react";
import {
  Users,
  MapPin,
  Clock,
  CheckCircle2,
  X,
  CreditCard,
  ExternalLink,
  ChevronLeft,
  Phone,
  Mail,
  MessageCircle,
  ShieldCheck,
  Info,
  RotateCcw,
  AlertTriangle,
} from "lucide-react";
import PaymentCountdown from "./PaymentCountdown";
import {
  fetchCustomerTeamBookingCancelPreview,
  retryTeamBookingRefund,
} from "../../services/authService";
import "./CustomerBookingDetail.css";

export default function CustomerTeamBookingDetail({
  booking,
  onBack,
  onPayNow,
  onCancelBooking,
  navigate,
  paymentLoadingId,
  onRefresh,
}) {
  const [cancelModalOpen, setCancelModalOpen] = useState(false);
  const [cancelReason, setCancelReason] = useState("");
  const [cancelSubmitting, setCancelSubmitting] = useState(false);
  const [cancelError, setCancelError] = useState("");
  const [cancelPreview, setCancelPreview] = useState(null);
  const [cancelPreviewLoading, setCancelPreviewLoading] = useState(false);
  const [retryLoading, setRetryLoading] = useState(false);
  const [retryMsg, setRetryMsg] = useState("");

  // Participating artists list resolution (hook called unconditionally at top)
  const participatingMembers = useMemo(() => {
    if (!booking) return [];
    const confMap = new Map();
    (booking.member_confirmations || []).forEach((c) => {
      confMap.set(c.artist_id, c);
    });

    const membersList =
      booking.participating_members && booking.participating_members.length > 0
        ? booking.participating_members
        : (booking.member_confirmations || []).map((c) => ({
            id: c.artist_id,
            stage_name: c.stage_name,
            category: c.category_name,
            profile_image: c.profile_image,
          }));

    const bookingStatus = booking.status || "pending_owner_review";

    return membersList.map((m) => {
      const conf = confMap.get(m.id);
      const isOwnerReview = bookingStatus === "pending_owner_review" || !conf;

      let badge = {
        label: "Awaiting Owner Approval",
        color: "#f59e0b",
        bg: "rgba(245, 158, 11, 0.15)",
        icon: Clock,
      };

      if (!isOwnerReview && conf) {
        if (conf.status === "accepted") {
          badge = {
            label: "Confirmed",
            color: "#4ade80",
            bg: "rgba(34, 197, 94, 0.15)",
            icon: CheckCircle2,
          };
        } else if (conf.status === "declined") {
          badge = {
            label: "Declined",
            color: "#f87171",
            bg: "rgba(239, 68, 68, 0.15)",
            icon: X,
          };
        } else {
          badge = {
            label: "Pending Confirmation",
            color: "#60a5fa",
            bg: "rgba(59, 130, 246, 0.15)",
            icon: Clock,
          };
        }
      }

      return {
        ...m,
        isOwner: m.id === booking.team?.owner?.id,
        confirmation: conf,
        badge,
      };
    });
  }, [booking]);

  if (!booking) {
    return (
      <div className="th-booking-empty-detail">
        <h3 className="th-empty-title">Team Booking Not Found</h3>
        <p className="th-empty-desc">
          The requested collaboration team booking could not be located.
        </p>
        <button type="button" className="th-btn-find-artists" onClick={onBack}>
          Back to My Bookings
        </button>
      </div>
    );
  }

  const team = booking.team || {};
  const pkg = booking.package || {};
  const event = booking.event || {};
  const payment = booking.payment || null;
  const status = booking.status || "pending_owner_review";

  // Status badge meta
  const statusMeta = {
    pending_owner_review: {
      label: "Pending Owner Review",
      color: "#f59e0b",
      bg: "rgba(245, 158, 11, 0.15)",
      step: 1,
    },
    pending_member_confirmations: {
      label: "Awaiting Member Confirmations",
      color: "#3b82f6",
      bg: "rgba(59, 130, 246, 0.15)",
      step: 2,
    },
    awaiting_payment: {
      label: "Awaiting Payment",
      color: "#8b5cf6",
      bg: "rgba(139, 92, 246, 0.15)",
      step: 3,
    },
    confirmed: {
      label: "Confirmed",
      color: "#10b981",
      bg: "rgba(16, 185, 129, 0.15)",
      step: 4,
    },
    completed: {
      label: "Completed",
      color: "#06b6d4",
      bg: "rgba(6, 182, 212, 0.15)",
      step: 4,
    },
    rejected: {
      label: "Declined",
      color: "#ef4444",
      bg: "rgba(239, 68, 68, 0.15)",
      step: -1,
    },
    cancelled: {
      label: "Cancelled",
      color: "#6b7280",
      bg: "rgba(107, 114, 128, 0.15)",
      step: -1,
    },
    expired: {
      label: "Expired",
      color: "#6b7280",
      bg: "rgba(107, 114, 128, 0.15)",
      step: -1,
    },
  }[status] || {
    label: status.replace(/_/g, " ").toUpperCase(),
    color: "#aaa",
    bg: "rgba(255, 255, 255, 0.1)",
    step: 1,
  };

  // Progress tracker steps
  const progressSteps = [
    { key: "requested", label: "Requested", state: "completed" },
    {
      key: "review",
      label: "Team Review",
      state:
        status === "pending_owner_review" || status === "pending_member_confirmations"
          ? "current"
          : statusMeta.step >= 3
            ? "completed"
            : statusMeta.step === -1
              ? "cancelled"
              : "upcoming",
    },
    {
      key: "payment",
      label: "Payment",
      state:
        status === "awaiting_payment"
          ? "current"
          : statusMeta.step >= 4
            ? "completed"
            : statusMeta.step === -1
              ? "cancelled"
              : "upcoming",
    },
    {
      key: "confirmed",
      label: "Confirmed",
      state:
        status === "confirmed" || status === "completed"
          ? "completed"
          : statusMeta.step === -1
            ? "cancelled"
            : "upcoming",
    },
  ];

  // Open cancellation modal & fetch policy preview for confirmed bookings
  async function handleOpenCancelModal() {
    setCancelError("");
    setCancelModalOpen(true);
    if (status === "confirmed") {
      setCancelPreviewLoading(true);
      try {
        const preview = await fetchCustomerTeamBookingCancelPreview(booking.id);
        setCancelPreview(preview);
      } catch (err) {
        setCancelPreview(null);
        setCancelError(err.message || "Could not load cancellation policy preview.");
      } finally {
        setCancelPreviewLoading(false);
      }
    } else {
      setCancelPreview(null);
    }
  }

  // Handle Cancellation submission
  async function handleConfirmCancel() {
    if (status === "confirmed" && !cancelReason.trim()) {
      setCancelError("Please provide a reason for requesting cancellation.");
      return;
    }
    setCancelSubmitting(true);
    setCancelError("");
    try {
      if (onCancelBooking) {
        await onCancelBooking(booking.id, cancelReason.trim());
      }
      setCancelModalOpen(false);
      setCancelReason("");
      if (onRefresh) onRefresh();
    } catch (err) {
      setCancelError(err.message || "Failed to cancel team booking.");
    } finally {
      setCancelSubmitting(false);
    }
  }

  async function handleRetryRefund() {
    setRetryLoading(true);
    setRetryMsg("");
    try {
      const res = await retryTeamBookingRefund(booking.id);
      setRetryMsg(res.message || "Refund retry processed.");
      if (onRefresh) onRefresh();
    } catch (err) {
      setRetryMsg(err.message || "Failed to retry refund.");
    } finally {
      setRetryLoading(false);
    }
  }

  const canCancel =
    booking.permissions?.can_cancel ??
    (status === "pending_owner_review" ||
      status === "pending_member_confirmations" ||
      status === "awaiting_payment");

  const canRequestCancel = Boolean(booking.permissions?.can_request_cancel);
  const canRetryRefund = Boolean(booking.permissions?.can_retry_refund);
  const cancellation = booking.cancellation || null;

  const canPay =
    (booking.permissions?.can_pay ?? (status === "awaiting_payment")) &&
    !booking.is_expired;

  return (
    <div className="th-booking-detail-root" style={{ width: "100%", padding: "0 0 40px" }}>
      {/* 1. Header / Breadcrumb */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "14px", marginBottom: "20px" }}>
        <div>
          <button
            type="button"
            onClick={onBack}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "6px",
              background: "transparent",
              border: "none",
              color: "#aaa",
              fontSize: "0.88rem",
              cursor: "pointer",
              padding: "4px 0",
              marginBottom: "8px",
            }}
          >
            <ChevronLeft size={16} />
            <span>Back to My Bookings</span>
          </button>
          <div style={{ display: "flex", alignItems: "center", gap: "12px", flexWrap: "wrap" }}>
            <h1 style={{ margin: 0, fontSize: "1.65rem", fontWeight: 700, color: "#fff" }}>
              Team Booking #{booking.id}
            </h1>
            <span
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "5px",
                padding: "3px 10px",
                borderRadius: "14px",
                fontSize: "0.76rem",
                fontWeight: 700,
                color: "#FF5722",
                background: "rgba(255, 87, 34, 0.12)",
                border: "1px solid rgba(255, 87, 34, 0.35)",
              }}
            >
              <Users size={12} /> Team Booking
            </span>
            <span
              style={{
                display: "inline-block",
                padding: "4px 12px",
                borderRadius: "14px",
                fontSize: "0.8rem",
                fontWeight: 700,
                color: statusMeta.color,
                background: statusMeta.bg,
              }}
            >
              {statusMeta.label}
            </span>
          </div>
        </div>

        {/* Header Action Buttons */}
        <div style={{ display: "flex", gap: "10px" }}>
          {canPay && (
            <button
              type="button"
              className="th-btn-act primary pay"
              style={{ padding: "9px 20px", fontSize: "0.9rem" }}
              disabled={paymentLoadingId === `team-${booking.id}`}
              onClick={() => onPayNow && onPayNow(booking)}
            >
              <CreditCard size={16} />
              <span>{paymentLoadingId === `team-${booking.id}` ? "Processing..." : "Pay Now"}</span>
            </button>
          )}
          {canCancel && (
            <button
              type="button"
              className="th-btn-act danger"
              style={{ padding: "9px 18px", fontSize: "0.88rem" }}
              onClick={() => setCancelModalOpen(true)}
            >
              <X size={15} />
              <span>Cancel Booking</span>
            </button>
          )}
        </div>
      </div>

      {/* 2. Main Two-Column Layout */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "minmax(0, 1fr) 360px",
          gap: "24px",
          alignItems: "start",
        }}
        className="th-team-detail-grid"
      >
        {/* LEFT COLUMN: Team, Package, Event, Members */}
        <div style={{ display: "flex", flexDirection: "column", gap: "20px" }}>
          {/* A. Team & Package Info Card */}
          <div
            style={{
              background: "#181818",
              border: "1px solid #282828",
              borderRadius: "12px",
              padding: "22px",
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: "16px", marginBottom: "18px" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "14px" }}>
                {team.profile_image ? (
                  <img
                    src={team.profile_image}
                    alt={team.name}
                    style={{ width: "54px", height: "54px", borderRadius: "10px", objectFit: "cover", border: "1px solid #333" }}
                  />
                ) : (
                  <div
                    style={{
                      width: "54px",
                      height: "54px",
                      borderRadius: "10px",
                      background: "#2a2a2a",
                      color: "#FF5722",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      fontWeight: 800,
                      fontSize: "1.2rem",
                    }}
                  >
                    {(team.name || "T").charAt(0).toUpperCase()}
                  </div>
                )}
                <div>
                  <h3 style={{ margin: 0, fontSize: "1.25rem", color: "#fff", fontWeight: 700 }}>
                    {team.name || "Collaboration Team"}
                  </h3>
                  <div style={{ color: "#aaa", fontSize: "0.85rem", marginTop: "3px" }}>
                    Team Owner: <strong style={{ color: "#eee" }}>{team.owner_name || "Owner"}</strong>
                  </div>
                </div>
              </div>

              {team.id && (
                <button
                  type="button"
                  style={{
                    background: "#222",
                    border: "1px solid #333",
                    borderRadius: "8px",
                    color: "#ddd",
                    padding: "7px 12px",
                    fontSize: "0.82rem",
                    cursor: "pointer",
                    display: "inline-flex",
                    alignItems: "center",
                    gap: "6px",
                  }}
                  onClick={() => {
                    if (navigate) navigate(`/teams/${team.id}`);
                    else window.location.href = `/teams/${team.id}`;
                  }}
                >
                  <span>View Public Profile</span>
                  <ExternalLink size={14} />
                </button>
              )}
            </div>

            {/* Package Snapshot Subcard */}
            <div
              style={{
                background: "#121212",
                border: "1px solid #222",
                borderRadius: "10px",
                padding: "16px",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "8px" }}>
                <div>
                  <span style={{ fontSize: "0.75rem", color: "#888", textTransform: "uppercase", fontWeight: 700 }}>
                    Selected Performance Package
                  </span>
                  <h4 style={{ margin: "2px 0 0", color: "#FF5722", fontSize: "1.1rem", fontWeight: 700 }}>
                    {pkg.name || "Performance Package"}
                  </h4>
                </div>
                <div style={{ textAlign: "right" }}>
                  <div style={{ color: "#fff", fontSize: "1.3rem", fontWeight: 800 }}>
                    ₹{Number(pkg.price || 0).toLocaleString("en-IN")}
                  </div>
                  <div style={{ color: "#888", fontSize: "0.8rem" }}>
                    Duration: {pkg.duration_display || "Standard"}
                  </div>
                </div>
              </div>

              {/* Inclusions */}
              {pkg.included_services && pkg.included_services.length > 0 && (
                <div style={{ marginTop: "12px", borderTop: "1px solid #222", paddingTop: "10px" }}>
                  <div style={{ fontSize: "0.78rem", color: "#aaa", fontWeight: 600, marginBottom: "6px" }}>
                    Package Inclusions:
                  </div>
                  <ul style={{ margin: 0, paddingLeft: "18px", color: "#ccc", fontSize: "0.83rem", lineHeight: 1.6 }}>
                    {pkg.included_services.map((inc, idx) => (
                      <li key={idx}>{inc}</li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Requirements */}
              {pkg.requirements && (
                <div style={{ marginTop: "10px", fontSize: "0.82rem", color: "#999" }}>
                  <strong style={{ color: "#bbb" }}>Technical Requirements:</strong> {pkg.requirements}
                </div>
              )}
            </div>
          </div>

          {/* B. Event Specifications Card */}
          <div
            style={{
              background: "#181818",
              border: "1px solid #282828",
              borderRadius: "12px",
              padding: "22px",
            }}
          >
            <h3 style={{ margin: "0 0 16px", color: "#fff", fontSize: "1.1rem", fontWeight: 700 }}>
              Event Specifications & Location
            </h3>

            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "16px", fontSize: "0.88rem" }}>
              <div>
                <span style={{ color: "#888", display: "block", fontSize: "0.78rem", textTransform: "uppercase" }}>Event Type</span>
                <span style={{ color: "#fff", fontWeight: 600 }}>{event.type || "Event"}</span>
              </div>
              <div>
                <span style={{ color: "#888", display: "block", fontSize: "0.78rem", textTransform: "uppercase" }}>Event Date & Time</span>
                <span style={{ color: "#fff", fontWeight: 600 }}>{event.date_display || (event.date ? new Date(event.date).toLocaleDateString("en-IN") : "TBD")}</span>
              </div>
              <div>
                <span style={{ color: "#888", display: "block", fontSize: "0.78rem", textTransform: "uppercase" }}>Expected Audience</span>
                <span style={{ color: "#fff", fontWeight: 600 }}>{event.expected_audience_size ? `${event.expected_audience_size} guests` : "Not specified"}</span>
              </div>
              <div>
                <span style={{ color: "#888", display: "block", fontSize: "0.78rem", textTransform: "uppercase" }}>Performance Duration</span>
                <span style={{ color: "#fff", fontWeight: 600 }}>{event.performance_duration || pkg.duration_display || "Standard"}</span>
              </div>
            </div>

            <div style={{ marginTop: "16px", borderTop: "1px solid #282828", paddingTop: "14px", fontSize: "0.88rem" }}>
              <div style={{ display: "flex", alignItems: "flex-start", gap: "10px" }}>
                <MapPin size={18} color="#FF5722" style={{ marginTop: "3px", flexShrink: 0 }} />
                <div>
                  <div style={{ color: "#fff", fontWeight: 600 }}>
                    {event.venue_name || event.location || "Venue details"}
                  </div>
                  {event.address && (
                    <div style={{ color: "#aaa", fontSize: "0.83rem", marginTop: "3px" }}>
                      {event.address}
                    </div>
                  )}
                  <div style={{ color: "#888", fontSize: "0.8rem", marginTop: "2px" }}>
                    {[event.city, event.district_name, event.state].filter(Boolean).join(", ")}
                  </div>
                </div>
              </div>
            </div>

            {/* Special Instructions / Message */}
            {(event.customer_message || event.additional_requirements) && (
              <div style={{ marginTop: "16px", background: "#141414", border: "1px solid #242424", borderRadius: "8px", padding: "12px", fontSize: "0.84rem" }}>
                <span style={{ color: "#888", fontWeight: 600, display: "block", marginBottom: "4px" }}>
                  Client Requirements & Notes:
                </span>
                <p style={{ margin: 0, color: "#ccc", fontStyle: "italic" }}>
                  "{event.customer_message || event.additional_requirements}"
                </p>
              </div>
            )}
          </div>

          {/* Contact Information Section */}
          <div
            style={{
              background: "#181818",
              border: "1px solid #282828",
              borderRadius: "12px",
              padding: "22px",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "14px", flexWrap: "wrap", gap: "8px" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                <ShieldCheck size={18} color="#FF5722" />
                <h3 style={{ margin: 0, color: "#fff", fontSize: "1.1rem", fontWeight: 700 }}>
                  Team Owner Contact Information
                </h3>
              </div>
              {booking.contact_sharing_active ? (
                <span
                  style={{
                    fontSize: "0.74rem",
                    fontWeight: 700,
                    color: "#10b981",
                    background: "rgba(16, 185, 129, 0.12)",
                    border: "1px solid rgba(16, 185, 129, 0.3)",
                    padding: "2px 8px",
                    borderRadius: "10px",
                  }}
                >
                  Contact Access Active
                </span>
              ) : (
                <span
                  style={{
                    fontSize: "0.74rem",
                    fontWeight: 600,
                    color: "#9ca3af",
                    background: "#242426",
                    border: "1px solid #333",
                    padding: "2px 8px",
                    borderRadius: "10px",
                  }}
                >
                  Contact Locked
                </span>
              )}
            </div>

            {booking.contact_sharing_active && (booking.owner_contact || booking.team?.owner_contact) ? (
              (() => {
                const ownerContact = booking.owner_contact || booking.team?.owner_contact;
                return (
                  <div>
                    <p style={{ margin: "0 0 14px", color: "#aaa", fontSize: "0.85rem", lineHeight: 1.5 }}>
                      The team owner and all participating artists have accepted this booking. You can connect directly with the team owner{" "}
                      <strong style={{ color: "#fff" }}>{ownerContact.name || booking.team?.owner_name || "the team owner"}</strong>{" "}
                      to coordinate event logistics.
                    </p>

                    <div
                      style={{
                        display: "grid",
                        gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
                        gap: "12px",
                      }}
                    >
                      {/* Phone link */}
                      {ownerContact.phone ? (
                        <a
                          href={`tel:${ownerContact.phone}`}
                          style={{
                            display: "flex",
                            alignItems: "center",
                            gap: "10px",
                            background: "#121212",
                            border: "1px solid #282828",
                            borderRadius: "10px",
                            padding: "12px 14px",
                            color: "#fff",
                            textDecoration: "none",
                            transition: "border-color 0.2s, background 0.2s",
                          }}
                          onMouseEnter={(e) => {
                            e.currentTarget.style.borderColor = "#FF5722";
                            e.currentTarget.style.background = "#1a1a1a";
                          }}
                          onMouseLeave={(e) => {
                            e.currentTarget.style.borderColor = "#282828";
                            e.currentTarget.style.background = "#121212";
                          }}
                        >
                          <div
                            style={{
                              width: "36px",
                              height: "36px",
                              borderRadius: "8px",
                              background: "rgba(255, 87, 34, 0.12)",
                              display: "flex",
                              alignItems: "center",
                              justifyContent: "center",
                              color: "#FF5722",
                              flexShrink: 0,
                            }}
                          >
                            <Phone size={18} />
                          </div>
                          <div>
                            <span style={{ fontSize: "0.72rem", color: "#888", display: "block", textTransform: "uppercase" }}>
                              Team Owner Phone
                            </span>
                            <span style={{ fontSize: "0.92rem", fontWeight: 600, color: "#fff" }}>
                              {ownerContact.phone}
                            </span>
                          </div>
                        </a>
                      ) : null}

                      {/* WhatsApp link */}
                      {ownerContact.whatsapp_url ? (
                        <a
                          href={ownerContact.whatsapp_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          style={{
                            display: "flex",
                            alignItems: "center",
                            gap: "10px",
                            background: "#121212",
                            border: "1px solid #282828",
                            borderRadius: "10px",
                            padding: "12px 14px",
                            color: "#fff",
                            textDecoration: "none",
                            transition: "border-color 0.2s, background 0.2s",
                          }}
                          onMouseEnter={(e) => {
                            e.currentTarget.style.borderColor = "#25D366";
                            e.currentTarget.style.background = "#1a1a1a";
                          }}
                          onMouseLeave={(e) => {
                            e.currentTarget.style.borderColor = "#282828";
                            e.currentTarget.style.background = "#121212";
                          }}
                        >
                          <div
                            style={{
                              width: "36px",
                              height: "36px",
                              borderRadius: "8px",
                              background: "rgba(37, 211, 102, 0.12)",
                              display: "flex",
                              alignItems: "center",
                              justifyContent: "center",
                              color: "#25D366",
                              flexShrink: 0,
                            }}
                          >
                            <MessageCircle size={18} />
                          </div>
                          <div>
                            <span style={{ fontSize: "0.72rem", color: "#888", display: "block", textTransform: "uppercase" }}>
                              WhatsApp Chat
                            </span>
                            <span style={{ fontSize: "0.92rem", fontWeight: 600, color: "#25D366" }}>
                              {ownerContact.whatsapp_number || ownerContact.phone}
                            </span>
                          </div>
                        </a>
                      ) : null}

                      {/* Email link */}
                      {ownerContact.email ? (
                        <a
                          href={`mailto:${ownerContact.email}?subject=Team%20Booking%20%23TB-${booking.id}%20Coordination`}
                          style={{
                            display: "flex",
                            alignItems: "center",
                            gap: "10px",
                            background: "#121212",
                            border: "1px solid #282828",
                            borderRadius: "10px",
                            padding: "12px 14px",
                            color: "#fff",
                            textDecoration: "none",
                            transition: "border-color 0.2s, background 0.2s",
                          }}
                          onMouseEnter={(e) => {
                            e.currentTarget.style.borderColor = "#60a5fa";
                            e.currentTarget.style.background = "#1a1a1a";
                          }}
                          onMouseLeave={(e) => {
                            e.currentTarget.style.borderColor = "#282828";
                            e.currentTarget.style.background = "#121212";
                          }}
                        >
                          <div
                            style={{
                              width: "36px",
                              height: "36px",
                              borderRadius: "8px",
                              background: "rgba(96, 165, 250, 0.12)",
                              display: "flex",
                              alignItems: "center",
                              justifyContent: "center",
                              color: "#60a5fa",
                              flexShrink: 0,
                            }}
                          >
                            <Mail size={18} />
                          </div>
                          <div>
                            <span style={{ fontSize: "0.72rem", color: "#888", display: "block", textTransform: "uppercase" }}>
                              Email Address
                            </span>
                            <span style={{ fontSize: "0.92rem", fontWeight: 600, color: "#fff", wordBreak: "break-all" }}>
                              {ownerContact.email}
                            </span>
                          </div>
                        </a>
                      ) : null}
                    </div>

                    <div style={{ marginTop: "12px", display: "flex", alignItems: "center", gap: "6px", color: "#777", fontSize: "0.76rem" }}>
                      <Info size={13} />
                      <span>Individual artists coordinate through the team owner. Personal artist contacts are kept private.</span>
                    </div>
                  </div>
                );
              })()
            ) : (
              <div
                style={{
                  background: "#121212",
                  border: "1px dashed #333",
                  borderRadius: "10px",
                  padding: "14px 16px",
                  display: "flex",
                  alignItems: "flex-start",
                  gap: "10px",
                }}
              >
                <Info size={16} color="#888" style={{ marginTop: "2px", flexShrink: 0 }} />
                <div style={{ fontSize: "0.84rem", color: "#aaa", lineHeight: 1.5 }}>
                  {status === "pending_owner_review" ? (
                    <span>
                      The team owner's phone number will become visible after the team owner and all participating artists accept the booking.
                    </span>
                  ) : status === "pending_member_confirmations" ? (
                    <span>
                      Team owner approved. Waiting for all participating artists to accept before contact numbers are shared.
                    </span>
                  ) : status === "rejected" ? (
                    <span style={{ color: "#f87171" }}>
                      This booking was declined. Contact details are not shared for declined bookings.
                    </span>
                  ) : status === "cancelled" ? (
                    <span style={{ color: "#9ca3af" }}>
                      This booking was cancelled. Contact details are no longer accessible.
                    </span>
                  ) : booking.is_expired ? (
                    <span style={{ color: "#f87171" }}>
                      This booking has expired. Contact details are no longer accessible.
                    </span>
                  ) : (
                    <span>
                      The team owner's phone number is visible only after the owner and all participating artists have accepted the booking.
                    </span>
                  )}
                </div>
              </div>
            )}
          </div>

          {/* C. Participating Artists & Real-Time Confirmations Card */}
          <div
            style={{
              background: "#181818",
              border: "1px solid #282828",
              borderRadius: "12px",
              padding: "22px",
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "16px" }}>
              <h3 style={{ margin: 0, color: "#fff", fontSize: "1.1rem", fontWeight: 700 }}>
                Participating Artists ({participatingMembers.length})
              </h3>
              <span style={{ fontSize: "0.82rem", color: status === "pending_owner_review" ? "#f59e0b" : "#aaa" }}>
                {status === "pending_owner_review"
                  ? "Awaiting Owner Approval"
                  : `${booking.confirmations_summary?.accepted || 0} of ${booking.confirmations_summary?.total || participatingMembers.length} confirmed`}
              </span>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
              {participatingMembers.map((m) => {
                const StatusIcon = m.badge.icon;
                return (
                  <div
                    key={m.id}
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      background: "#121212",
                      border: "1px solid #242424",
                      borderRadius: "10px",
                      padding: "12px 16px",
                      flexWrap: "wrap",
                      gap: "10px",
                    }}
                  >
                    <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
                      {m.profile_image ? (
                        <img
                          src={m.profile_image}
                          alt={m.stage_name}
                          style={{ width: "38px", height: "38px", borderRadius: "50%", objectFit: "cover" }}
                        />
                      ) : (
                        <div
                          style={{
                            width: "38px",
                            height: "38px",
                            borderRadius: "50%",
                            background: "#282828",
                            color: "#FF5722",
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "center",
                            fontSize: "0.9rem",
                            fontWeight: 700,
                          }}
                        >
                          {(m.stage_name || "A").charAt(0).toUpperCase()}
                        </div>
                      )}
                      <div>
                        <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                          <span style={{ color: "#fff", fontWeight: 600, fontSize: "0.92rem" }}>
                            {m.stage_name}
                          </span>
                          {m.isOwner && (
                            <span
                              style={{
                                fontSize: "0.68rem",
                                fontWeight: 700,
                                color: "#FF5722",
                                background: "rgba(255, 87, 34, 0.12)",
                                padding: "1px 6px",
                                borderRadius: "8px",
                              }}
                            >
                              Team Owner
                            </span>
                          )}
                        </div>
                        {m.category && (
                          <div style={{ color: "#888", fontSize: "0.78rem", marginTop: "2px" }}>
                            {m.category}
                          </div>
                        )}
                      </div>
                    </div>

                    <span
                      style={{
                        display: "inline-flex",
                        alignItems: "center",
                        gap: "6px",
                        padding: "5px 12px",
                        borderRadius: "14px",
                        fontSize: "0.8rem",
                        fontWeight: 600,
                        color: m.badge.color,
                        background: m.badge.bg,
                      }}
                    >
                      <StatusIcon size={14} />
                      <span>{m.badge.label}</span>
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        {/* RIGHT COLUMN: Progress & Payment Summary */}
        <div style={{ display: "flex", flexDirection: "column", gap: "20px" }}>
          {/* Progress Tracker Card */}
          <div
            style={{
              background: "#181818",
              border: "1px solid #282828",
              borderRadius: "12px",
              padding: "20px",
            }}
          >
            <h3 style={{ margin: "0 0 14px", color: "#fff", fontSize: "1rem", fontWeight: 700 }}>
              Booking Progress
            </h3>

            <div style={{ display: "flex", flexDirection: "column", gap: "14px" }}>
              {progressSteps.map((s, idx) => {
                let dotColor = "#444";
                let textColor = "#777";
                if (s.state === "completed") {
                  dotColor = "#10b981";
                  textColor = "#eee";
                } else if (s.state === "current") {
                  dotColor = "#FF5722";
                  textColor = "#fff";
                } else if (s.state === "cancelled") {
                  dotColor = "#ef4444";
                  textColor = "#f87171";
                }

                return (
                  <div key={idx} style={{ display: "flex", alignItems: "center", gap: "10px" }}>
                    <div
                      style={{
                        width: "12px",
                        height: "12px",
                        borderRadius: "50%",
                        background: dotColor,
                        flexShrink: 0,
                      }}
                    />
                    <div style={{ display: "flex", justifyContent: "space-between", width: "100%", fontSize: "0.85rem" }}>
                      <span style={{ color: textColor, fontWeight: s.state === "current" ? 700 : 500 }}>
                        {s.label}
                      </span>
                      <span style={{ color: "#666", fontSize: "0.78rem" }}>
                        {s.state === "completed" ? "Done" : s.state === "current" ? "Active" : ""}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Payment & Action Card */}
          <div
            style={{
              background: "#181818",
              border: "1px solid #282828",
              borderRadius: "12px",
              padding: "20px",
            }}
          >
            <h3 style={{ margin: "0 0 14px", color: "#fff", fontSize: "1rem", fontWeight: 700 }}>
              Payment & Invoicing
            </h3>

            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: "12px" }}>
              <span style={{ color: "#888", fontSize: "0.85rem" }}>Total Package Amount</span>
              <span style={{ color: "#FF5722", fontSize: "1.35rem", fontWeight: 800 }}>
                ₹{Number(pkg.price || 0).toLocaleString("en-IN")}
              </span>
            </div>

            <div style={{ background: "#121212", border: "1px solid #222", borderRadius: "8px", padding: "12px", fontSize: "0.82rem", color: "#ccc", marginBottom: "16px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "6px" }}>
                <span style={{ color: "#777" }}>Platform Commission:</span>
                <span>Included in package</span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "6px" }}>
                <span style={{ color: "#777" }}>Payment Status:</span>
                <strong style={{ color: payment?.status === "success" || status === "confirmed" ? "#4ade80" : "#f59e0b" }}>
                  {(payment?.status || (status === "confirmed" ? "success" : "unpaid")).toUpperCase()}
                </strong>
              </div>
              {payment?.transaction_id && (
                <div style={{ display: "flex", justifyContent: "space-between", borderTop: "1px solid #222", paddingTop: "6px" }}>
                  <span style={{ color: "#777" }}>Transaction ID:</span>
                  <span style={{ fontFamily: "monospace", color: "#aaa" }}>{payment.transaction_id}</span>
                </div>
              )}
            </div>

            {/* Payment Countdown if awaiting payment */}
            {status === "awaiting_payment" && booking.payment_deadline && (
              <div style={{ marginBottom: "14px" }}>
                <PaymentCountdown
                  deadline={booking.payment_deadline}
                  onExpire={() => onRefresh && onRefresh()}
                />
              </div>
            )}

            {/* Actions */}
            {canPay && (
              <button
                type="button"
                className="th-btn-act primary pay"
                style={{ width: "100%", padding: "11px 0", fontSize: "0.95rem", marginBottom: "10px" }}
                disabled={paymentLoadingId === `team-${booking.id}`}
                onClick={() => onPayNow && onPayNow(booking)}
              >
                <CreditCard size={17} />
                <span>{paymentLoadingId === `team-${booking.id}` ? "Processing Payment..." : "Pay ₹" + Number(pkg.price || 0).toLocaleString("en-IN")}</span>
              </button>
            )}

            {(canCancel || canRequestCancel) && (
              <button
                type="button"
                className="th-btn-act danger"
                style={{ width: "100%", padding: "9px 0", fontSize: "0.85rem" }}
                onClick={handleOpenCancelModal}
              >
                <X size={15} />
                <span>{canRequestCancel ? "Request Cancellation & Refund" : "Cancel Team Booking"}</span>
              </button>
            )}
          </div>

          {/* Cancellation & Refund Status Card */}
          {cancellation && (
            <div
              style={{
                background: "#181818",
                border: "1px solid #282828",
                borderRadius: "12px",
                padding: "20px",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "12px" }}>
                <h3 style={{ margin: 0, color: "#fff", fontSize: "1rem", fontWeight: 700 }}>
                  Cancellation & Refund
                </h3>
                <span
                  style={{
                    fontSize: "0.74rem",
                    fontWeight: 700,
                    padding: "3px 9px",
                    borderRadius: "10px",
                    color:
                      cancellation.status === "approved"
                        ? "#10b981"
                        : cancellation.status === "rejected"
                          ? "#ef4444"
                          : "#f59e0b",
                    background:
                      cancellation.status === "approved"
                        ? "rgba(16, 185, 129, 0.14)"
                        : cancellation.status === "rejected"
                          ? "rgba(239, 68, 68, 0.14)"
                          : "rgba(245, 158, 11, 0.14)",
                  }}
                >
                  {cancellation.status_display || cancellation.status}
                </span>
              </div>

              <div style={{ background: "#121212", border: "1px solid #222", borderRadius: "8px", padding: "12px", fontSize: "0.82rem", color: "#ccc", display: "flex", flexDirection: "column", gap: "6px" }}>
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <span style={{ color: "#777" }}>Policy Applied:</span>
                  <span style={{ color: "#e5e5e5", textAlign: "right" }}>{cancellation.policy_applied}</span>
                </div>
                {Number(cancellation.paid_amount) > 0 && (
                  <div style={{ display: "flex", justifyContent: "space-between" }}>
                    <span style={{ color: "#777" }}>Refund Amount ({cancellation.refund_percentage}%):</span>
                    <strong style={{ color: "#FF5722" }}>₹{Number(cancellation.refund_amount).toLocaleString("en-IN")}</strong>
                  </div>
                )}
                {cancellation.reason && (
                  <div style={{ borderTop: "1px solid #222", paddingTop: "6px", color: "#aaa" }}>
                    <strong style={{ color: "#888" }}>Reason:</strong> {cancellation.reason}
                  </div>
                )}
                {cancellation.decision_note && (
                  <div style={{ color: "#aaa" }}>
                    <strong style={{ color: "#888" }}>Review Note:</strong> {cancellation.decision_note}
                  </div>
                )}
                {cancellation.refund && (
                  <div style={{ borderTop: "1px solid #222", paddingTop: "6px", display: "flex", flexDirection: "column", gap: "4px" }}>
                    <div style={{ display: "flex", justifyContent: "space-between" }}>
                      <span style={{ color: "#777" }}>Gateway Refund Status:</span>
                      <strong
                        style={{
                          color:
                            cancellation.refund.status === "processed"
                              ? "#4ade80"
                              : cancellation.refund.status === "failed"
                                ? "#f87171"
                                : "#f59e0b",
                        }}
                      >
                        {cancellation.refund.status.toUpperCase()}
                      </strong>
                    </div>
                    {cancellation.refund.razorpay_refund_id && (
                      <div style={{ display: "flex", justifyContent: "space-between" }}>
                        <span style={{ color: "#777" }}>Razorpay Refund ID:</span>
                        <code style={{ color: "#aaa" }}>{cancellation.refund.razorpay_refund_id}</code>
                      </div>
                    )}
                    {cancellation.refund.failure_reason && (
                      <div style={{ color: "#f87171", fontSize: "0.78rem" }}>
                        Error: {cancellation.refund.failure_reason}
                      </div>
                    )}
                  </div>
                )}
              </div>

              {canRetryRefund && (
                <button
                  type="button"
                  className="th-btn-act primary"
                  style={{ width: "100%", padding: "9px 0", fontSize: "0.84rem", marginTop: "12px" }}
                  disabled={retryLoading}
                  onClick={handleRetryRefund}
                >
                  <RotateCcw size={14} />
                  <span>{retryLoading ? "Retrying Refund..." : "Retry Failed Refund"}</span>
                </button>
              )}
              {retryMsg && (
                <div style={{ marginTop: "8px", fontSize: "0.8rem", color: "#ccc" }}>{retryMsg}</div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Cancellation Confirmation Modal */}
      {cancelModalOpen && (
        <div
          style={{
            position: "fixed",
            inset: 0,
            background: "rgba(0,0,0,0.85)",
            backdropFilter: "blur(6px)",
            zIndex: 9999,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            padding: "20px",
          }}
        >
          <div
            style={{
              background: "#181818",
              border: "1px solid #2e2e2e",
              borderRadius: "14px",
              width: "100%",
              maxWidth: "480px",
              padding: "24px",
            }}
          >
            <h3 style={{ margin: "0 0 10px", color: "#fff", fontSize: "1.2rem", fontWeight: 700 }}>
              {status === "confirmed" ? "Request Team Booking Cancellation" : "Cancel Team Booking Request?"}
            </h3>
            <p style={{ margin: "0 0 14px", color: "#aaa", fontSize: "0.88rem", lineHeight: 1.5 }}>
              {status === "confirmed"
                ? `Submitting a cancellation request for confirmed booking #TB-${booking.id} with "${team.name}" sends it to the team owner/admin for review.`
                : `Are you sure you want to cancel booking #TB-${booking.id} with team "${team.name}"? This action cannot be undone.`}
            </p>

            {status === "confirmed" && (
              <div style={{ background: "#121212", border: "1px solid #2a2a2a", borderRadius: "10px", padding: "12px", marginBottom: "14px", fontSize: "0.83rem" }}>
                {cancelPreviewLoading ? (
                  <span style={{ color: "#888" }}>Calculating refund policy...</span>
                ) : cancelPreview ? (
                  <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: "6px", color: "#FF5722", fontWeight: 700 }}>
                      <AlertTriangle size={14} />
                      <span>{cancelPreview.policy_applied}</span>
                    </div>
                    <div style={{ display: "flex", justifyContent: "space-between", color: "#ccc" }}>
                      <span>Paid Amount:</span>
                      <span>₹{Number(cancelPreview.paid_amount).toLocaleString("en-IN")}</span>
                    </div>
                    <div style={{ display: "flex", justifyContent: "space-between", color: "#4ade80", fontWeight: 700 }}>
                      <span>Eligible Refund ({cancelPreview.refund_percentage}%):</span>
                      <span>₹{Number(cancelPreview.refund_amount).toLocaleString("en-IN")}</span>
                    </div>
                    {Number(cancelPreview.retained_amount) > 0 && (
                      <div style={{ display: "flex", justifyContent: "space-between", color: "#9ca3af" }}>
                        <span>Retained Amount:</span>
                        <span>₹{Number(cancelPreview.retained_amount).toLocaleString("en-IN")}</span>
                      </div>
                    )}
                  </div>
                ) : null}
              </div>
            )}

            <div style={{ marginBottom: "16px" }}>
              <label style={{ display: "block", color: "#888", fontSize: "0.82rem", marginBottom: "6px" }}>
                Reason for cancellation {status === "confirmed" ? "(required)" : "(optional)"}:
              </label>
              <textarea
                rows={3}
                style={{
                  width: "100%",
                  background: "#111",
                  border: "1px solid #333",
                  borderRadius: "8px",
                  color: "#eee",
                  padding: "10px",
                  fontSize: "0.85rem",
                  boxSizing: "border-box",
                }}
                placeholder="Let the team know why you are cancelling..."
                value={cancelReason}
                onChange={(e) => setCancelReason(e.target.value)}
              />
            </div>

            {cancelError && (
              <div style={{ color: "#ef4444", fontSize: "0.85rem", marginBottom: "14px" }}>
                {cancelError}
              </div>
            )}

            <div style={{ display: "flex", justifyContent: "flex-end", gap: "10px" }}>
              <button
                type="button"
                style={{
                  padding: "8px 16px",
                  background: "transparent",
                  border: "1px solid #333",
                  borderRadius: "8px",
                  color: "#ccc",
                  cursor: "pointer",
                }}
                onClick={() => setCancelModalOpen(false)}
                disabled={cancelSubmitting}
              >
                Keep Booking
              </button>
              <button
                type="button"
                style={{
                  padding: "8px 16px",
                  background: "#ef4444",
                  border: "none",
                  borderRadius: "8px",
                  color: "#fff",
                  fontWeight: 600,
                  cursor: "pointer",
                }}
                onClick={handleConfirmCancel}
                disabled={cancelSubmitting}
              >
                {cancelSubmitting ? "Cancelling..." : "Confirm Cancellation"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
