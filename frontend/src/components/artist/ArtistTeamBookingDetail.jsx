import { useMemo, useState } from "react";
import {
  ChevronLeft,
  Calendar,
  MapPin,
  Clock,
  Users,
  CreditCard,
  CheckCircle2,
  XCircle,
  AlertCircle,
  ExternalLink,
  Check,
  X,
  User,
  MessageSquare,
  FileText,
  Sparkles,
  RotateCcw,
  Phone,
  Mail,
  MessageCircle,
  ShieldCheck,
  Info,
  AlertTriangle,
} from "lucide-react";
import {
  cancelArtistTeamBooking,
  respondToTeamBookingCancellation,
  retryTeamBookingRefund,
} from "../../services/authService";

function formatDateTime(isoString) {
  if (!isoString) return null;
  try {
    const d = new Date(isoString);
    if (isNaN(d.getTime())) return null;
    return d.toLocaleString("en-IN", {
      day: "numeric",
      month: "short",
      year: "numeric",
      hour: "numeric",
      minute: "2-digit",
      hour12: true,
    });
  } catch {
    return null;
  }
}

function getInitials(name) {
  if (!name || typeof name !== "string") return "TH";
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
  return name.slice(0, 2).toUpperCase();
}

const STATUS_BADGE_MAP = {
  pending_owner_review: {
    label: "Pending Owner Review",
    color: "#f59e0b",
    bg: "rgba(245, 158, 11, 0.15)",
    border: "rgba(245, 158, 11, 0.35)",
  },
  pending_member_confirmations: {
    label: "Awaiting Member Confirmations",
    color: "#60a5fa",
    bg: "rgba(59, 130, 246, 0.15)",
    border: "rgba(59, 130, 246, 0.35)",
  },
  awaiting_payment: {
    label: "Awaiting Payment",
    color: "#a78bfa",
    bg: "rgba(139, 92, 246, 0.15)",
    border: "rgba(139, 92, 246, 0.35)",
  },
  confirmed: {
    label: "Confirmed",
    color: "#10b981",
    bg: "rgba(16, 185, 129, 0.15)",
    border: "rgba(16, 185, 129, 0.35)",
  },
  completed: {
    label: "Completed",
    color: "#06b6d4",
    bg: "rgba(6, 182, 212, 0.15)",
    border: "rgba(6, 182, 212, 0.35)",
  },
  rejected: {
    label: "Rejected",
    color: "#ef4444",
    bg: "rgba(239, 68, 68, 0.15)",
    border: "rgba(239, 68, 68, 0.35)",
  },
  cancelled: {
    label: "Cancelled",
    color: "#9ca3af",
    bg: "rgba(107, 114, 128, 0.15)",
    border: "rgba(107, 114, 128, 0.35)",
  },
  expired: {
    label: "Expired",
    color: "#9ca3af",
    bg: "rgba(107, 114, 128, 0.15)",
    border: "rgba(107, 114, 128, 0.35)",
  },
};

