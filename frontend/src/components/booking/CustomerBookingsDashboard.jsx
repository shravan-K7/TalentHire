import { useState, useMemo, useRef, useEffect } from "react";
import gsap from "gsap";
import { Users, Star } from "lucide-react";
import PaymentCountdown from "./PaymentCountdown";
import EventCountdown from "./EventCountdown";
import { checkBookingExpiry, submitBookingReview } from "../../services/authService";
import "../../css/MyBookingsDashboard.css";

// Dynamic dark palette for artist initials fallback (deterministic hash by artist name/ID)
const AVATAR_PALETTE = [
  "#2B3A4E",
  "#3D2B56",
  "#562B2B",
  "#1F4242",
  "#2D4222",
  "#3E2723",
  "#263238",
  "#443525",
  "#1A365D",
  "#4A1D6D",
];

// Extract initials dynamically from real artist name
function getArtistInitials(artistName) {
  if (!artistName || typeof artistName !== "string") return "TH";
  const cleaned = artistName.trim().replace(/\s*\([^)]*\)/, "");
  const parts = cleaned.split(/\s+/).filter(Boolean);
  if (parts.length >= 2) {
    return (parts[0][0] + parts[1][0]).toUpperCase();
  }
  if (parts.length === 1) {
    const word = parts[0];
    const capMatches = word.match(/[A-Z]/g);
    if (capMatches && capMatches.length >= 2) {
      return (capMatches[0] + capMatches[1]).toUpperCase();
    }
    return word.substring(0, 2).toUpperCase();
  }
  return "TH";
}

// Generate deterministic avatar background from artist name / ID
function getAvatarBg(artistName = "", id = 0) {
  let hash = Number(id) || 0;
  const str = String(artistName || "");
  for (let i = 0; i < str.length; i++) {
    hash = (hash << 5) - hash + str.charCodeAt(i);
    hash |= 0;
  }
  return AVATAR_PALETTE[Math.abs(hash) % AVATAR_PALETTE.length];
}

// Format real database booking ID
function formatBookingId(id) {
  if (!id) return "";
  return `#TH-${id}`;
}

// Clean and format real category name
function formatCategory(categoryName) {
  if (!categoryName) return "";
  return String(categoryName).trim();
}

// Format actual event date and time from backend values
function formatEventDateTime(eventDateStr, eventDateIso) {
  if (!eventDateStr && !eventDateIso) {
    return { date: "Date TBD", time: "", full: "Date TBD" };
  }
  try {
    const d = new Date(eventDateIso || eventDateStr);
    if (!isNaN(d.getTime())) {
      const datePart = d.toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
        year: "numeric",
      });
      const timePart = d.toLocaleTimeString("en-US", {
        hour: "numeric",
        minute: "2-digit",
        hour12: true,
      });
      return {
        date: datePart,
        time: timePart,
        full: `${datePart} · ${timePart}`,
      };
    }
  } catch {
    // fallback
  }

  if (eventDateStr && typeof eventDateStr === "string") {
    const parts = eventDateStr.split(/\s+(\d{1,2}:\d{2}\s*(?:AM|PM|am|pm)?)/i);
    if (parts.length >= 2) {
      const datePart = parts[0].trim();
      let timePart = parts[1].trim().replace(/^0(\d:)/, "$1");
      return {
        date: datePart,
        time: timePart,
        full: `${datePart} · ${timePart}`,
      };
    }
    return { date: eventDateStr, time: "", full: eventDateStr };
  }

  return { date: "Date TBD", time: "", full: "Date TBD" };
}

function isSameDay(date1, date2) {
  return (
    date1.getFullYear() === date2.getFullYear() &&
    date1.getMonth() === date2.getMonth() &&
    date1.getDate() === date2.getDate()
  );
}

function checkIsEventToday(booking) {
  try {
    const today = new Date();
    if (booking.event_date_iso) {
      const d = new Date(booking.event_date_iso);
      if (!isNaN(d.getTime()) && isSameDay(d, today)) return true;
    }
    if (booking.event_date) {
      const d = new Date(booking.event_date);
      if (!isNaN(d.getTime()) && isSameDay(d, today)) return true;
    }
  } catch {
    // ignore
  }
  return false;
}

// Calculate real remaining time from actual backend expiry timestamp
function formatReservationCountdown(expiresAtIso) {
  if (!expiresAtIso) return null;
  const expires = new Date(expiresAtIso).getTime();
  if (isNaN(expires)) return null;
  const now = Date.now();
  const diffMs = expires - now;
  if (diffMs <= 0) return "Reservation Expired";
  const totalSec = Math.floor(diffMs / 1000);
  const hours = Math.floor(totalSec / 3600);
  const mins = Math.floor((totalSec % 3600) / 60);
  if (hours > 0) return `Expires in ${hours}h ${mins}m`;
  return `Expires in ${mins}m`;
}

/**
 * Resolves the payment / booking amount to display according to strict business rules:
 * 1. Payment Successful: Display the actual amount from payment.amount.
 * 2. Artist Accepted but Payment Pending: Display agreed_price as the payable booking amount
 *    strictly when booking status is 'accepted', payment is not completed, and agreed_price is valid positive amount.
 * 3. Ineligible booking states (pending approval, rejected, cancelled, expired, etc.): Do NOT present agreed_price.
 * 4. Payment Not Initiated and No Agreed Price: Display "Amount not available".
 * 5. Never use customer_budget as a paid amount or confirmed payable amount.
 */
function getBookingPaymentAmount(booking) {
  if (!booking) {
    return {
      hasAmount: false,
      amount: null,
      formatted: "Amount not available",
      paidText: "Amount not available",
    };
  }

  const paymentStatus = (booking.payment?.status || "").toLowerCase();
  const isPaid =
    paymentStatus === "success" ||
    paymentStatus === "paid" ||
    paymentStatus === "completed";

  // 1. Payment Successful: Display the actual amount from payment.amount
  if (isPaid) {
    const rawPaymentAmt = booking.payment?.amount;
    if (
      rawPaymentAmt !== undefined &&
      rawPaymentAmt !== null &&
      rawPaymentAmt !== "" &&
      !isNaN(Number(rawPaymentAmt))
    ) {
      const num = Number(rawPaymentAmt);
      return {
        hasAmount: true,
        amount: num,
        formatted: `₹${num.toLocaleString("en-IN")}`,
        paidText: `Paid: ₹${num.toLocaleString("en-IN")}`,
      };
    }
    // Payment marked success but amount missing from payment record
    return {
      hasAmount: false,
      amount: null,
      formatted: "Amount not available",
      paidText: "Amount not available",
    };
  }

  // 2. Artist Accepted but Payment Pending:
  // Only display booking.agreed_price as the payable amount when:
  // - Booking status is 'accepted'
  // - Payment has not been successfully completed (!isPaid)
  // - agreed_price is a valid positive amount (> 0)
  const status = (booking.status || "").toLowerCase();
  if (status === "accepted" && !isPaid) {
    const rawAgreed = booking.agreed_price;
    if (
      rawAgreed !== undefined &&
      rawAgreed !== null &&
      rawAgreed !== "" &&
      !isNaN(Number(rawAgreed))
    ) {
      const num = Number(rawAgreed);
      if (num > 0) {
        return {
          hasAmount: true,
          amount: num,
          formatted: `₹${num.toLocaleString("en-IN")}`,
          paidText: `₹${num.toLocaleString("en-IN")}`,
        };
      }
    }
  }

  // 3. For pending approval, rejected, cancelled, expired or other ineligible booking states,
  // do not present agreed_price as a payable amount. Display "Amount not available".
  // 4. Never use customer_budget.
  return {
    hasAmount: false,
    amount: null,
    formatted: "Amount not available",
    paidText: "Amount not available",
  };
}

// Dynamically compute booking card display state strictly from real database fields
function computeBookingState(booking) {
  const status = (booking.status || "pending").toLowerCase();
  const paymentStatus = (booking.payment?.status || "").toLowerCase();
  const isPaid =
    paymentStatus === "success" ||
    paymentStatus === "paid" ||
    paymentStatus === "completed";
  const isToday = checkIsEventToday(booking);
  const paymentInfo = getBookingPaymentAmount(booking);

  // 1. Cancelled / Rejected / Expired / Unavailable
  if (
    status === "cancelled" ||
    status === "rejected" ||
    status === "expired" ||
    status === "unavailable"
  ) {
    let label = "Cancelled";
    if (status === "rejected") label = "Artist Declined";
    else if (status === "expired") label = "Payment Expired";
    else if (status === "unavailable") label = "Date Unavailable";

    return {
      type: "cancelled",
      badgeText: status === "rejected" ? "Rejected" : status === "expired" ? "Expired" : "Cancelled",
      badgeClass: status === "expired" ? "expired" : "cancelled",
      amountOrSubtext: label,
      progressPercent: 33.33,
      steps: [
        { label: "Request Sent", state: "completed" },
        { label, state: "cancelled" },
        { label: "Payment", state: "upcoming" },
        { label: "Event & Complete", state: "upcoming" },
      ],
    };
  }

  // 2. Pending Approval
  if (status === "pending") {
    const countdown = formatReservationCountdown(booking.expires_at);
    // Rule 3: Payment not initiated and no agreed price -> "Amount not available" (or countdown if reservation active)
    return {
      type: "pending",
      badgeText: "Pending Approval",
      badgeClass: "pending",
      amountOrSubtext: countdown || (paymentInfo.hasAmount ? paymentInfo.formatted : "Amount not available"),
      isAmount: !countdown && paymentInfo.hasAmount,
      progressPercent: 33.33,
      steps: [
        { label: "Request Sent", state: "completed" },
        { label: "Artist Approval", state: "current" },
        { label: "Payment", state: "upcoming" },
        { label: "Event & Complete", state: "upcoming" },
      ],
    };
  }

  // 3. Completed
  if (status === "completed") {
    const dt = formatEventDateTime(booking.event_date, booking.event_date_iso);
    const subtext =
      dt.date && dt.date !== "Date TBD"
        ? `Completed on ${dt.date}`
        : paymentInfo.hasAmount
          ? paymentInfo.paidText
          : "Completed";

    return {
      type: "completed",
      badgeText: "Completed",
      badgeClass: "completed",
      amountOrSubtext: subtext,
      progressPercent: 100,
      steps: [
        { label: "Request Sent", state: "completed" },
        { label: "Accepted by Artist", state: "completed" },
        { label: "Payment Completed", state: "completed" },
        { label: "Completed", state: "completed" },
      ],
    };
  }

  // 4. Accepted by Artist
  if (status === "accepted") {
    // 4A. Unpaid / Awaiting Payment
    // Rule 2: Artist Accepted but Payment Pending -> Display agreed_price as payable amount
    // Rule 3: If no agreed price -> Display "Amount not available"
    // Rule 4: Never use customer_budget
    if (!isPaid) {
      return {
        type: "awaiting_payment",
        badgeText: "Awaiting Payment",
        badgeClass: "awaiting_payment",
        amountOrSubtext: paymentInfo.hasAmount
          ? paymentInfo.formatted
          : "Amount not available",
        isAmount: paymentInfo.hasAmount,
        progressPercent: 66.66,
        steps: [
          { label: "Request Sent", state: "completed" },
          { label: "Accepted by Artist", state: "completed" },
          { label: "Payment", state: "current" },
          { label: "Event & Complete", state: "upcoming" },
        ],
      };
    }

    // 4B. Paid & Event is Today (In Progress)
    if (isToday || status === "in_progress") {
      const dt = formatEventDateTime(booking.event_date, booking.event_date_iso);
      return {
        type: "in_progress",
        badgeText: "In Progress",
        badgeClass: "in_progress",
        amountOrSubtext: dt.time ? `Starts at ${dt.time}` : "Event Today",
        progressPercent: 100,
        steps: [
          { label: "Request Sent", state: "completed" },
          { label: "Accepted by Artist", state: "completed" },
          { label: "Payment Completed", state: "completed" },
          { label: "Event Today", state: "current" },
        ],
      };
    }

    // 4C. Paid & Future Event (Confirmed)
    // Rule 1: Payment Successful -> Display actual amount from payment.amount
    // Rule 3: If payment amount not available -> "Amount not available"
    // Rule 4: Never use customer_budget
    return {
      type: "confirmed",
      badgeText: "Confirmed",
      badgeClass: "confirmed",
      amountOrSubtext: paymentInfo.hasAmount
        ? paymentInfo.paidText
        : "Amount not available",
      isAmount: false,
      progressPercent: 100,
      steps: [
        { label: "Request Sent", state: "completed" },
        { label: "Accepted by Artist", state: "completed" },
        { label: "Payment Completed", state: "completed" },
        { label: "Event & Complete", state: "current" },
      ],
    };
  }

  // 5. In Progress direct status
  if (status === "in_progress") {
    const dt = formatEventDateTime(booking.event_date, booking.event_date_iso);
    return {
      type: "in_progress",
      badgeText: "In Progress",
      badgeClass: "in_progress",
      amountOrSubtext: dt.time ? `Starts at ${dt.time}` : "Event In Progress",
      progressPercent: 100,
      steps: [
        { label: "Request Sent", state: "completed" },
        { label: "Accepted by Artist", state: "completed" },
        { label: "Payment Completed", state: "completed" },
        { label: "Event Today", state: "current" },
      ],
    };
  }

  // Fallback for any unexpected status
  return {
    type: "pending",
    badgeText: status.charAt(0).toUpperCase() + status.slice(1),
    badgeClass: "pending",
    amountOrSubtext: paymentInfo.hasAmount ? paymentInfo.formatted : "Amount not available",
    isAmount: paymentInfo.hasAmount,
    progressPercent: 33.33,
    steps: [
      { label: "Request Sent", state: "completed" },
      { label: "Artist Review", state: "current" },
      { label: "Payment", state: "upcoming" },
      { label: "Event & Complete", state: "upcoming" },
    ],
  };
}