export default function ArtistTeamBookingDetail({
  booking,
  loading = false,
  error = "",
  onBack,
  onRetry,
  onOwnerRespond,
  onMemberRespond,
}) {
  const [cancelActionLoading, setCancelActionLoading] = useState(false);
  const [cancelActionMsg, setCancelActionMsg] = useState("");
  const [cancelActionErr, setCancelActionErr] = useState("");
  const [decisionNote, setDecisionNote] = useState("");
  const [ownerCancelOpen, setOwnerCancelOpen] = useState(false);
  const [ownerCancelReason, setOwnerCancelReason] = useState("");

  async function handleReviewCancellation(action) {
    if (!booking) return;
    setCancelActionLoading(true);
    setCancelActionMsg("");
    setCancelActionErr("");
    try {
      const res = await respondToTeamBookingCancellation(
        booking.team?.id,
        booking.id,
        action,
        decisionNote.trim(),
      );
      setCancelActionMsg(res.message || "Cancellation request updated.");
      setDecisionNote("");
      if (onRetry) onRetry();
    } catch (err) {
      setCancelActionErr(err.message || "Failed to review cancellation request.");
    } finally {
      setCancelActionLoading(false);
    }
  }

  async function handleOwnerCancelSubmit() {
    if (!booking) return;
    setCancelActionLoading(true);
    setCancelActionMsg("");
    setCancelActionErr("");
    try {
      const res = await cancelArtistTeamBooking(
        booking.team?.id,
        booking.id,
        ownerCancelReason.trim() || "Cancelled by team owner",
      );
      setCancelActionMsg(res.message || "Team booking cancelled.");
      setOwnerCancelOpen(false);
      setOwnerCancelReason("");
      if (onRetry) onRetry();
    } catch (err) {
      setCancelActionErr(err.message || "Failed to cancel booking.");
    } finally {
      setCancelActionLoading(false);
    }
  }

  async function handleRetryRefund() {
    if (!booking) return;
    setCancelActionLoading(true);
    setCancelActionMsg("");
    setCancelActionErr("");
    try {
      const res = await retryTeamBookingRefund(booking.id);
      setCancelActionMsg(res.message || "Refund retried successfully.");
      if (onRetry) onRetry();
    } catch (err) {
      setCancelActionErr(err.message || "Failed to retry refund.");
    } finally {
      setCancelActionLoading(false);
    }
  }

  // Merge participating_members with member_confirmations unconditionally before early returns
  const participatingArtists = useMemo(() => {
    if (!booking) return [];
    const confByArtistId = new Map();
    (booking.member_confirmations || []).forEach((c) => {
      confByArtistId.set(c.artist_id, c);
    });

    const baseMembers =
      booking.participating_members && booking.participating_members.length > 0
        ? booking.participating_members
        : (booking.member_confirmations || []).map((c) => ({
            id: c.artist_id,
            stage_name: c.stage_name,
            category: c.category_name,
            profile_image: c.profile_image,
          }));

    const ownerId = booking.team?.owner_id;
    const status = booking.status;

    return baseMembers.map((m) => {
      const conf = confByArtistId.get(m.id) || null;
      let confStatus = conf?.status || null;
      if (!confStatus) {
        confStatus =
          status === "pending_owner_review" ? "awaiting_owner" : "pending";
      }
      return {
        id: m.id,
        stage_name: m.stage_name || conf?.stage_name || "Artist",
        category: m.category || conf?.category_name || "",
        profile_image: m.profile_image || conf?.profile_image || null,
        phone: m.phone || "",
        isOwner: Boolean(ownerId && m.id === ownerId),
        confirmationId: conf?.id || null,
        status: confStatus,
        respondedAt: conf?.responded_at || null,
        responseMessage: conf?.response_message || "",
      };
    });
  }, [booking]);

  // Build actual lifecycle timeline from real DB timestamps only
  const timelineSteps = useMemo(() => {
    if (!booking) return [];
    const status = booking.status;
    const payment = booking.payment;
    const isCancelledOrExpired = status === "cancelled" || status === "expired";
    const isRejected = status === "rejected";
    const isPaid = payment?.status === "success";
    const isConfirmed = status === "confirmed" || status === "completed";

    const confTotal =
      booking.confirmations_summary?.total || participatingArtists.length;
    const confAccepted = booking.confirmations_summary?.accepted || 0;

    return [
      {
        key: "submitted",
        title: "Customer Submitted Request",
        state: "completed",
        timestamp: formatDateTime(booking.created_at),
        detail: booking.customer?.full_name
          ? `Requested by ${booking.customer.full_name}`
          : null,
      },
      {
        key: "owner_review",
        title: "Team Owner Reviewed Request",
        state: isRejected && !booking.declined_by_artist_name
          ? "declined"
          : booking.owner_reviewed_at
            ? "completed"
            : status === "pending_owner_review"
              ? "current"
              : isCancelledOrExpired
                ? "skipped"
                : "upcoming",
        timestamp: formatDateTime(booking.owner_reviewed_at),
        detail:
          booking.owner_response_message ||
          (!booking.declined_by_artist_name && booking.rejection_reason) ||
          (status === "pending_owner_review" ? "Awaiting team owner decision" : null),
      },
      {
        key: "artists_confirmed",
        title: "Participating Artists Confirmed",
        state: booking.declined_by_artist_name
          ? "declined"
          : booking.all_members_confirmed_at
            ? "completed"
            : status === "pending_member_confirmations"
              ? "current"
              : isCancelledOrExpired || isRejected
                ? "skipped"
                : "upcoming",
        timestamp: formatDateTime(booking.all_members_confirmed_at),
        detail: booking.declined_by_artist_name
          ? `Declined by ${booking.declined_by_artist_name}${booking.rejection_reason ? `: ${booking.rejection_reason}` : ""}`
          : status === "pending_member_confirmations" && confTotal > 0
            ? `${confAccepted} of ${confTotal} artists confirmed`
            : booking.all_members_confirmed_at
              ? "All participating artists confirmed availability"
              : null,
      },
      {
        key: "payment_completed",
        title: "Customer Completed Payment",
        state: isPaid
          ? "completed"
          : status === "awaiting_payment"
            ? "current"
            : isCancelledOrExpired || isRejected
              ? "skipped"
              : "upcoming",
        timestamp: isPaid ? formatDateTime(payment.paid_at) : null,
        detail: isPaid
          ? `Paid ₹${Number(payment.amount || 0).toLocaleString("en-IN")}`
          : status === "awaiting_payment"
            ? booking.payment_deadline
              ? `Payment due by ${formatDateTime(booking.payment_deadline)}`
              : "Awaiting customer payment"
            : null,
      },
      {
        key: "booking_confirmed",
        title:
          status === "completed"
            ? "Booking Confirmed & Completed"
            : "Booking Confirmed",
        state: isConfirmed
          ? "completed"
          : isCancelledOrExpired || isRejected
            ? "skipped"
            : "upcoming",
        timestamp: isConfirmed
          ? formatDateTime(payment?.paid_at || booking.updated_at)
          : null,
        detail: isConfirmed
          ? "Event slot locked for all participating artists"
          : null,
      },
    ];
  }, [booking, participatingArtists.length]);

  if (loading && !booking) {
    return (
      <div className="collab-team-detail-sections">
        <div
          className="collab-members-card"
          style={{ textAlign: "center", padding: "60px 20px", color: "#9ca3af" }}
        >
          <div style={{ fontSize: "1rem", fontWeight: 600, color: "#fff", marginBottom: "8px" }}>
            Loading Team Booking Details...
          </div>
          <div style={{ fontSize: "0.86rem" }}>
            Fetching event information, artist confirmations, and payment status.
          </div>
        </div>
      </div>
    );
  }

  if (error && !booking) {
    return (
      <div className="collab-team-detail-sections">
        <div
          className="collab-members-card"
          style={{ textAlign: "center", padding: "48px 20px" }}
        >
          <AlertCircle size={40} color="#ef4444" style={{ marginBottom: "12px" }} />
          <h3 style={{ color: "#fff", margin: "0 0 8px" }}>
            Unable to Load Booking Details
          </h3>
          <p style={{ color: "#9ca3af", fontSize: "0.9rem", margin: "0 0 20px" }}>
            {error}
          </p>
          <div style={{ display: "flex", gap: "10px", justifyContent: "center", flexWrap: "wrap" }}>
            {onRetry && (
              <button type="button" className="collab-btn-primary" onClick={onRetry}>
                <RotateCcw size={15} />
                <span>Retry</span>
              </button>
            )}
            <button type="button" className="collab-btn-secondary" onClick={onBack}>
              <ChevronLeft size={15} />
              <span>Back</span>
            </button>
          </div>
        </div>
      </div>
    );
  }

  if (!booking) {
    return (
      <div className="collab-team-detail-sections">
        <div
          className="collab-members-card"
          style={{ textAlign: "center", padding: "48px 20px" }}
        >
          <FileText size={40} color="#FF5722" style={{ marginBottom: "12px" }} />
          <h3 style={{ color: "#fff", margin: "0 0 8px" }}>
            Team Booking Not Found
          </h3>
          <p style={{ color: "#9ca3af", fontSize: "0.9rem", margin: "0 0 20px" }}>
            The requested team booking could not be located or you do not have access.
          </p>
          <button type="button" className="collab-btn-secondary" onClick={onBack}>
            <ChevronLeft size={15} />
            <span>Back</span>
          </button>
        </div>
      </div>
    );
  }

  const team = booking.team || {};
  const pkg = booking.package || {};
  const event = booking.event || {};
  const customer = booking.customer || {};
  const payment = booking.payment || null;
  const permissions = booking.permissions || {};

  const statusMeta = STATUS_BADGE_MAP[booking.status] || {
    label: booking.status_display || booking.status || "Pending",
    color: "#9ca3af",
    bg: "rgba(156, 163, 175, 0.15)",
    border: "rgba(156, 163, 175, 0.3)",
  };

  const totalAmount = pkg.price ?? 0;
  const durationDisplay =
    event.performance_duration ||
    pkg.duration_display ||
    (pkg.duration_minutes ? `${pkg.duration_minutes} min` : "Not specified");

  const regionParts = [event.city, event.district_name, event.state].filter(Boolean);
  const regionDisplay = regionParts.join(", ") || event.location || "Not specified";

  const mapQueryParts = [
    event.venue_name,
    event.address,
    event.city,
    event.district_name,
    event.state,
  ].filter(Boolean);
  const mapQuery = mapQueryParts.join(", ") || event.location || "";
  const mapUrl = mapQuery
    ? `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(mapQuery)}`
    : null;

  const callerConf = permissions.confirmation_id
    ? (booking.member_confirmations || []).find(
        (c) => c.id === permissions.confirmation_id,
      )
    : null;

  const paymentStatusLabel = payment
    ? {
        success: "Paid",
        pending: "Payment Pending",
        failed: "Payment Failed",
        refunded: "Refunded",
        partially_refunded: "Partially Refunded",
      }[payment.status] || payment.status
    : "Not Initiated";

  const paymentStatusColor =
    payment?.status === "success"
      ? "#10b981"
      : payment?.status === "failed"
        ? "#ef4444"
        : "#f59e0b";

  return (
    <div className="collab-team-detail-sections" style={{ display: "flex", flexDirection: "column", gap: "18px" }}>
      {/* TOP BAR */}
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "12px",
        }}
      >
        <button
          type="button"
          className="collab-btn-secondary"
          onClick={onBack}
          style={{ padding: "8px 14px", fontSize: "0.86rem" }}
        >
          <ChevronLeft size={16} />
          <span>Back to Bookings</span>
        </button>

        {onRetry && (
          <button
            type="button"
            className="collab-btn-secondary"
            onClick={onRetry}
            disabled={loading}
            style={{ padding: "8px 14px", fontSize: "0.84rem" }}
          >
            <RotateCcw size={14} />
            <span>{loading ? "Refreshing..." : "Refresh"}</span>
          </button>
        )}
      </div>

      {/* SECTION 1: BOOKING OVERVIEW */}
      <div
        className="collab-members-card"
        style={{
          background: "#181818",
          border: "1px solid #2a2a2a",
          borderRadius: "12px",
          padding: "22px",
        }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "flex-start",
            flexWrap: "wrap",
            gap: "16px",
            marginBottom: "18px",
          }}
        >
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap", marginBottom: "8px" }}>
              <span
                style={{
                  fontSize: "0.78rem",
                  fontWeight: 700,
                  color: "#FF5722",
                  background: "rgba(255, 87, 34, 0.12)",
                  border: "1px solid rgba(255, 87, 34, 0.35)",
                  padding: "3px 10px",
                  borderRadius: "999px",
                }}
              >
                Booking #TB-{booking.id}
              </span>
              <span
                style={{
                  fontSize: "0.78rem",
                  fontWeight: 700,
                  color: statusMeta.color,
                  background: statusMeta.bg,
                  border: `1px solid ${statusMeta.border}`,
                  padding: "3px 10px",
                  borderRadius: "999px",
                }}
              >
                {statusMeta.label}
              </span>
              {!permissions.is_owner && !permissions.is_participating && (
                <span
                  style={{
                    fontSize: "0.75rem",
                    color: "#9ca3af",
                    background: "#242426",
                    border: "1px solid #333",
                    padding: "3px 10px",
                    borderRadius: "999px",
                  }}
                >
                  Team Member View (Non-participating)
                </span>
              )}
            </div>

            <h2 style={{ margin: "0 0 6px", color: "#fff", fontSize: "1.35rem" }}>
              {team.name || "Collaboration Team"} — {pkg.name || "Performance Package"}
            </h2>
            <div style={{ color: "#a1a1aa", fontSize: "0.9rem" }}>
              Booked by{" "}
              <strong style={{ color: "#fff" }}>
                {customer.full_name || customer.username || "Client"}
              </strong>
              {customer.phone ? ` · ${customer.phone}` : ""}
            </div>
          </div>

          <div style={{ textAlign: "right" }}>
            <div style={{ fontSize: "0.76rem", color: "#888", textTransform: "uppercase", letterSpacing: "0.5px" }}>
              Total Package Amount
            </div>
            <div style={{ fontSize: "1.55rem", fontWeight: 800, color: "#FF5722" }}>
              ₹{Number(totalAmount).toLocaleString("en-IN")}
            </div>
          </div>
        </div>

        {/* Overview Key Metrics Strip */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))",
            gap: "12px",
            background: "#121212",
            border: "1px solid #242424",
            borderRadius: "10px",
            padding: "14px 16px",
          }}
        >
          <div>
            <div style={{ fontSize: "0.75rem", color: "#888", marginBottom: "3px" }}>
              Event Date & Time
            </div>
            <div style={{ color: "#fff", fontWeight: 600, fontSize: "0.9rem" }}>
              {event.date_display || formatDateTime(event.date) || "TBD"}
            </div>
          </div>
          <div>
            <div style={{ fontSize: "0.75rem", color: "#888", marginBottom: "3px" }}>
              Event Type
            </div>
            <div style={{ color: "#fff", fontWeight: 600, fontSize: "0.9rem" }}>
              {event.type || "Live Performance"}
            </div>
          </div>
          <div>
            <div style={{ fontSize: "0.75rem", color: "#888", marginBottom: "3px" }}>
              Package Category
            </div>
            <div style={{ color: "#fff", fontWeight: 600, fontSize: "0.9rem" }}>
              {pkg.category || "Collaboration Package"}
            </div>
          </div>
          <div>
            <div style={{ fontSize: "0.75rem", color: "#888", marginBottom: "3px" }}>
              Participating Artists
            </div>
            <div style={{ color: "#fff", fontWeight: 600, fontSize: "0.9rem" }}>
              {participatingArtists.length}{" "}
              {participatingArtists.length === 1 ? "Artist" : "Artists"}
            </div>
          </div>
        </div>

        {/* Role-based Action Bar */}
        {(permissions.can_owner_approve ||
          (permissions.can_confirm && permissions.confirmation_id) ||
          (permissions.is_owner && booking.owner_reviewed_at) ||
          (permissions.is_participating && callerConf)) && (
          <div
            style={{
              marginTop: "16px",
              paddingTop: "16px",
              borderTop: "1px solid #262626",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexWrap: "wrap",
              gap: "12px",
            }}
          >
            <div style={{ fontSize: "0.86rem", color: "#ccc" }}>
              {permissions.can_owner_approve ? (
                <span>
                  <strong style={{ color: "#f59e0b" }}>Owner Action Required:</strong>{" "}
                  Review this booking request to notify participating artists.
                </span>
              ) : permissions.can_confirm ? (
                <span>
                  <strong style={{ color: "#60a5fa" }}>Your Confirmation Required:</strong>{" "}
                  Confirm whether you are available to perform on this date.
                </span>
              ) : permissions.is_owner && booking.owner_reviewed_at ? (
                <span>
                  <strong style={{ color: "#10b981" }}>Owner Status:</strong>{" "}
                  {booking.status === "rejected" && !booking.declined_by_artist_name
                    ? "Rejected"
                    : "Approved"}{" "}
                  on {formatDateTime(booking.owner_reviewed_at)}
                </span>
              ) : callerConf ? (
                <span>
                  <strong style={{ color: "#fff" }}>Your Participation Status:</strong>{" "}
                  <span style={{ textTransform: "capitalize", color: "#FF5722", fontWeight: 700 }}>
                    {callerConf.status}
                  </span>
                  {callerConf.responded_at
                    ? ` (${formatDateTime(callerConf.responded_at)})`
                    : ""}
                </span>
              ) : null}
            </div>

            <div style={{ display: "flex", gap: "10px", flexWrap: "wrap" }}>
              {permissions.can_owner_approve && onOwnerRespond && (
                <>
                  <button
                    type="button"
                    className="collab-btn-primary"
                    style={{ background: "#10b981", borderColor: "#10b981", padding: "8px 16px" }}
                    onClick={() => onOwnerRespond(booking, "approve")}
                  >
                    <Check size={15} />
                    <span>Approve Request</span>
                  </button>
                  <button
                    type="button"
                    className="collab-btn-secondary"
                    style={{ color: "#ef4444", borderColor: "#ef4444", padding: "8px 16px" }}
                    onClick={() => onOwnerRespond(booking, "reject")}
                  >
                    <X size={15} />
                    <span>Reject Request</span>
                  </button>
                </>
              )}

              {permissions.can_confirm && permissions.confirmation_id && onMemberRespond && (
                <>
                  <button
                    type="button"
                    className="collab-btn-primary"
                    style={{ background: "#10b981", borderColor: "#10b981", padding: "8px 16px" }}
                    onClick={() =>
                      onMemberRespond(
                        {
                          confirmation_id: permissions.confirmation_id,
                          booking,
                        },
                        "accept",
                      )
                    }
                  >
                    <Check size={15} />
                    <span>Accept Participation</span>
                  </button>
                  <button
                    type="button"
                    className="collab-btn-secondary"
                    style={{ color: "#ef4444", borderColor: "#ef4444", padding: "8px 16px" }}
                    onClick={() =>
                      onMemberRespond(
                        {
                          confirmation_id: permissions.confirmation_id,
                          booking,
                        },
                        "decline",
                      )
                    }
                  >
                    <X size={15} />
                    <span>Decline</span>
                  </button>
                </>
              )}
            </div>
          </div>
        )}
      </div>

      {/* SECTION 2: EVENT DETAILS */}
      <div
        className="collab-members-card"
        style={{
          background: "#181818",
          border: "1px solid #2a2a2a",
          borderRadius: "12px",
          padding: "22px",
        }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "10px",
            marginBottom: "16px",
          }}
        >
          <h3 className="collab-members-card-title" style={{ margin: 0 }}>
            <MapPin size={18} color="#FF5722" />
            <span>Event & Venue Details</span>
          </h3>
          {mapUrl && (
            <a
              href={mapUrl}
              target="_blank"
              rel="noopener noreferrer"
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "6px",
                color: "#FF5722",
                fontSize: "0.84rem",
                fontWeight: 600,
                textDecoration: "none",
                background: "rgba(255, 87, 34, 0.1)",
                border: "1px solid rgba(255, 87, 34, 0.3)",
                padding: "5px 12px",
                borderRadius: "8px",
              }}
            >
              <span>Open in Google Maps</span>
              <ExternalLink size={13} />
            </a>
          )}
        </div>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
            gap: "14px",
            marginBottom: "16px",
          }}
        >
          <div style={{ background: "#121212", padding: "12px 14px", borderRadius: "8px", border: "1px solid #242424" }}>
            <div style={{ fontSize: "0.75rem", color: "#888", marginBottom: "4px" }}>Event Type</div>
            <div style={{ color: "#fff", fontSize: "0.9rem", fontWeight: 600 }}>
              {event.type || "Not specified"}
            </div>
          </div>

          <div style={{ background: "#121212", padding: "12px 14px", borderRadius: "8px", border: "1px solid #242424" }}>
            <div style={{ fontSize: "0.75rem", color: "#888", marginBottom: "4px" }}>Event Date & Time</div>
            <div style={{ color: "#fff", fontSize: "0.9rem", fontWeight: 600 }}>
              {event.date_display || formatDateTime(event.date) || "Not specified"}
            </div>
          </div>

          <div style={{ background: "#121212", padding: "12px 14px", borderRadius: "8px", border: "1px solid #242424" }}>
            <div style={{ fontSize: "0.75rem", color: "#888", marginBottom: "4px" }}>Venue Name</div>
            <div style={{ color: "#fff", fontSize: "0.9rem", fontWeight: 600 }}>
              {event.venue_name || "Not specified"}
            </div>
          </div>

          <div style={{ background: "#121212", padding: "12px 14px", borderRadius: "8px", border: "1px solid #242424" }}>
            <div style={{ fontSize: "0.75rem", color: "#888", marginBottom: "4px" }}>City, District & State</div>
            <div style={{ color: "#fff", fontSize: "0.9rem", fontWeight: 600 }}>
              {regionDisplay}
            </div>
          </div>

          <div style={{ background: "#121212", padding: "12px 14px", borderRadius: "8px", border: "1px solid #242424" }}>
            <div style={{ fontSize: "0.75rem", color: "#888", marginBottom: "4px" }}>Performance Duration</div>
            <div style={{ color: "#fff", fontSize: "0.9rem", fontWeight: 600 }}>
              {durationDisplay}
            </div>
          </div>

          <div style={{ background: "#121212", padding: "12px 14px", borderRadius: "8px", border: "1px solid #242424" }}>
            <div style={{ fontSize: "0.75rem", color: "#888", marginBottom: "4px" }}>Expected Audience Size</div>
            <div style={{ color: "#fff", fontSize: "0.9rem", fontWeight: 600 }}>
              {event.expected_audience_size
                ? `${Number(event.expected_audience_size).toLocaleString("en-IN")} guests`
                : "Not specified"}
            </div>
          </div>
        </div>

        <div style={{ background: "#121212", padding: "12px 14px", borderRadius: "8px", border: "1px solid #242424", marginBottom: "14px" }}>
          <div style={{ fontSize: "0.75rem", color: "#888", marginBottom: "4px" }}>Complete Event Address</div>
          <div style={{ color: "#e5e5e5", fontSize: "0.9rem", lineHeight: 1.5 }}>
            {event.address || event.location || "Address not provided"}
          </div>
        </div>

        {(event.additional_requirements || event.customer_message) && (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "12px", marginBottom: "14px" }}>
            {event.additional_requirements && (
              <div style={{ background: "#1e1e20", padding: "12px 14px", borderRadius: "8px", border: "1px solid #2e2e32" }}>
                <div style={{ display: "flex", alignItems: "center", gap: "6px", fontSize: "0.78rem", color: "#FF5722", fontWeight: 700, marginBottom: "6px" }}>
                  <FileText size={13} />
                  <span>Additional Requirements</span>
                </div>
                <div style={{ color: "#d4d4d8", fontSize: "0.88rem", lineHeight: 1.5 }}>
                  {event.additional_requirements}
                </div>
              </div>
            )}
            {event.customer_message && (
              <div style={{ background: "#1e1e20", padding: "12px 14px", borderRadius: "8px", border: "1px solid #2e2e32" }}>
                <div style={{ display: "flex", alignItems: "center", gap: "6px", fontSize: "0.78rem", color: "#FF5722", fontWeight: 700, marginBottom: "6px" }}>
                  <MessageSquare size={13} />
                  <span>Customer Message</span>
                </div>
                <div style={{ color: "#d4d4d8", fontSize: "0.88rem", lineHeight: 1.5 }}>
                  {event.customer_message}
                </div>
              </div>
            )}
          </div>
        )}

        {Array.isArray(pkg.included_services) && pkg.included_services.length > 0 && (
          <div style={{ background: "#121212", padding: "12px 14px", borderRadius: "8px", border: "1px solid #242424" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "6px", fontSize: "0.78rem", color: "#888", fontWeight: 600, marginBottom: "8px" }}>
              <Sparkles size={13} color="#FF5722" />
              <span>Package Inclusions Snapshot</span>
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
              {pkg.included_services.map((item, idx) => (
                <span
                  key={idx}
                  style={{
                    fontSize: "0.8rem",
                    color: "#e5e5e5",
                    background: "#1f1f22",
                    border: "1px solid #2e2e32",
                    padding: "4px 10px",
                    borderRadius: "6px",
                  }}
                >
                  {item}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* SECTION: CUSTOMER CONTACT INFORMATION (Team Owner Only) */}
      {permissions.is_owner && (
        <div
          className="collab-members-card"
          style={{
            background: "#181818",
            border: "1px solid #2a2a2a",
            borderRadius: "12px",
            padding: "22px",
          }}
        >
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              marginBottom: "14px",
              flexWrap: "wrap",
              gap: "8px",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
              <ShieldCheck size={18} color="#FF5722" />
              <h3 style={{ margin: 0, color: "#fff", fontSize: "1.05rem", fontWeight: 700 }}>
                Customer Contact Details
              </h3>
            </div>
            {booking.contact_sharing_active && (customer.phone || customer.email) ? (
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
                Owner Access Active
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
                Access Locked
              </span>
            )}
          </div>

          {booking.contact_sharing_active && (customer.phone || customer.email) ? (
            <div>
              <p style={{ margin: "0 0 14px", color: "#aaa", fontSize: "0.85rem", lineHeight: 1.5 }}>
                Direct contact information for{" "}
                <strong style={{ color: "#fff" }}>{customer.full_name || customer.username || "Client"}</strong>{" "}
                is available for coordinating event specifics, sound check, and timing.
              </p>

              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
                  gap: "12px",
                }}
              >
                {/* Phone */}
                {customer.phone ? (
                  <a
                    href={`tel:${customer.phone}`}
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
                        Call Customer
                      </span>
                      <span style={{ fontSize: "0.92rem", fontWeight: 600, color: "#fff" }}>
                        {customer.phone}
                      </span>
                    </div>
                  </a>
                ) : null}

                {/* WhatsApp */}
                {customer.whatsapp_url ? (
                  <a
                    href={customer.whatsapp_url}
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
                        WhatsApp Message
                      </span>
                      <span style={{ fontSize: "0.92rem", fontWeight: 600, color: "#25D366" }}>
                        {customer.phone}
                      </span>
                    </div>
                  </a>
                ) : null}

                {/* Email */}
                {customer.email ? (
                  <a
                    href={`mailto:${customer.email}?subject=Regarding%20Team%20Booking%20%23TB-${booking.id}`}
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
                        Send Email
                      </span>
                      <span style={{ fontSize: "0.92rem", fontWeight: 600, color: "#fff", wordBreak: "break-all" }}>
                        {customer.email}
                      </span>
                    </div>
                  </a>
                ) : null}
              </div>
            </div>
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
                {booking.status === "pending_owner_review" ? (
                  <span>
                    Customer contact details are hidden until the team owner approves this booking request.
                  </span>
                ) : booking.status === "rejected" ? (
                  <span style={{ color: "#f87171" }}>
                    This booking was declined. Customer contact details are not available.
                  </span>
                ) : booking.status === "cancelled" ? (
                  <span style={{ color: "#9ca3af" }}>
                    This booking was cancelled. Customer contact details are no longer available.
                  </span>
                ) : booking.is_expired ? (
                  <span style={{ color: "#f87171" }}>
                    This booking has expired. Customer contact details are no longer available.
                  </span>
                ) : (
                  <span>Customer contact information is only visible after owner approval.</span>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {/* SECTION: TEAM OWNER CONTACT (Participating Artist View) */}
      {!permissions.is_owner && permissions.is_participating && booking.owner_contact && booking.owner_contact.phone && (
        <div
          className="collab-members-card"
          style={{
            background: "#181818",
            border: "1px solid #2a2a2a",
            borderRadius: "12px",
            padding: "22px",
          }}
        >
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              marginBottom: "14px",
              flexWrap: "wrap",
              gap: "8px",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
              <ShieldCheck size={18} color="#FF5722" />
              <h3 style={{ margin: 0, color: "#fff", fontSize: "1.05rem", fontWeight: 700 }}>
                Team Owner Contact Details
              </h3>
            </div>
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
              Owner Phone Available
            </span>
          </div>

          <p style={{ margin: "0 0 14px", color: "#aaa", fontSize: "0.85rem", lineHeight: 1.5 }}>
            You can reach out directly to the team owner{" "}
            <strong style={{ color: "#fff" }}>{booking.owner_contact.name || booking.team?.owner_name || "the team owner"}</strong>{" "}
            regarding this booking.
          </p>

          <div style={{ display: "flex", gap: "12px", flexWrap: "wrap" }}>
            <a
              href={`tel:${booking.owner_contact.phone}`}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "8px",
                background: "#121212",
                border: "1px solid #282828",
                borderRadius: "8px",
                padding: "10px 14px",
                color: "#fff",
                textDecoration: "none",
                fontSize: "0.88rem",
                fontWeight: 600,
              }}
            >
              <Phone size={16} color="#FF5722" />
              <span>{booking.owner_contact.phone}</span>
            </a>
            {booking.owner_contact.whatsapp_url && (
              <a
                href={booking.owner_contact.whatsapp_url}
                target="_blank"
                rel="noopener noreferrer"
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "8px",
                  background: "#121212",
                  border: "1px solid #282828",
                  borderRadius: "8px",
                  padding: "10px 14px",
                  color: "#25D366",
                  textDecoration: "none",
                  fontSize: "0.88rem",
                  fontWeight: 600,
                }}
              >
                <MessageCircle size={16} color="#25D366" />
                <span>WhatsApp</span>
              </a>
            )}
          </div>
        </div>
      )}

      {/* SECTION 3: PARTICIPATING ARTISTS */}
      <div
        className="collab-members-card"
        style={{
          background: "#181818",
          border: "1px solid #2a2a2a",
          borderRadius: "12px",
          padding: "22px",
        }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "10px",
            marginBottom: "16px",
          }}
        >
          <h3 className="collab-members-card-title" style={{ margin: 0 }}>
            <Users size={18} color="#FF5722" />
            <span>Participating Artists ({participatingArtists.length})</span>
          </h3>

          {booking.status === "pending_owner_review" ? (
            <span style={{ fontSize: "0.82rem", color: "#f59e0b", fontWeight: 600 }}>
              Confirmations will be sent after owner approval
            </span>
          ) : booking.confirmations_summary ? (
            <div style={{ display: "flex", gap: "10px", flexWrap: "wrap", fontSize: "0.8rem", fontWeight: 600 }}>
              <span style={{ color: "#10b981" }}>
                {booking.confirmations_summary.accepted} Accepted
              </span>
              <span style={{ color: "#60a5fa" }}>
                {booking.confirmations_summary.pending} Pending
              </span>
              {booking.confirmations_summary.declined > 0 && (
                <span style={{ color: "#ef4444" }}>
                  {booking.confirmations_summary.declined} Declined
                </span>
              )}
            </div>
          ) : null}
        </div>

        {participatingArtists.length === 0 ? (
          <div style={{ color: "#888", fontSize: "0.88rem", padding: "12px 0" }}>
            No participating artist records found for this booking.
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
            {participatingArtists.map((artist) => {
              const badge = {
                accepted: {
                  label: "Accepted",
                  color: "#10b981",
                  bg: "rgba(16, 185, 129, 0.14)",
                  icon: CheckCircle2,
                },
                declined: {
                  label: "Declined",
                  color: "#ef4444",
                  bg: "rgba(239, 68, 68, 0.14)",
                  icon: XCircle,
                },
                pending: {
                  label: "Pending Response",
                  color: "#60a5fa",
                  bg: "rgba(59, 130, 246, 0.14)",
                  icon: Clock,
                },
                awaiting_owner: {
                  label: "Awaiting Owner Approval",
                  color: "#f59e0b",
                  bg: "rgba(245, 158, 11, 0.14)",
                  icon: Clock,
                },
              }[artist.status] || {
                label: artist.status,
                color: "#9ca3af",
                bg: "rgba(156, 163, 175, 0.14)",
                icon: User,
              };

              const StatusIcon = badge.icon;
              const respondedDisplay = formatDateTime(artist.respondedAt);

              return (
                <div
                  key={artist.id}
                  style={{
                    background: "#121212",
                    border: "1px solid #242424",
                    borderRadius: "10px",
                    padding: "14px 16px",
                    display: "flex",
                    flexDirection: "column",
                    gap: "8px",
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      flexWrap: "wrap",
                      gap: "12px",
                    }}
                  >
                    <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
                      {artist.profile_image ? (
                        <img
                          src={artist.profile_image}
                          alt={artist.stage_name}
                          style={{
                            width: "42px",
                            height: "42px",
                            borderRadius: "50%",
                            objectFit: "cover",
                            border: "1px solid #333",
                          }}
                        />
                      ) : (
                        <div
                          style={{
                            width: "42px",
                            height: "42px",
                            borderRadius: "50%",
                            background: "#262629",
                            color: "#FF5722",
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "center",
                            fontWeight: 700,
                            fontSize: "0.85rem",
                            border: "1px solid #333",
                          }}
                        >
                          {getInitials(artist.stage_name)}
                        </div>
                      )}

                      <div>
                        <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                          <span style={{ color: "#fff", fontWeight: 700, fontSize: "0.95rem" }}>
                            {artist.stage_name}
                          </span>
                          {artist.isOwner && (
                            <span
                              style={{
                                fontSize: "0.7rem",
                                fontWeight: 700,
                                color: "#FF5722",
                                background: "rgba(255, 87, 34, 0.12)",
                                border: "1px solid rgba(255, 87, 34, 0.3)",
                                padding: "2px 7px",
                                borderRadius: "6px",
                              }}
                            >
                              Team Owner
                            </span>
                          )}
                        </div>
                        <div style={{ color: "#9ca3af", fontSize: "0.82rem", marginTop: "2px" }}>
                          {artist.category || "Performing Artist"}
                        </div>
                        {artist.phone && (
                          <div style={{ marginTop: "4px" }}>
                            <a
                              href={`tel:${artist.phone}`}
                              style={{
                                display: "inline-flex",
                                alignItems: "center",
                                gap: "5px",
                                color: "#FF5722",
                                fontSize: "0.82rem",
                                fontWeight: 600,
                                textDecoration: "none",
                              }}
                            >
                              <Phone size={12} />
                              <span>{artist.phone}</span>
                            </a>
                          </div>
                        )}
                      </div>
                    </div>

                    <div style={{ textAlign: "right" }}>
                      <span
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: "6px",
                          padding: "4px 11px",
                          borderRadius: "999px",
                          fontSize: "0.78rem",
                          fontWeight: 700,
                          color: badge.color,
                          background: badge.bg,
                        }}
                      >
                        <StatusIcon size={13} />
                        <span>{badge.label}</span>
                      </span>
                      {respondedDisplay && (
                        <div style={{ fontSize: "0.75rem", color: "#888", marginTop: "4px" }}>
                          Responded: {respondedDisplay}
                        </div>
                      )}
                    </div>
                  </div>

                  {artist.responseMessage && (
                    <div
                      style={{
                        fontSize: "0.83rem",
                        color: "#d4d4d8",
                        background: "#1b1b1e",
                        padding: "8px 12px",
                        borderRadius: "6px",
                        borderLeft: `3px solid ${badge.color}`,
                      }}
                    >
                      <strong style={{ color: "#fff" }}>Response note:</strong>{" "}
                      {artist.responseMessage}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* SECTION 4: PAYMENT DETAILS */}
      <div
        className="collab-members-card"
        style={{
          background: "#181818",
          border: "1px solid #2a2a2a",
          borderRadius: "12px",
          padding: "22px",
        }}
      >
        <h3 className="collab-members-card-title" style={{ margin: "0 0 16px" }}>
          <CreditCard size={18} color="#FF5722" />
          <span>Payment Details</span>
        </h3>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))",
            gap: "12px",
          }}
        >
          <div style={{ background: "#121212", padding: "12px 14px", borderRadius: "8px", border: "1px solid #242424" }}>
            <div style={{ fontSize: "0.75rem", color: "#888", marginBottom: "4px" }}>
              Total Package Amount
            </div>
            <div style={{ color: "#fff", fontSize: "1rem", fontWeight: 700 }}>
              ₹{Number(payment?.amount ?? totalAmount).toLocaleString("en-IN")}
            </div>
          </div>

          <div style={{ background: "#121212", padding: "12px 14px", borderRadius: "8px", border: "1px solid #242424" }}>
            <div style={{ fontSize: "0.75rem", color: "#888", marginBottom: "4px" }}>
              Payment Status
            </div>
            <div style={{ color: paymentStatusColor, fontSize: "0.95rem", fontWeight: 700 }}>
              {paymentStatusLabel}
            </div>
          </div>

          <div style={{ background: "#121212", padding: "12px 14px", borderRadius: "8px", border: "1px solid #242424" }}>
            <div style={{ fontSize: "0.75rem", color: "#888", marginBottom: "4px" }}>
              Payment Date
            </div>
            <div style={{ color: "#fff", fontSize: "0.9rem", fontWeight: 600 }}>
              {payment?.paid_at ? formatDateTime(payment.paid_at) : "Not paid yet"}
            </div>
          </div>

          {/* Owner-only transaction & commission fields */}
          {permissions.is_owner && payment?.transaction_id && (
            <div style={{ background: "#121212", padding: "12px 14px", borderRadius: "8px", border: "1px solid #242424" }}>
              <div style={{ fontSize: "0.75rem", color: "#888", marginBottom: "4px" }}>
                Transaction / Razorpay Payment ID
              </div>
              <div style={{ color: "#fff", fontSize: "0.86rem", fontFamily: "monospace", wordBreak: "break-all" }}>
                {payment.razorpay_payment_id || payment.transaction_id}
              </div>
            </div>
          )}

          {permissions.is_owner && payment?.razorpay_order_id && (
            <div style={{ background: "#121212", padding: "12px 14px", borderRadius: "8px", border: "1px solid #242424" }}>
              <div style={{ fontSize: "0.75rem", color: "#888", marginBottom: "4px" }}>
                Razorpay Order ID
              </div>
              <div style={{ color: "#d4d4d8", fontSize: "0.85rem", fontFamily: "monospace", wordBreak: "break-all" }}>
                {payment.razorpay_order_id}
              </div>
            </div>
          )}

          {permissions.is_owner && typeof payment?.artist_amount === "number" && (
            <div style={{ background: "#121212", padding: "12px 14px", borderRadius: "8px", border: "1px solid #242424" }}>
              <div style={{ fontSize: "0.75rem", color: "#888", marginBottom: "4px" }}>
                Artist Pool (92% after ₹{Number(payment.commission_amount || 0).toLocaleString("en-IN")} 8% fee)
              </div>
              <div style={{ color: "#10b981", fontSize: "0.95rem", fontWeight: 700 }}>
                ₹{Number(payment.artist_amount).toLocaleString("en-IN")}
              </div>
            </div>
          )}
        </div>

        {/* Participating Artist's Own Allocated Share & Payout Status */}
        {booking.my_payout && (
          <div
            style={{
              marginTop: "14px",
              background: "rgba(255, 87, 34, 0.08)",
              border: "1px solid rgba(255, 87, 34, 0.3)",
              borderRadius: "10px",
              padding: "14px 16px",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexWrap: "wrap",
              gap: "12px",
            }}
          >
            <div>
              <div style={{ fontSize: "0.75rem", color: "#FF5722", fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.4px" }}>
                Your Allocated Share (Equal Split from 92% Pool)
              </div>
              <div style={{ color: "#fff", fontSize: "1.25rem", fontWeight: 800, marginTop: "2px" }}>
                ₹{Number(booking.my_payout.allocated_amount).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
              </div>
            </div>
            <div style={{ textAlign: "right" }}>
              <div style={{ fontSize: "0.75rem", color: "#9ca3af", marginBottom: "4px" }}>
                Artist Payout Status
              </div>
              <span
                style={{
                  display: "inline-block",
                  padding: "4px 12px",
                  borderRadius: "999px",
                  fontSize: "0.78rem",
                  fontWeight: 700,
                  color:
                    booking.my_payout.payout_status === "paid"
                      ? "#10b981"
                      : booking.my_payout.payout_status === "failed"
                        ? "#ef4444"
                        : "#f59e0b",
                  background:
                    booking.my_payout.payout_status === "paid"
                      ? "rgba(16, 185, 129, 0.15)"
                      : booking.my_payout.payout_status === "failed"
                        ? "rgba(239, 68, 68, 0.15)"
                        : "rgba(245, 158, 11, 0.15)",
                }}
              >
                Payout: {booking.my_payout.payout_status_display || booking.my_payout.payout_status}
              </span>
            </div>
          </div>
        )}

        {/* Team Owner: Full Participating Artist Share Distribution */}
        {permissions.is_owner && Array.isArray(booking.artist_payouts) && booking.artist_payouts.length > 0 && (
          <div style={{ marginTop: "16px" }}>
            <div style={{ fontSize: "0.82rem", color: "#9ca3af", fontWeight: 600, marginBottom: "10px" }}>
              Artist Share Distribution ({booking.artist_payouts.length} Participating {booking.artist_payouts.length === 1 ? "Artist" : "Artists"})
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
              {booking.artist_payouts.map((ap) => (
                <div
                  key={ap.id || ap.artist_id}
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    flexWrap: "wrap",
                    gap: "10px",
                    background: "#121212",
                    border: "1px solid #242424",
                    borderRadius: "8px",
                    padding: "10px 14px",
                  }}
                >
                  <div>
                    <span style={{ color: "#fff", fontWeight: 600, fontSize: "0.9rem" }}>
                      {ap.stage_name}
                    </span>
                    {ap.is_owner && (
                      <span style={{ color: "#FF5722", fontSize: "0.74rem", fontWeight: 700, marginLeft: "6px" }}>
                        (Owner)
                      </span>
                    )}
                    {ap.category && (
                      <span style={{ color: "#888", fontSize: "0.8rem", marginLeft: "8px" }}>
                        • {ap.category}
                      </span>
                    )}
                  </div>
                  <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
                    <span style={{ color: "#10b981", fontWeight: 700, fontSize: "0.95rem" }}>
                      ₹{Number(ap.allocated_amount).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                    </span>
                    <span
                      style={{
                        fontSize: "0.75rem",
                        fontWeight: 700,
                        padding: "3px 9px",
                        borderRadius: "999px",
                        color:
                          ap.payout_status === "paid"
                            ? "#10b981"
                            : ap.payout_status === "cancelled"
                              ? "#9ca3af"
                              : "#f59e0b",
                        background:
                          ap.payout_status === "paid"
                            ? "rgba(16, 185, 129, 0.14)"
                            : ap.payout_status === "cancelled"
                              ? "rgba(156, 163, 175, 0.14)"
                              : "rgba(245, 158, 11, 0.14)",
                      }}
                    >
                      Payout: {ap.payout_status_display || ap.payout_status}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* SECTION: CANCELLATION & REFUND MANAGEMENT */}
      {(booking.cancellation || permissions.can_owner_cancel || permissions.can_retry_refund) && (
        <div
          className="collab-members-card"
          style={{
            background: "#181818",
            border: "1px solid #2a2a2a",
            borderRadius: "12px",
            padding: "22px",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px", marginBottom: "14px" }}>
            <h3 className="collab-members-card-title" style={{ margin: 0 }}>
              <AlertTriangle size={18} color="#FF5722" />
              <span>Cancellation & Refund Management</span>
            </h3>
            {booking.cancellation && (
              <span
                style={{
                  fontSize: "0.76rem",
                  fontWeight: 700,
                  padding: "3px 10px",
                  borderRadius: "999px",
                  color:
                    booking.cancellation.status === "approved"
                      ? "#10b981"
                      : booking.cancellation.status === "rejected"
                        ? "#ef4444"
                        : "#f59e0b",
                  background:
                    booking.cancellation.status === "approved"
                      ? "rgba(16, 185, 129, 0.14)"
                      : booking.cancellation.status === "rejected"
                        ? "rgba(239, 68, 68, 0.14)"
                        : "rgba(245, 158, 11, 0.14)",
                }}
              >
                {booking.cancellation.status_display || booking.cancellation.status}
              </span>
            )}
          </div>

          {cancelActionMsg && (
            <div style={{ background: "rgba(16, 185, 129, 0.12)", border: "1px solid rgba(16, 185, 129, 0.3)", color: "#10b981", padding: "10px 12px", borderRadius: "8px", fontSize: "0.84rem", marginBottom: "12px" }}>
              {cancelActionMsg}
            </div>
          )}
          {cancelActionErr && (
            <div style={{ background: "rgba(239, 68, 68, 0.12)", border: "1px solid rgba(239, 68, 68, 0.3)", color: "#f87171", padding: "10px 12px", borderRadius: "8px", fontSize: "0.84rem", marginBottom: "12px" }}>
              {cancelActionErr}
            </div>
          )}

          {booking.cancellation && (
            <div style={{ background: "#121212", border: "1px solid #242424", borderRadius: "10px", padding: "14px 16px", fontSize: "0.85rem", color: "#ccc", display: "flex", flexDirection: "column", gap: "8px", marginBottom: "14px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "8px" }}>
                <span style={{ color: "#888" }}>Requested By:</span>
                <strong style={{ color: "#fff", textTransform: "capitalize" }}>{booking.cancellation.cancelled_by} ({booking.cancellation.requested_by_name})</strong>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "8px" }}>
                <span style={{ color: "#888" }}>Policy Applied:</span>
                <span>{booking.cancellation.policy_applied}</span>
              </div>
              {Number(booking.cancellation.paid_amount) > 0 && (
                <>
                  <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "8px" }}>
                    <span style={{ color: "#888" }}>Customer Refund ({booking.cancellation.refund_percentage}%):</span>
                    <strong style={{ color: "#FF5722" }}>₹{Number(booking.cancellation.refund_amount).toLocaleString("en-IN")}</strong>
                  </div>
                  <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "8px" }}>
                    <span style={{ color: "#888" }}>Retained Artist Pool (92% of retained):</span>
                    <span>₹{Number(booking.cancellation.artist_payout).toLocaleString("en-IN")}</span>
                  </div>
                </>
              )}
              {booking.cancellation.reason && (
                <div style={{ borderTop: "1px solid #242424", paddingTop: "8px" }}>
                  <span style={{ color: "#888" }}>Reason: </span>
                  <span style={{ color: "#e5e5e5" }}>{booking.cancellation.reason}</span>
                </div>
              )}
              {booking.cancellation.refund && (
                <div style={{ borderTop: "1px solid #242424", paddingTop: "8px", display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "8px" }}>
                  <span style={{ color: "#888" }}>Gateway Refund ({booking.cancellation.refund.razorpay_refund_id || "Pending ID"}):</span>
                  <strong style={{ color: booking.cancellation.refund.status === "processed" ? "#4ade80" : booking.cancellation.refund.status === "failed" ? "#f87171" : "#f59e0b" }}>
                    {booking.cancellation.refund.status.toUpperCase()}
                  </strong>
                </div>
              )}
            </div>
          )}

          {permissions.can_review_cancellation && (
            <div style={{ background: "#141416", border: "1px solid #2e2e32", borderRadius: "10px", padding: "14px", marginBottom: "12px" }}>
              <div style={{ fontSize: "0.86rem", fontWeight: 600, color: "#f59e0b", marginBottom: "8px" }}>
                Customer Cancellation Request Pending Owner Review
              </div>
              <input
                type="text"
                value={decisionNote}
                onChange={(e) => setDecisionNote(e.target.value)}
                placeholder="Optional decision note for the customer..."
                style={{
                  width: "100%",
                  background: "#101012",
                  border: "1px solid #333",
                  borderRadius: "8px",
                  color: "#eee",
                  padding: "8px 10px",
                  fontSize: "0.84rem",
                  marginBottom: "10px",
                  boxSizing: "border-box",
                }}
              />
              <div style={{ display: "flex", gap: "10px", flexWrap: "wrap" }}>
                <button
                  type="button"
                  className="collab-btn-primary"
                  style={{ background: "#10b981", borderColor: "#10b981", padding: "8px 16px" }}
                  disabled={cancelActionLoading}
                  onClick={() => handleReviewCancellation("approve")}
                >
                  <Check size={14} />
                  <span>{cancelActionLoading ? "Processing..." : "Approve Cancellation & Refund"}</span>
                </button>
                <button
                  type="button"
                  className="collab-btn-secondary"
                  style={{ color: "#ef4444", borderColor: "#ef4444", padding: "8px 16px" }}
                  disabled={cancelActionLoading}
                  onClick={() => handleReviewCancellation("reject")}
                >
                  <X size={14} />
                  <span>Decline Request</span>
                </button>
              </div>
            </div>
          )}

          <div style={{ display: "flex", gap: "10px", flexWrap: "wrap", alignItems: "center" }}>
            {permissions.can_retry_refund && (
              <button
                type="button"
                className="collab-btn-primary"
                style={{ padding: "8px 16px" }}
                disabled={cancelActionLoading}
                onClick={handleRetryRefund}
              >
                <RotateCcw size={14} />
                <span>{cancelActionLoading ? "Retrying..." : "Retry Failed Refund"}</span>
              </button>
            )}

            {permissions.can_owner_cancel && !ownerCancelOpen && (
              <button
                type="button"
                className="collab-btn-secondary"
                style={{ color: "#ef4444", borderColor: "#ef4444", padding: "8px 16px" }}
                onClick={() => setOwnerCancelOpen(true)}
              >
                <X size={14} />
                <span>Cancel Booking (100% Refund)</span>
              </button>
            )}
          </div>

          {permissions.can_owner_cancel && ownerCancelOpen && (
            <div style={{ marginTop: "12px", background: "#141416", border: "1px solid #333", borderRadius: "10px", padding: "14px" }}>
              <div style={{ fontSize: "0.84rem", color: "#ccc", marginBottom: "8px" }}>
                Cancelling as Team Owner issues a <strong>100% refund</strong> if customer payment was captured.
              </div>
              <textarea
                rows={2}
                value={ownerCancelReason}
                onChange={(e) => setOwnerCancelReason(e.target.value)}
                placeholder="Reason for team cancellation..."
                style={{
                  width: "100%",
                  background: "#101012",
                  border: "1px solid #333",
                  borderRadius: "8px",
                  color: "#eee",
                  padding: "8px 10px",
                  fontSize: "0.84rem",
                  marginBottom: "10px",
                  boxSizing: "border-box",
                }}
              />
              <div style={{ display: "flex", gap: "10px" }}>
                <button
                  type="button"
                  className="collab-btn-primary"
                  style={{ background: "#ef4444", borderColor: "#ef4444", padding: "7px 14px" }}
                  disabled={cancelActionLoading}
                  onClick={handleOwnerCancelSubmit}
                >
                  {cancelActionLoading ? "Cancelling..." : "Confirm Owner Cancellation"}
                </button>
                <button
                  type="button"
                  className="collab-btn-secondary"
                  style={{ padding: "7px 14px" }}
                  disabled={cancelActionLoading}
                  onClick={() => setOwnerCancelOpen(false)}
                >
                  Keep Booking
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* SECTION 5: BOOKING PROGRESS TIMELINE */}
      <div
        className="collab-members-card"
        style={{
          background: "#181818",
          border: "1px solid #2a2a2a",
          borderRadius: "12px",
          padding: "22px",
        }}
      >
        <h3 className="collab-members-card-title" style={{ margin: "0 0 18px" }}>
          <Calendar size={18} color="#FF5722" />
          <span>Booking Progress Timeline</span>
        </h3>

        <div style={{ display: "flex", flexDirection: "column", gap: "14px" }}>
          {timelineSteps.map((step, index) => {
            const dotColor =
              step.state === "completed"
                ? "#10b981"
                : step.state === "current"
                  ? "#FF5722"
                  : step.state === "declined"
                    ? "#ef4444"
                    : "#52525b";

            return (
              <div
                key={step.key}
                style={{
                  display: "flex",
                  gap: "14px",
                  alignItems: "flex-start",
                  opacity: step.state === "skipped" ? 0.5 : 1,
                }}
              >
                <div
                  style={{
                    display: "flex",
                    flexDirection: "column",
                    alignItems: "center",
                    paddingTop: "3px",
                  }}
                >
                  <div
                    style={{
                      width: "14px",
                      height: "14px",
                      borderRadius: "50%",
                      background: step.state === "upcoming" || step.state === "skipped" ? "#27272a" : dotColor,
                      border: `2px solid ${dotColor}`,
                      boxShadow:
                        step.state === "current"
                          ? "0 0 8px rgba(255, 87, 34, 0.55)"
                          : "none",
                    }}
                  />
                  {index < timelineSteps.length - 1 && (
                    <div
                      style={{
                        width: "2px",
                        height: "28px",
                        background:
                          step.state === "completed" ? "rgba(16, 185, 129, 0.4)" : "#27272a",
                        marginTop: "4px",
                      }}
                    />
                  )}
                </div>

                <div style={{ flex: 1, paddingBottom: "4px" }}>
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      flexWrap: "wrap",
                      gap: "8px",
                    }}
                  >
                    <span
                      style={{
                        color:
                          step.state === "upcoming" || step.state === "skipped"
                            ? "#a1a1aa"
                            : "#fff",
                        fontWeight: 700,
                        fontSize: "0.92rem",
                      }}
                    >
                      {step.title}
                    </span>
                    {step.timestamp && (
                      <span style={{ fontSize: "0.78rem", color: "#9ca3af" }}>
                        {step.timestamp}
                      </span>
                    )}
                  </div>
                  {step.detail && (
                    <div style={{ fontSize: "0.82rem", color: "#a1a1aa", marginTop: "3px" }}>
                      {step.detail}
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