function AwaitingPaymentAction({
  booking,
  paymentLoadingId,
  onPayNow,
  onViewDetails,
  onRefresh,
}) {
  const [expiredTriggered, setExpiredTriggered] = useState(false);
  const deadline = booking.payment_deadline || booking.expires_at;
  const isPastDeadline = Boolean(deadline) && new Date(deadline).getTime() <= Date.now();
  const isExpired = booking.status === "expired" || isPastDeadline || expiredTriggered;

  const handleExpire = () => {
    setExpiredTriggered(true);
    if (booking?.id) {
      checkBookingExpiry(booking.id).finally(() => {
        if (onRefresh) onRefresh();
      });
    }
  };

  return (
    <>
      <PaymentCountdown
        deadlineIso={booking.payment_deadline || booking.expires_at}
        isExpired={isExpired}
        variant="compact"
        onExpire={handleExpire}
      />
      {isExpired ? (
        <button
          type="button"
          className="th-btn-act expired disabled"
          disabled
          aria-disabled="true"
        >
          Payment Expired
        </button>
      ) : (
        <button
          type="button"
          className="th-btn-act primary"
          onClick={() => onPayNow && onPayNow(booking)}
          disabled={paymentLoadingId === booking.id}
        >
          {paymentLoadingId === booking.id ? "Processing..." : "Pay Now"}
        </button>
      )}
      <button
        type="button"
        className="th-btn-act secondary"
        onClick={() => onViewDetails && onViewDetails(booking)}
      >
        View Details
      </button>
    </>
  );
}

// Compute display states for Collaboration Team Bookings
function computeTeamBookingState(b) {
  const status = (b.status || "").toLowerCase();

  if (["cancelled", "rejected", "expired"].includes(status)) {
    let label = "Cancelled";
    if (status === "rejected") label = "Team Declined";
    else if (status === "expired") label = "Payment Expired";

    return {
      type: "cancelled",
      badgeText:
        status === "rejected"
          ? "Rejected"
          : status === "expired"
            ? "Expired"
            : "Cancelled",
      badgeClass: status === "expired" ? "expired" : "cancelled",
      progressPercent: 33.33,
      steps: [
        { label: "Request Sent", state: "completed" },
        { label, state: "cancelled" },
        { label: "Payment", state: "upcoming" },
        { label: "Event & Complete", state: "upcoming" },
      ],
    };
  }

  if (status === "pending_owner_review") {
    return {
      type: "pending",
      badgeText: "Pending Owner Review",
      badgeClass: "pending",
      progressPercent: 25,
      steps: [
        { label: "Request Sent", state: "completed" },
        { label: "Owner Review", state: "current" },
        { label: "Payment", state: "upcoming" },
        { label: "Event & Complete", state: "upcoming" },
      ],
    };
  }

  if (status === "pending_member_confirmations") {
    return {
      type: "pending",
      badgeText: "Member Confirmations",
      badgeClass: "pending",
      progressPercent: 50,
      steps: [
        { label: "Owner Approved", state: "completed" },
        { label: "Member Confirmations", state: "current" },
        { label: "Payment", state: "upcoming" },
        { label: "Event & Complete", state: "upcoming" },
      ],
    };
  }

  if (status === "awaiting_payment") {
    return {
      type: "awaiting_payment",
      badgeText: "Awaiting Payment",
      badgeClass: "awaiting_payment",
      progressPercent: 75,
      steps: [
        { label: "Team Approved", state: "completed" },
        { label: "Members Confirmed", state: "completed" },
        { label: "Payment", state: "current" },
        { label: "Event & Complete", state: "upcoming" },
      ],
    };
  }

  if (status === "confirmed") {
    return {
      type: "confirmed",
      badgeText: "Confirmed",
      badgeClass: "confirmed",
      progressPercent: 100,
      steps: [
        { label: "Team Approved", state: "completed" },
        { label: "Members Confirmed", state: "completed" },
        { label: "Payment Completed", state: "completed" },
        { label: "Event & Complete", state: "current" },
      ],
    };
  }

  if (status === "completed") {
    return {
      type: "completed",
      badgeText: "Completed",
      badgeClass: "completed",
      progressPercent: 100,
      steps: [
        { label: "Team Approved", state: "completed" },
        { label: "Members Confirmed", state: "completed" },
        { label: "Payment Completed", state: "completed" },
        { label: "Completed", state: "completed" },
      ],
    };
  }

  return {
    type: "pending",
    badgeText: status
      ? status.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())
      : "Pending",
    badgeClass: "pending",
    progressPercent: 33.33,
    steps: [
      { label: "Request Sent", state: "completed" },
      { label: "Team Review", state: "current" },
      { label: "Payment", state: "upcoming" },
      { label: "Event & Complete", state: "upcoming" },
    ],
  };
}

// Categorize any booking into the 4 unified filters: 'upcoming', 'completed', 'cancelled'
function getBookingCategory(b) {
  const status = (b.status || "").toLowerCase();
  if (b.is_team_booking) {
    if (status === "completed") return "completed";
    if (["cancelled", "rejected", "expired"].includes(status)) return "cancelled";
    return "upcoming";
  }
  if (status === "completed") return "completed";
  if (["cancelled", "rejected", "expired", "unavailable"].includes(status)) return "cancelled";
  return "upcoming";
}

// Dedicated Team Booking Card matching .th-booking-card design
function TeamBookingCard({
  booking,
  onViewDetails,
  onPayTeamBooking,
  onCancelTeamBooking,
  paymentLoadingId,
  onRefresh,
}) {
  const state = computeTeamBookingState(booking);
  const teamName = booking.team?.name || "Collaboration Team";
  const initials = getArtistInitials(teamName);
  const avatarBg = getAvatarBg(teamName, booking.team?.id || booking.id);
  const formattedDate = formatEventDateTime(
    booking.event?.date_display || booking.event?.date,
    booking.event?.date,
  );
  const packageName = booking.package?.name || "Performance Package";
  const artistCount =
    booking.participating_members?.length ||
    booking.member_confirmations?.length ||
    0;
  const venue = booking.event?.venue;
  const address = booking.event?.address;
  const locationStr = venue
    ? `${venue}${address ? `, ${address}` : ""}`
    : address || "Location not provided";

  const totalAmount = booking.package?.price || booking.total_price || 0;
  const paymentStatus = (booking.payment?.status || "").toLowerCase();
  const isPaid =
    paymentStatus === "success" ||
    paymentStatus === "paid" ||
    paymentStatus === "completed";

  const isAwaitingPayment =
    (booking.status || "").toUpperCase() === "AWAITING_PAYMENT";
  const isPending =
    booking.status === "PENDING_OWNER_REVIEW" ||
    booking.status === "PENDING_MEMBER_CONFIRMATIONS";
  const isConfirmed = booking.status === "CONFIRMED";

  return (
    <div className="th-booking-card">
      {/* LEFT SECTION – Team and Package Details */}
      <div className="th-card-left">
        <div
          className="th-artist-avatar-box"
          style={{ backgroundColor: avatarBg }}
        >
          {booking.team?.logo || booking.team?.banner_image ? (
            <img
              src={booking.team.logo || booking.team.banner_image}
              alt={teamName}
              className="th-artist-avatar-img"
            />
          ) : (
            <span className="th-artist-avatar-initials">{initials}</span>
          )}
        </div>

        <div className="th-artist-info">
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: "8px",
              flexWrap: "wrap",
              marginBottom: "2px",
            }}
          >
            <span className="th-booking-code">Booking #TB-{booking.id}</span>
            <span className="th-team-booking-pill">
              <Users size={11} /> Team Booking
            </span>
          </div>

          <div className="th-artist-name-row">
            <span className="th-artist-name">{teamName}</span>
          </div>

          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: "12px",
              flexWrap: "wrap",
              margin: "3px 0 5px",
            }}
          >
            <span className="th-team-package-tag">
              Package: <strong>{packageName}</strong>
            </span>
            <span className="th-team-artists-count">
              <Users size={12} /> {artistCount} {artistCount === 1 ? "Artist" : "Artists"}
            </span>
          </div>

          <span className="th-event-datetime">{formattedDate.full}</span>
          <span className="th-event-location">{locationStr}</span>
        </div>
      </div>

      {/* MIDDLE SECTION – Booking Progress Tracker */}
      <div className="th-card-middle">
        <div className="th-tracker-container">
          <div className="th-tracker-track-wrap">
            <div className="th-tracker-line-container">
              <div className="th-tracker-bg-line" />
              <div
                className="th-tracker-fill-line"
                data-percent={state.progressPercent}
                style={{ width: `${state.progressPercent}%` }}
              />
            </div>

            <div className="th-tracker-nodes-row">
              {state.steps.map((step, idx) => (
                <div key={idx} className="th-tracker-node-box">
                  <div
                    className={`th-tracker-circle ${step.state}`}
                    title={`${step.label} (${step.state})`}
                  >
                    {step.state === "current" && (
                      <div className="th-tracker-circle-inner-dot" />
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="th-tracker-labels-row">
            {state.steps.map((step, idx) => (
              <span
                key={idx}
                className={`th-tracker-label ${
                  step.state === "current"
                    ? "active"
                    : step.state === "completed"
                      ? "done"
                      : ""
                }`}
              >
                {step.label}
              </span>
            ))}
          </div>
        </div>
      </div>

      {/* RIGHT SECTION – Status, Amount, and Actions */}
      <div className="th-card-right">
        <div className="th-status-badge-wrap">
          <span className={`th-status-badge ${state.badgeClass}`}>
            {state.badgeText}
          </span>
        </div>

        <div className="th-card-amount-large">
          ₹{Number(totalAmount).toLocaleString("en-IN")}
        </div>

        <div
          className="th-card-meta-text"
          style={{
            fontSize: "0.82rem",
            fontWeight: 600,
            color: isPaid ? "#00E676" : isAwaitingPayment ? "#FF9800" : "#8E8E93",
          }}
        >
          {isPaid
            ? "● Paid in Full"
            : isAwaitingPayment
              ? "● Payment Due"
              : "● Payment Pending"}
        </div>

        <div className="th-actions-stack">
          {/* Awaiting Payment actions */}
          {isAwaitingPayment && (
            <>
              {booking.payment_deadline && (
                <PaymentCountdown
                  deadlineIso={booking.payment_deadline}
                  variant="compact"
                  onExpire={() => onRefresh && onRefresh()}
                />
              )}
              <button
                type="button"
                className="th-btn-act primary"
                onClick={() => onPayTeamBooking && onPayTeamBooking(booking)}
                disabled={paymentLoadingId === `tb-${booking.id}`}
              >
                {paymentLoadingId === `tb-${booking.id}`
                  ? "Processing..."
                  : "Pay Now"}
              </button>
              <button
                type="button"
                className="th-btn-act secondary"
                onClick={() => onViewDetails && onViewDetails(booking)}
              >
                View Details
              </button>
              <button
                type="button"
                className="th-btn-act danger"
                onClick={() =>
                  onCancelTeamBooking && onCancelTeamBooking(booking)
                }
              >
                Cancel Booking
              </button>
            </>
          )}

          {/* Pending Review actions */}
          {isPending && (
            <>
              <button
                type="button"
                className="th-btn-act secondary"
                onClick={() => onViewDetails && onViewDetails(booking)}
              >
                View Details
              </button>
              <button
                type="button"
                className="th-btn-act danger"
                onClick={() =>
                  onCancelTeamBooking && onCancelTeamBooking(booking)
                }
              >
                Cancel Request
              </button>
            </>
          )}

          {/* Confirmed actions */}
          {isConfirmed && (
            <>
              <EventCountdown
                eventDate={booking.event?.date || booking.event_date}
                variant="pill"
              />
              <button
                type="button"
                className="th-btn-act secondary"
                onClick={() => onViewDetails && onViewDetails(booking)}
              >
                View Details
              </button>
              <button
                type="button"
                className="th-btn-act danger"
                onClick={() =>
                  onCancelTeamBooking && onCancelTeamBooking(booking)
                }
              >
                Cancel Booking
              </button>
            </>
          )}

          {/* Completed, Cancelled, Rejected actions */}
          {!isAwaitingPayment && !isPending && !isConfirmed && (
            <button
              type="button"
              className="th-btn-act secondary"
              onClick={() => onViewDetails && onViewDetails(booking)}
            >
              View Details
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

export default function CustomerBookingsDashboard({
  bookings = [],
  teamBookings = [],
  loading = false,
  error = "",
  onRetry,
  onViewDetails,
  onPayNow,
  onPayTeamBooking,
  onReschedule,
  onCancelBooking,
  onCancelTeamBooking,
  _onHistory,
  _onOpenReceipt,
  onContactSupport,
  navigate,
  paymentLoadingId,
  onRefresh,
}) {
  const [activeFilter, setActiveFilter] = useState("all");
  const [sortBy, setSortBy] = useState("date_upcoming");
  const [currentPage, setCurrentPage] = useState(1);
  const itemsPerPage = 10;

  // Rate & Review modal state
  const [reviewModalBooking, setReviewModalBooking] = useState(null);
  const [reviewRating, setReviewRating] = useState(5);
  const [reviewComment, setReviewComment] = useState("");
  const [reviewSubmitting, setReviewSubmitting] = useState(false);
  const [reviewError, setReviewError] = useState("");
  const [submittedReviews, setSubmittedReviews] = useState({});

  function openReviewModal(bookingItem) {
    setReviewModalBooking(bookingItem);
    setReviewRating(5);
    setReviewComment("");
    setReviewError("");
  }

  async function handleReviewSubmit(e) {
    e.preventDefault();
    if (!reviewModalBooking || reviewSubmitting) return;
    setReviewSubmitting(true);
    setReviewError("");
    try {
      const res = await submitBookingReview(reviewModalBooking.id, {
        rating: reviewRating,
        comment: reviewComment.trim(),
      });
      setSubmittedReviews((prev) => ({
        ...prev,
        [reviewModalBooking.id]: res.review || { rating: reviewRating, comment: reviewComment.trim() },
      }));
      setReviewModalBooking(null);
      if (onRefresh) onRefresh();
    } catch (err) {
      setReviewError(err.message || "Could not submit review.");
    } finally {
      setReviewSubmitting(false);
    }
  }

  const dashboardRef = useRef(null);
  const statsRef = useRef(null);
  const cardsListRef = useRef(null);
  const prevStatsRef = useRef(null);

  // Combine individual bookings and team bookings into unified array
  const unifiedBookings = useMemo(() => {
    const indivList = (bookings || []).map((b) => ({
      ...b,
      unified_id: `indiv-${b.id}`,
      unified_date: b.event_date_iso || b.event_date,
      is_team_booking: false,
    }));
    const teamList = (teamBookings || []).map((tb) => ({
      ...tb,
      unified_id: `team-${tb.id}`,
      unified_date: tb.event?.date || tb.event_date_iso || tb.event_date,
      is_team_booking: true,
    }));
    return [...indivList, ...teamList];
  }, [bookings, teamBookings]);

  // Dynamic statistics calculated purely from real backend records
  const calculatedStats = useMemo(() => {
    let upcomingCount = 0;
    let completedCount = 0;
    let cancelledCount = 0;

    unifiedBookings.forEach((b) => {
      const cat = getBookingCategory(b);
      if (cat === "upcoming") {
        upcomingCount++;
      } else if (cat === "completed") {
        completedCount++;
      } else if (cat === "cancelled") {
        cancelledCount++;
      }
    });

    return {
      total: unifiedBookings.length,
      upcoming: upcomingCount,
      completed: completedCount,
      cancelled: cancelledCount,
    };
  }, [unifiedBookings]);

  // Animate statistics numbers with GSAP count-up strictly when values change
  useEffect(() => {
    const prefersReducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    if (prefersReducedMotion || !statsRef.current) return;

    const currentStats = calculatedStats;
    const prev = prevStatsRef.current;

    const hasChanged =
      !prev ||
      prev.total !== currentStats.total ||
      prev.upcoming !== currentStats.upcoming ||
      prev.completed !== currentStats.completed ||
      prev.cancelled !== currentStats.cancelled;

    if (!hasChanged) return;

    prevStatsRef.current = { ...currentStats };

    const ctx = gsap.context(() => {
      const statElements = statsRef.current.querySelectorAll(".th-stat-num");
      const statValues = [
        currentStats.total,
        currentStats.upcoming,
        currentStats.completed,
        currentStats.cancelled,
      ];

      statElements.forEach((el, index) => {
        const targetVal = statValues[index] || 0;
        const countObj = { val: 0 };

        gsap.to(countObj, {
          val: targetVal,
          duration: 0.9,
          ease: "power2.out",
          onUpdate: () => {
            el.textContent = Math.round(countObj.val);
          },
        });
      });
    }, statsRef);

    return () => ctx.revert();
  }, [calculatedStats]);

  // Filter actual bookings
  const filteredBookings = useMemo(() => {
    return unifiedBookings.filter((b) => {
      if (activeFilter === "all") return true;
      return getBookingCategory(b) === activeFilter;
    });
  }, [unifiedBookings, activeFilter]);

  // Sort actual bookings (default: Event Date Upcoming First)
  const sortedBookings = useMemo(() => {
    const list = [...filteredBookings];
    const now = Date.now();

    list.sort((a, b) => {
      const dateA = new Date(a.unified_date || 0).getTime();
      const dateB = new Date(b.unified_date || 0).getTime();
      const idA = Number(a.id || 0);
      const idB = Number(b.id || 0);

      switch (sortBy) {
        case "oldest":
          return idA - idB;
        case "latest":
          return idB - idA;
        case "date_latest":
          return dateB - dateA;
        case "date_upcoming":
        default: {
          const aUpcoming = dateA >= now;
          const bUpcoming = dateB >= now;
          if (aUpcoming && !bUpcoming) return -1;
          if (!aUpcoming && bUpcoming) return 1;
          if (aUpcoming && bUpcoming) return dateA - dateB;
          return dateB - dateA;
        }
      }
    });
    return list;
  }, [filteredBookings, sortBy]);

  // Pagination calculation
  const totalBookingsCount = sortedBookings.length;
  const totalPages = Math.max(1, Math.ceil(totalBookingsCount / itemsPerPage));
  const validCurrentPage = Math.min(currentPage, totalPages);
  const startIndex = (validCurrentPage - 1) * itemsPerPage;
  const paginatedBookings = sortedBookings.slice(
    startIndex,
    startIndex + itemsPerPage,
  );

  // GSAP animation on booking list items & progress tracker line fills
  useEffect(() => {
    const prefersReducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    if (prefersReducedMotion || !cardsListRef.current) return;

    const ctx = gsap.context(() => {
      const cards = cardsListRef.current.querySelectorAll(".th-booking-card");
      if (cards.length > 0) {
        gsap.fromTo(
          cards,
          { opacity: 0, y: 14 },
          {
            opacity: 1,
            y: 0,
            duration: 0.35,
            stagger: 0.06,
            ease: "power2.out",
          },
        );
      }

      const fillLines = cardsListRef.current.querySelectorAll(
        ".th-tracker-fill-line",
      );
      fillLines.forEach((line) => {
        const targetPercent = line.getAttribute("data-percent") || "0";
        gsap.fromTo(
          line,
          { width: "0%" },
          {
            width: `${targetPercent}%`,
            duration: 0.8,
            ease: "power2.out",
            delay: 0.15,
          },
        );
      });
    }, cardsListRef);

    return () => ctx.revert();
  }, [paginatedBookings, activeFilter, sortBy]);

  function handleFilterClick(filterKey) {
    setActiveFilter(filterKey);
    setCurrentPage(1);
  }

  function handleSortChange(e) {
    setSortBy(e.target.value);
    setCurrentPage(1);
  }

  function handleFindArtists() {
    if (navigate) {
      navigate("/artists");
    } else {
      window.location.href = "/artists";
    }
  }

  return (
    <div className="th-bookings-dashboard" ref={dashboardRef}>
      {/* =========================================================================
          1. MAIN HEADER
          ========================================================================= */}
      <div className="th-bookings-header">
        <div className="th-header-left">
          <h1 className="th-header-title">My Bookings</h1>
          <p className="th-header-subtitle">
            Track and manage all your individual artist and collaboration team bookings in one place.
          </p>
        </div>

        <div style={{ display: "flex", gap: "10px", alignItems: "center", flexWrap: "wrap" }}>
          <button
            type="button"
            className="th-btn-find-artists"
            onClick={handleFindArtists}
          >
            <span>Find Artists</span>
          </button>
          <button
            type="button"
            className="th-btn-find-artists"
            style={{
              background: "rgba(255, 87, 34, 0.12)",
              color: "#FF5722",
              border: "1px solid rgba(255, 87, 34, 0.35)",
            }}
            onClick={() => {
              if (navigate) navigate("/teams");
              else window.location.href = "/teams";
            }}
          >
            <span>Explore Teams</span>
          </button>
        </div>
      </div>

      {/* =========================================================================
          2. HORIZONTAL STATISTICS CARDS (4 CARDS: Total, Upcoming, Completed, Cancelled)
          ========================================================================= */}
      <div className="th-stats-row" ref={statsRef}>
        <div
          className={`th-stat-card total ${activeFilter === "all" ? "active-stat" : ""}`}
          onClick={() => handleFilterClick("all")}
          role="button"
          tabIndex={0}
          title="Filter: All Bookings"
        >
          <div className="th-stat-num total">{calculatedStats.total}</div>
          <div className="th-stat-label">Total Bookings</div>
        </div>

        <div
          className={`th-stat-card upcoming ${activeFilter === "upcoming" ? "active-stat" : ""}`}
          onClick={() => handleFilterClick("upcoming")}
          role="button"
          tabIndex={0}
          title="Filter: Upcoming Events"
        >
          <div className="th-stat-num upcoming">{calculatedStats.upcoming}</div>
          <div className="th-stat-label">Upcoming</div>
        </div>

        <div
          className={`th-stat-card completed ${activeFilter === "completed" ? "active-stat" : ""}`}
          onClick={() => handleFilterClick("completed")}
          role="button"
          tabIndex={0}
          title="Filter: Completed Bookings"
        >
          <div className="th-stat-num completed">
            {calculatedStats.completed}
          </div>
          <div className="th-stat-label">Completed</div>
        </div>

        <div
          className={`th-stat-card cancelled ${activeFilter === "cancelled" ? "active-stat" : ""}`}
          onClick={() => handleFilterClick("cancelled")}
          role="button"
          tabIndex={0}
          title="Filter: Cancelled Bookings"
        >
          <div className="th-stat-num cancelled">
            {calculatedStats.cancelled}
          </div>
          <div className="th-stat-label">Cancelled</div>
        </div>
      </div>

      {/* =========================================================================
          3. BOOKING FILTERS AND SORTING
          ========================================================================= */}
      <div className="th-controls-row">
        <div className="th-filter-tabs" role="tablist">
          <button
            type="button"
            className={`th-filter-tab ${activeFilter === "all" ? "active" : ""}`}
            onClick={() => handleFilterClick("all")}
          >
            All Bookings ({calculatedStats.total})
          </button>
          <button
            type="button"
            className={`th-filter-tab ${activeFilter === "upcoming" ? "active" : ""}`}
            onClick={() => handleFilterClick("upcoming")}
          >
            Upcoming ({calculatedStats.upcoming})
          </button>
          <button
            type="button"
            className={`th-filter-tab ${activeFilter === "completed" ? "active" : ""}`}
            onClick={() => handleFilterClick("completed")}
          >
            Completed ({calculatedStats.completed})
          </button>
          <button
            type="button"
            className={`th-filter-tab ${activeFilter === "cancelled" ? "active" : ""}`}
            onClick={() => handleFilterClick("cancelled")}
          >
            Cancelled ({calculatedStats.cancelled})
          </button>
        </div>

        <div className="th-sort-dropdown-wrap">
          <select
            className="th-sort-select"
            value={sortBy}
            onChange={handleSortChange}
            aria-label="Sort Bookings"
          >
            <option value="date_upcoming">Event Date (Upcoming First)</option>
            <option value="date_latest">Event Date (Latest First)</option>
            <option value="latest">Sort: Latest</option>
            <option value="oldest">Sort: Oldest</option>
          </select>
        </div>
      </div>

      {/* =========================================================================
          4. BOOKING CARDS LIST / LOADING / ERROR / EMPTY STATES
          ========================================================================= */}
      <div className="th-bookings-list" ref={cardsListRef}>
        {/* State A: Loading Skeleton */}
        {loading ? (
          <div className="th-skeleton-list">
            {[1, 2, 3].map((n) => (
              <div key={n} className="th-booking-card th-skeleton-card">
                <div className="th-card-left">
                  <div className="th-artist-avatar-box th-skeleton-box" />
                  <div className="th-artist-info" style={{ width: "160px", gap: "8px" }}>
                    <div className="th-skeleton-box" style={{ width: "80px", height: "14px" }} />
                    <div className="th-skeleton-box" style={{ width: "140px", height: "18px" }} />
                    <div className="th-skeleton-box" style={{ width: "120px", height: "14px" }} />
                  </div>
                </div>
                <div className="th-card-middle">
                  <div className="th-skeleton-box" style={{ width: "100%", height: "20px" }} />
                </div>
                <div className="th-card-right">
                  <div className="th-skeleton-box" style={{ width: "100px", height: "24px" }} />
                  <div className="th-skeleton-box" style={{ width: "80px", height: "16px" }} />
                </div>
              </div>
            ))}
          </div>
        ) : error ? (
          /* State B: Error State with Retry */
          <div className="th-error-card">
            <h3 className="th-error-title">Unable to Load Bookings</h3>
            <p className="th-error-desc">{error}</p>
            {onRetry && (
              <button
                type="button"
                className="th-btn-find-artists"
                onClick={onRetry}
              >
                Retry
              </button>
            )}
          </div>
        ) : paginatedBookings.length === 0 ? (
          /* State C: Empty State */
          <div className="th-empty-card">
            <h3 className="th-empty-title">
              {activeFilter === "all"
                ? "No bookings yet."
                : `No ${activeFilter.replace("_", " ")} bookings.`}
            </h3>
            <p className="th-empty-desc">
              {activeFilter === "all"
                ? "You haven't requested any artist or team bookings yet. Discover top-rated artists and collaboration teams to book your next live event."
                : `You don't have any ${activeFilter.replace("_", " ")} bookings at the moment.`}
            </p>
            {activeFilter !== "all" ? (
              <button
                type="button"
                className="th-btn-find-artists"
                onClick={() => setActiveFilter("all")}
              >
                View All Bookings
              </button>
            ) : (
              <div style={{ display: "flex", gap: "10px", flexWrap: "wrap", justifyContent: "center" }}>
                <button
                  type="button"
                  className="th-btn-find-artists"
                  onClick={handleFindArtists}
                >
                  Find Artists
                </button>
                <button
                  type="button"
                  className="th-btn-find-artists"
                  style={{
                    background: "rgba(255, 87, 34, 0.12)",
                    color: "#FF5722",
                    border: "1px solid rgba(255, 87, 34, 0.35)",
                  }}
                  onClick={() => {
                    if (navigate) navigate("/teams");
                    else window.location.href = "/teams";
                  }}
                >
                  Explore Teams
                </button>
              </div>
            )}
          </div>
        ) : (
          /* State D: Dynamic Booking Cards */
          paginatedBookings.map((b) => {
            if (b.is_team_booking) {
              return (
                <TeamBookingCard
                  key={b.unified_id}
                  booking={b}
                  onViewDetails={onViewDetails}
                  onPayTeamBooking={onPayTeamBooking}
                  onCancelTeamBooking={onCancelTeamBooking}
                  paymentLoadingId={paymentLoadingId}
                  onRefresh={onRefresh || onRetry}
                />
              );
            }

            const state = computeBookingState(b);
            const artistName = b.artist_name || "Artist";
            const initials = getArtistInitials(artistName);
            const avatarBg = getAvatarBg(artistName, b.artist_id || b.id);
            const formattedDate = formatEventDateTime(
              b.event_date,
              b.event_date_iso,
            );
            const bookingCode = formatBookingId(b.id);
            const categoryStr = formatCategory(b.category_name);
            const locationStr =
              b.event_location || b.event_area || "Location not provided";

            return (
              <div key={b.unified_id} className="th-booking-card">
                {/* -----------------------------------------------------------
                    LEFT SECTION – Artist and Event Information
                    ----------------------------------------------------------- */}
                <div className="th-card-left">
                  <div
                    className="th-artist-avatar-box"
                    style={{ backgroundColor: avatarBg }}
                  >
                    {b.artist_image ? (
                      <img
                        src={b.artist_image}
                        alt={artistName}
                        className="th-artist-avatar-img"
                      />
                    ) : (
                      <span className="th-artist-avatar-initials">
                        {initials}
                      </span>
                    )}
                  </div>

                  <div className="th-artist-info">
                    {bookingCode && (
                      <span className="th-booking-code">
                        Booking {bookingCode}
                      </span>
                    )}
                    <div className="th-artist-name-row">
                      <span className="th-artist-name">{artistName}</span>
                      {categoryStr && (
                        <span className="th-artist-category">
                          ({categoryStr})
                        </span>
                      )}
                    </div>
                    <span className="th-event-datetime">
                      {formattedDate.full}
                    </span>
                    <span className="th-event-location">{locationStr}</span>
                  </div>
                </div>

                {/* -----------------------------------------------------------
                    MIDDLE SECTION – Booking Progress Tracker
                    ----------------------------------------------------------- */}
                <div className="th-card-middle">
                  <div className="th-tracker-container">
                    <div className="th-tracker-track-wrap">
                      <div className="th-tracker-line-container">
                        <div className="th-tracker-bg-line" />
                        <div
                          className="th-tracker-fill-line"
                          data-percent={state.progressPercent}
                          style={{ width: `${state.progressPercent}%` }}
                        />
                      </div>

                      <div className="th-tracker-nodes-row">
                        {state.steps.map((step, idx) => (
                          <div key={idx} className="th-tracker-node-box">
                            <div
                              className={`th-tracker-circle ${step.state}`}
                              title={`${step.label} (${step.state})`}
                            >
                              {step.state === "current" && (
                                <div className="th-tracker-circle-inner-dot" />
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>

                    <div className="th-tracker-labels-row">
                      {state.steps.map((step, idx) => (
                        <span
                          key={idx}
                          className={`th-tracker-label ${
                            step.state === "current"
                              ? "active"
                              : step.state === "completed"
                                ? "done"
                                : ""
                          }`}
                        >
                          {step.label}
                        </span>
                      ))}
                    </div>
                  </div>
                </div>

                {/* -----------------------------------------------------------
                    RIGHT SECTION – Status and Actions
                    ----------------------------------------------------------- */}
                <div className="th-card-right">
                  <div className="th-status-badge-wrap">
                    <span className={`th-status-badge ${state.badgeClass}`}>
                      {state.badgeText}
                    </span>
                  </div>

                  {state.isAmount ? (
                    <div className="th-card-amount-large">
                      {state.amountOrSubtext}
                    </div>
                  ) : (
                    <div className="th-card-meta-text">
                      {state.amountOrSubtext}
                    </div>
                  )}

                  {/* Contextual Action Buttons depending on real booking state */}
                  <div className="th-actions-stack">
                    {/* 1. Pending: View Details, Cancel Request */}
                    {state.type === "pending" && (
                      <>
                        <button
                          type="button"
                          className="th-btn-act secondary"
                          onClick={() => onViewDetails && onViewDetails(b)}
                        >
                          View Details
                        </button>
                        <button
                          type="button"
                          className="th-btn-act danger"
                          onClick={() =>
                            onCancelBooking && onCancelBooking(b)
                          }
                        >
                          Cancel Request
                        </button>
                      </>
                    )}

                    {/* 2. Awaiting Payment: Pay Now, View Details with Countdown */}
                    {state.type === "awaiting_payment" && (
                      <AwaitingPaymentAction
                        booking={b}
                        paymentLoadingId={paymentLoadingId}
                        onPayNow={onPayNow}
                        onViewDetails={onViewDetails}
                        onRefresh={onRefresh || onRetry}
                      />
                    )}

                    {/* 3. Confirmed & Paid: View Details, Reschedule, Cancel Booking */}
                    {state.type === "confirmed" && (
                      <>
                        <EventCountdown
                          eventDate={b.event_date_iso || b.event_date}
                          variant="pill"
                        />
                        <button
                          type="button"
                          className="th-btn-act secondary"
                          onClick={() => onViewDetails && onViewDetails(b)}
                        >
                          View Details
                        </button>
                        <button
                          type="button"
                          className="th-btn-act secondary"
                          onClick={() => onReschedule && onReschedule(b)}
                        >
                          Reschedule
                        </button>
                        <button
                          type="button"
                          className="th-btn-act danger"
                          onClick={() =>
                            onCancelBooking && onCancelBooking(b)
                          }
                        >
                          Cancel Booking
                        </button>
                      </>
                    )}

                    {/* 4. In Progress: View Details, Contact Support */}
                    {state.type === "in_progress" && (
                      <>
                        <EventCountdown
                          eventDate={b.event_date_iso || b.event_date}
                          variant="pill"
                        />
                        <button
                          type="button"
                          className="th-btn-act secondary"
                          onClick={() => onViewDetails && onViewDetails(b)}
                        >
                          View Details
                        </button>
                        <button
                          type="button"
                          className="th-btn-act secondary"
                          onClick={() =>
                            onContactSupport
                              ? onContactSupport()
                              : navigate
                                ? navigate("/profile?tab=support")
                                : (window.location.href =
                                    "/profile?tab=support")
                          }
                        >
                          Contact Support
                        </button>
                      </>
                    )}

                    {/* 5. Completed: View Details, Rate & Review, Book Again */}
                    {state.type === "completed" && (
                      <>
                        <button
                          type="button"
                          className="th-btn-act secondary"
                          onClick={() => onViewDetails && onViewDetails(b)}
                        >
                          View Details
                        </button>
                        {(b.has_reviewed || submittedReviews[b.id]) ? (
                          <span className="th-reviewed-pill">
                            <Star size={13} fill="#F59E0B" stroke="#F59E0B" aria-hidden="true" />
                            Reviewed ({(submittedReviews[b.id] || b.review)?.rating || 5}/5)
                          </span>
                        ) : (
                          <button
                            type="button"
                            className="th-btn-act secondary"
                            onClick={() => openReviewModal(b)}
                          >
                            Rate & Review
                          </button>
                        )}
                        <button
                          type="button"
                          className="th-btn-act secondary"
                          onClick={() => {
                            if (b.artist_id && navigate) {
                              navigate(`/artists/${b.artist_id}`);
                            } else if (navigate) {
                              navigate("/artists");
                            } else {
                              window.location.href = "/artists";
                            }
                          }}
                        >
                          Book Again
                        </button>
                      </>
                    )}

                    {/* 6. Cancelled or Rejected: View Details */}
                    {state.type === "cancelled" && (
                      <button
                        type="button"
                        className="th-btn-act secondary"
                        onClick={() => onViewDetails && onViewDetails(b)}
                      >
                        View Details
                      </button>
                    )}
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* =========================================================================
          5. PAGINATION FOOTER
          ========================================================================= */}
      {!loading && !error && totalBookingsCount > 0 && (
        <div className="th-pagination-row">
          <span className="th-pagination-text">
            Showing {startIndex + 1} –{" "}
            {Math.min(startIndex + itemsPerPage, totalBookingsCount)} of{" "}
            {totalBookingsCount} bookings
          </span>

          <div className="th-pagination-controls">
            <button
              type="button"
              className="th-page-btn"
              onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
              disabled={validCurrentPage === 1}
              aria-label="Previous Page"
            >
              ‹
            </button>
            {Array.from({ length: totalPages }, (_, i) => i + 1).map((pg) => (
              <button
                key={pg}
                type="button"
                className={`th-page-btn ${pg === validCurrentPage ? "active" : ""}`}
                onClick={() => setCurrentPage(pg)}
              >
                {pg}
              </button>
            ))}
            <button
              type="button"
              className="th-page-btn"
              onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
              disabled={validCurrentPage === totalPages}
              aria-label="Next Page"
            >
              ›
            </button>
          </div>
        </div>
      )}

      {/* Rate & Review Modal */}
      {reviewModalBooking && (
        <div
          className="th-review-modal-backdrop"
          onClick={() => !reviewSubmitting && setReviewModalBooking(null)}
        >
          <div
            className="th-review-modal"
            onClick={(e) => e.stopPropagation()}
            role="dialog"
            aria-modal="true"
            aria-labelledby="th-review-modal-title"
          >
            <div className="th-review-modal-header">
              <div>
                <h3 id="th-review-modal-title" className="th-review-modal-title">
                  Rate & Review {reviewModalBooking.artist_name}
                </h3>
                <p className="th-review-modal-sub">
                  {reviewModalBooking.event_type} · Booking #{reviewModalBooking.id}
                </p>
              </div>
              <button
                type="button"
                className="th-review-modal-close"
                onClick={() => !reviewSubmitting && setReviewModalBooking(null)}
                aria-label="Close review modal"
              >
                ×
              </button>
            </div>

            <form onSubmit={handleReviewSubmit} className="th-review-modal-form">
              {reviewError && (
                <div className="th-review-error" role="alert">
                  {reviewError}
                </div>
              )}

              <div className="th-review-stars-block">
                <label className="th-review-label">Your Rating *</label>
                <div className="th-review-stars-row" role="radiogroup" aria-label="Star rating">
                  {[1, 2, 3, 4, 5].map((starVal) => (
                    <button
                      key={starVal}
                      type="button"
                      className={`th-review-star-btn ${starVal <= reviewRating ? "active" : ""}`}
                      onClick={() => setReviewRating(starVal)}
                      aria-label={`${starVal} star${starVal === 1 ? "" : "s"}`}
                    >
                      <Star
                        size={24}
                        fill={starVal <= reviewRating ? "#F59E0B" : "none"}
                        stroke={starVal <= reviewRating ? "#F59E0B" : "#6B7280"}
                      />
                    </button>
                  ))}
                  <span className="th-review-rating-text">{reviewRating} / 5</span>
                </div>
              </div>

              <div className="th-review-field">
                <label htmlFor="th-review-comment" className="th-review-label">
                  Share your experience (optional)
                </label>
                <textarea
                  id="th-review-comment"
                  className="th-review-textarea"
                  rows={3}
                  maxLength={1000}
                  placeholder="How was the artist's performance, punctuality, and audience engagement?"
                  value={reviewComment}
                  onChange={(e) => setReviewComment(e.target.value)}
                />
              </div>

              <div className="th-review-modal-actions">
                <button
                  type="button"
                  className="th-btn-act secondary"
                  onClick={() => setReviewModalBooking(null)}
                  disabled={reviewSubmitting}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="th-btn-act primary"
                  disabled={reviewSubmitting}
                >
                  {reviewSubmitting ? "Submitting..." : "Submit Review"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
