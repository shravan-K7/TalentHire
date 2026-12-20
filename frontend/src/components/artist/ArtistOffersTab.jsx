import { useState, useEffect, useCallback, useMemo } from "react";
import {
  Tag,
  Plus,
  Calendar,
  Clock,
  Pencil,
  Power,
  AlertCircle,
  CheckCircle2,
  Loader2,
  X,
  RefreshCw,
  Info,
} from "lucide-react";
import {
  fetchArtistOffers,
  createArtistOffer,
  updateArtistOffer,
  toggleArtistOffer,
} from "../../services/authService";
import "../../css/ArtistOffers.css";

const PRESET_PERCENTAGES = [5, 10, 15, 20, 25, 30, 40, 50];

const VALIDITY_MODES = {
  NO_EXPIRY: "no_expiry",
  CUSTOM_RANGE: "custom_range",
  IMMEDIATE_EXPIRY: "immediate_expiry",
};

function formatINR(value) {
  const num = Number(value);
  if (!Number.isFinite(num)) return "₹0";
  return `₹${num.toLocaleString("en-IN", {
    minimumFractionDigits: num % 1 === 0 ? 0 : 2,
    maximumFractionDigits: 2,
  })}`;
}

function formatPercent(value) {
  const num = Number(value);
  if (!Number.isFinite(num)) return "0%";
  return `${num % 1 === 0 ? num.toFixed(0) : num.toFixed(2).replace(/0+$/, "").replace(/\.$/, "")}%`;
}

function formatDisplayDate(isoString) {
  if (!isoString) return "";
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) return isoString;
  return d.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

function toDateInputValue(isoString) {
  if (!isoString) return "";
  // Extract YYYY-MM-DD portion without unexpected timezone drift when backend stores date-boundary UTC timestamps.
  if (typeof isoString === "string" && /^\d{4}-\d{2}-\d{2}/.test(isoString)) {
    return isoString.slice(0, 10);
  }
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) return "";
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function getTodayDateString() {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function getValidityLabel(offer) {
  if (!offer) return "";
  if (offer.start_date && offer.end_date) {
    return `${formatDisplayDate(offer.start_date)} – ${formatDisplayDate(offer.end_date)}`;
  }
  if (!offer.start_date && offer.end_date) {
    return `Active until ${formatDisplayDate(offer.end_date)}`;
  }
  if (offer.start_date && !offer.end_date) {
    return `Starts ${formatDisplayDate(offer.start_date)} · No expiry`;
  }
  return "No expiry (active until deactivated)";
}

function getStatusMeta(status) {
  switch (status) {
    case "active":
      return { label: "Active", className: "ao-status-active" };
    case "scheduled":
      return { label: "Scheduled", className: "ao-status-scheduled" };
    case "expired":
      return { label: "Expired", className: "ao-status-expired" };
    default:
      return { label: "Inactive", className: "ao-status-inactive" };
  }
}

function inferValidityMode(offer) {
  if (!offer) return VALIDITY_MODES.NO_EXPIRY;
  if (offer.start_date && offer.end_date) return VALIDITY_MODES.CUSTOM_RANGE;
  if (!offer.start_date && offer.end_date) return VALIDITY_MODES.IMMEDIATE_EXPIRY;
  return VALIDITY_MODES.NO_EXPIRY;
}

export default function ArtistOffersTab({ artistProfile }) {
  const [offers, setOffers] = useState([]);
  const [activeOrScheduledOffer, setActiveOrScheduledOffer] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  // Create / Edit modal state
  const [modalOpen, setModalOpen] = useState(false);
  const [editingOffer, setEditingOffer] = useState(null);
  const [discountInput, setDiscountInput] = useState("15");
  const [validityMode, setValidityMode] = useState(VALIDITY_MODES.NO_EXPIRY);
  const [startDateInput, setStartDateInput] = useState("");
  const [endDateInput, setEndDateInput] = useState("");
  const [formError, setFormError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // Confirm activate / deactivate modal state
  const [confirmState, setConfirmState] = useState({
    open: false,
    offer: null,
    targetActive: false,
    busy: false,
    error: "",
  });

  const baseStartingPrice = useMemo(() => {
    const raw = artistProfile?.starting_price;
    const parsed = Number(raw);
    return Number.isFinite(parsed) && parsed >= 0 ? parsed : 0;
  }, [artistProfile?.starting_price]);

  const loadOffers = useCallback(async ({ silent = false } = {}) => {
    if (silent) {
      setRefreshing(true);
    } else {
      setLoading(true);
    }
    setError("");
    try {
      const data = await fetchArtistOffers();
      setOffers(Array.isArray(data.offers) ? data.offers : []);
      setActiveOrScheduledOffer(data.active_or_scheduled_offer || null);
    } catch (err) {
      if (err.status === 401) {
        setError("Please sign in as an artist to manage promotional offers.");
      } else if (err.status === 403) {
        setError("Only performing artist accounts can access Offers & Discounts.");
      } else {
        setError(err.message || "Unable to load offers. Please try again.");
      }
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadOffers();
  }, [loadOffers]);

  // Live frontend-only preview calculation (backend remains authoritative).
  const preview = useMemo(() => {
    const pct = Number(discountInput);
    const validPct = Number.isFinite(pct) && pct > 0 && pct < 100;
    if (!validPct) {
      return {
        valid: false,
        original: baseStartingPrice,
        pct: 0,
        discountAmount: 0,
        finalPrice: baseStartingPrice,
      };
    }
    const discountAmount = Math.round(((baseStartingPrice * pct) / 100) * 100) / 100;
    const finalPrice = Math.max(0, Math.round((baseStartingPrice - discountAmount) * 100) / 100);
    return {
      valid: true,
      original: baseStartingPrice,
      pct,
      discountAmount,
      finalPrice,
    };
  }, [baseStartingPrice, discountInput]);

  function openCreateModal() {
    setEditingOffer(null);
    setDiscountInput("15");
    setValidityMode(VALIDITY_MODES.NO_EXPIRY);
    setStartDateInput("");
    setEndDateInput("");
    setFormError("");
    setModalOpen(true);
  }

  function openEditModal(offer) {
    setEditingOffer(offer);
    const pctNum = Number(offer.discount_percentage);
    setDiscountInput(Number.isFinite(pctNum) ? String(pctNum) : "");
    setValidityMode(inferValidityMode(offer));
    setStartDateInput(toDateInputValue(offer.start_date));
    setEndDateInput(toDateInputValue(offer.end_date));
    setFormError("");
    setModalOpen(true);
  }

  function closeModal() {
    if (submitting) return;
    setModalOpen(false);
    setEditingOffer(null);
    setFormError("");
  }

  function handleSelectMode(nextMode) {
    setValidityMode(nextMode);
    setFormError("");
    if (nextMode === VALIDITY_MODES.NO_EXPIRY) {
      setStartDateInput("");
      setEndDateInput("");
    } else if (nextMode === VALIDITY_MODES.IMMEDIATE_EXPIRY) {
      setStartDateInput("");
    }
  }

  function validateForm() {
    const pct = Number(discountInput);
    if (!discountInput.toString().trim() || !Number.isFinite(pct)) {
      return "Please enter a valid discount percentage.";
    }
    if (pct <= 0 || pct >= 100) {
      return "Discount percentage must be greater than 0 and less than 100.";
    }

    const today = getTodayDateString();
    if (validityMode === VALIDITY_MODES.CUSTOM_RANGE) {
      if (!startDateInput || !endDateInput) {
        return "Please select both a start date and an end date.";
      }
      if (endDateInput <= startDateInput) {
        return "End date must be after the start date.";
      }
      if (endDateInput < today && (!editingOffer || editingOffer.is_active)) {
        return "End date cannot be in the past for an active or scheduled offer.";
      }
    } else if (validityMode === VALIDITY_MODES.IMMEDIATE_EXPIRY) {
      if (!endDateInput) {
        return "Please select an expiry date.";
      }
      if (endDateInput < today && (!editingOffer || editingOffer.is_active)) {
        return "Expiry date cannot be in the past.";
      }
    }

    return null;
  }

  async function handleSubmitOffer(e) {
    e.preventDefault();
    if (submitting) return;

    const validationMsg = validateForm();
    if (validationMsg) {
      setFormError(validationMsg);
      return;
    }

    const payload = {
      discount_percentage: Number(discountInput),
      start_date:
        validityMode === VALIDITY_MODES.CUSTOM_RANGE ? startDateInput : null,
      end_date:
        validityMode === VALIDITY_MODES.NO_EXPIRY ? null : endDateInput,
    };

    setSubmitting(true);
    setFormError("");
    setSuccess("");

    try {
      if (editingOffer) {
        await updateArtistOffer(editingOffer.id, payload);
        setSuccess("Offer updated successfully.");
      } else {
        await createArtistOffer({ ...payload, is_active: true });
        setSuccess("Offer created successfully.");
      }
      setModalOpen(false);
      setEditingOffer(null);
      await loadOffers({ silent: true });
    } catch (err) {
      if (err.status === 409) {
        setFormError(
          err.message ||
            "You already have an active or scheduled offer. Deactivate it before creating another."
        );
      } else {
        setFormError(err.message || "Unable to save offer. Please check your inputs.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  function openToggleConfirm(offer, targetActive) {
    setConfirmState({
      open: true,
      offer,
      targetActive,
      busy: false,
      error: "",
    });
  }

  function closeToggleConfirm() {
    if (confirmState.busy) return;
    setConfirmState({
      open: false,
      offer: null,
      targetActive: false,
      busy: false,
      error: "",
    });
  }

  async function handleConfirmToggle() {
    if (!confirmState.offer || confirmState.busy) return;
    setConfirmState((prev) => ({ ...prev, busy: true, error: "" }));
    setSuccess("");

    try {
      await toggleArtistOffer(confirmState.offer.id, confirmState.targetActive);
      setSuccess(
        confirmState.targetActive
          ? "Offer activated successfully."
          : "Offer deactivated successfully."
      );
      setConfirmState({
        open: false,
        offer: null,
        targetActive: false,
        busy: false,
        error: "",
      });
      await loadOffers({ silent: true });
    } catch (err) {
      setConfirmState((prev) => ({
        ...prev,
        busy: false,
        error: err.message || "Unable to update offer status.",
      }));
    }
  }

  const featuredOffer = activeOrScheduledOffer;
  const historyOffers = offers.filter(
    (o) => !featuredOffer || o.id !== featuredOffer.id
  );
  const hasBlockingOffer = Boolean(activeOrScheduledOffer);

  return (
    <div className="ao-container">
      {/* Page Header */}
      <div className="ao-header">
        <div className="ao-header-text">
          <h1>
            <Tag size={24} color="#FF5722" strokeWidth={2.2} />
            Offers &amp; Discounts
          </h1>
          <p>
            Configure percentage-based promotional offers with flexible validity periods.
            Your original artist starting fee stays unchanged.
          </p>
        </div>

        <div className="ao-header-actions">
          <button
            type="button"
            className="ao-btn ao-btn-secondary"
            onClick={() => loadOffers({ silent: true })}
            disabled={loading || refreshing}
          >
            <RefreshCw size={16} className={refreshing ? "ao-spin" : ""} />
            Refresh
          </button>
          <button
            type="button"
            className="ao-btn ao-btn-primary"
            onClick={openCreateModal}
            disabled={loading || hasBlockingOffer}
            title={
              hasBlockingOffer
                ? "Deactivate your current active or scheduled offer before creating a new one."
                : "Create a new promotional offer"
            }
          >
            <Plus size={17} />
            Create Offer
          </button>
        </div>
      </div>

      {/* Global Alerts */}
      {error && (
        <div className="ao-alert ao-alert-error" role="alert">
          <div className="ao-alert-body">
            <AlertCircle size={18} />
            <span>{error}</span>
          </div>
          <button
            type="button"
            className="ao-alert-close"
            onClick={() => setError("")}
            aria-label="Dismiss error"
          >
            <X size={16} />
          </button>
        </div>
      )}

      {success && (
        <div className="ao-alert ao-alert-success" role="status">
          <div className="ao-alert-body">
            <CheckCircle2 size={18} />
            <span>{success}</span>
          </div>
          <button
            type="button"
            className="ao-alert-close"
            onClick={() => setSuccess("")}
            aria-label="Dismiss message"
          >
            <X size={16} />
          </button>
        </div>
      )}

      {hasBlockingOffer && (
        <div className="ao-alert ao-alert-info">
          <div className="ao-alert-body">
            <Info size={18} />
            <span>
              You currently have one{" "}
              <strong>{featuredOffer.status === "scheduled" ? "scheduled" : "active"}</strong>{" "}
              offer. You can edit or deactivate it below before creating another offer.
            </span>
          </div>
        </div>
      )}

      {/* Loading State */}
      {loading ? (
        <div className="ao-loading">
          <Loader2 size={20} className="ao-spin" />
          <span>Loading your offers...</span>
        </div>
      ) : (
        <>
          {/* Current Active or Scheduled Offer Card */}
          {featuredOffer ? (
            <section className="ao-card ao-featured-card" aria-label="Current Offer">
              <div className="ao-featured-top">
                <div>
                  <div className="ao-featured-title">
                    <h2>
                      {featuredOffer.status === "scheduled"
                        ? "Scheduled Promotional Offer"
                        : "Current Active Offer"}
                    </h2>
                    <span
                      className={`ao-status-badge ${getStatusMeta(featuredOffer.status).className}`}
                    >
                      <span className="ao-status-dot" />
                      {getStatusMeta(featuredOffer.status).label}
                    </span>
                  </div>
                  <p className="ao-featured-subtitle">
                    {featuredOffer.status === "scheduled"
                      ? "This offer is scheduled and is not active yet."
                      : "This offer is currently live for your profile pricing."}
                  </p>
                </div>
              </div>

              <div className="ao-metrics-grid">
                <div className="ao-metric-box">
                  <div className="ao-metric-label">Original Artist Fee</div>
                  <div className="ao-metric-value muted-strike">
                    {formatINR(featuredOffer.original_price)}
                  </div>
                </div>
                <div className="ao-metric-box">
                  <div className="ao-metric-label">Discount</div>
                  <div className="ao-metric-value accent">
                    {formatPercent(featuredOffer.discount_percentage)} OFF
                  </div>
                </div>
                <div className="ao-metric-box">
                  <div className="ao-metric-label">Amount Saved</div>
                  <div className="ao-metric-value savings">
                    {formatINR(featuredOffer.discount_amount)}
                  </div>
                </div>
                <div className="ao-metric-box">
                  <div className="ao-metric-label">Final Offer Price</div>
                  <div className="ao-metric-value">
                    {formatINR(featuredOffer.discounted_price)}
                  </div>
                </div>
              </div>

              <div className="ao-meta-row">
                <div className="ao-validity-meta">
                  {featuredOffer.end_date ? <Calendar size={16} /> : <Clock size={16} />}
                  <span>{getValidityLabel(featuredOffer)}</span>
                </div>

                <div className="ao-card-actions">
                  <button
                    type="button"
                    className="ao-btn ao-btn-secondary ao-btn-sm"
                    onClick={() => openEditModal(featuredOffer)}
                  >
                    <Pencil size={15} />
                    Edit Offer
                  </button>
                  <button
                    type="button"
                    className="ao-btn ao-btn-danger ao-btn-sm"
                    onClick={() => openToggleConfirm(featuredOffer, false)}
                  >
                    <Power size={15} />
                    Deactivate
                  </button>
                </div>
              </div>
            </section>
          ) : offers.length === 0 ? (
            <section className="ao-empty-state" aria-label="No Offers">
              <div className="ao-empty-icon">
                <Tag size={26} />
              </div>
              <h3>No offers created yet</h3>
              <p>
                Create a percentage-based promotional offer with no expiry, a custom date range,
                or an immediate expiry date. Your base fee of{" "}
                <strong>{formatINR(baseStartingPrice)}</strong> will remain unchanged.
              </p>
              <button
                type="button"
                className="ao-btn ao-btn-primary"
                onClick={openCreateModal}
              >
                <Plus size={16} />
                Create Your First Offer
              </button>
            </section>
          ) : (
            <section className="ao-empty-state" aria-label="No Active Offer">
              <div className="ao-empty-icon">
                <Tag size={26} />
              </div>
              <h3>No active or scheduled offer</h3>
              <p>
                None of your previous offers are currently running. Create a new offer or
                reactivate an eligible offer from your history below.
              </p>
              <button
                type="button"
                className="ao-btn ao-btn-primary"
                onClick={openCreateModal}
              >
                <Plus size={16} />
                Create Offer
              </button>
            </section>
          )}

          {/* Offer History */}
          {historyOffers.length > 0 && (
            <section aria-label="Offer History">
              <div className="ao-section-header">
                <h3>Offer History</h3>
                <span className="ao-count-pill">{historyOffers.length}</span>
              </div>

              <div className="ao-offers-list">
                {historyOffers.map((offer) => {
                  const statusMeta = getStatusMeta(offer.status);
                  const canActivate =
                    offer.status === "inactive" && !offer.is_expired && !hasBlockingOffer;

                  return (
                    <div key={offer.id} className="ao-offer-row">
                      <div className="ao-offer-row-main">
                        <div className="ao-discount-badge">
                          {formatPercent(offer.discount_percentage)}
                        </div>
                        <div className="ao-offer-row-info">
                          <div className="ao-offer-row-title">
                            <span>
                              {formatINR(offer.original_price)} →{" "}
                              {formatINR(offer.discounted_price)}
                            </span>
                            <span className={`ao-status-badge ${statusMeta.className}`}>
                              <span className="ao-status-dot" />
                              {statusMeta.label}
                            </span>
                          </div>
                          <div className="ao-offer-row-sub">
                            <span>Save {formatINR(offer.discount_amount)}</span>
                            <span>•</span>
                            <span>{getValidityLabel(offer)}</span>
                          </div>
                        </div>
                      </div>

                      <div className="ao-card-actions">
                        <button
                          type="button"
                          className="ao-btn ao-btn-secondary ao-btn-sm"
                          onClick={() => openEditModal(offer)}
                        >
                          <Pencil size={14} />
                          Edit
                        </button>
                        {offer.status === "inactive" && !offer.is_expired && (
                          <button
                            type="button"
                            className="ao-btn ao-btn-success ao-btn-sm"
                            onClick={() => openToggleConfirm(offer, true)}
                            disabled={!canActivate}
                            title={
                              hasBlockingOffer
                                ? "Deactivate your current active or scheduled offer first."
                                : "Activate this offer"
                            }
                          >
                            <Power size={14} />
                            Activate
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          )}
        </>
      )}

      {/* Create / Edit Offer Modal */}
      {modalOpen && (
        <div
          className="ao-modal-overlay"
          role="dialog"
          aria-modal="true"
          aria-labelledby="ao-modal-title"
          onClick={closeModal}
        >
          <div className="ao-modal" onClick={(e) => e.stopPropagation()}>
            <div className="ao-modal-header">
              <div>
                <h2 id="ao-modal-title">
                  {editingOffer ? "Edit Promotional Offer" : "Create Promotional Offer"}
                </h2>
                <p>
                  Set your discount percentage and validity period. Prices are verified
                  server-side.
                </p>
              </div>
              <button
                type="button"
                className="ao-icon-btn"
                onClick={closeModal}
                aria-label="Close modal"
                disabled={submitting}
              >
                <X size={18} />
              </button>
            </div>

            <form className="ao-form" onSubmit={handleSubmitOffer}>
              {formError && (
                <div className="ao-alert ao-alert-error" role="alert">
                  <div className="ao-alert-body">
                    <AlertCircle size={17} />
                    <span>{formError}</span>
                  </div>
                </div>
              )}

              {/* Discount Percentage */}
              <div className="ao-field-group">
                <label className="ao-field-label" htmlFor="ao-discount-input">
                  Discount Percentage
                </label>
                <div className="ao-chip-grid">
                  {PRESET_PERCENTAGES.map((pct) => {
                    const selected = Number(discountInput) === pct;
                    return (
                      <button
                        key={pct}
                        type="button"
                        className={`ao-chip ${selected ? "selected" : ""}`}
                        onClick={() => {
                          setDiscountInput(String(pct));
                          setFormError("");
                        }}
                      >
                        {pct}%
                      </button>
                    );
                  })}
                </div>
                <input
                  id="ao-discount-input"
                  type="number"
                  className="ao-input"
                  step="0.01"
                  min="0.01"
                  max="99.99"
                  value={discountInput}
                  onChange={(e) => {
                    setDiscountInput(e.target.value);
                    setFormError("");
                  }}
                  placeholder="Enter custom percentage (e.g. 12.5)"
                />
                <span className="ao-input-hint">
                  Choose a preset or enter a custom value between 0.01% and 99.99%.
                </span>
              </div>

              {/* Validity Mode */}
              <div className="ao-field-group">
                <span className="ao-field-label">Offer Validity</span>
                <div className="ao-validity-options">
                  <button
                    type="button"
                    className={`ao-validity-option ${
                      validityMode === VALIDITY_MODES.NO_EXPIRY ? "selected" : ""
                    }`}
                    onClick={() => handleSelectMode(VALIDITY_MODES.NO_EXPIRY)}
                  >
                    <span className="ao-radio-dot" />
                    <div>
                      <strong>No expiry</strong>
                      <span>Starts immediately and remains active until manually deactivated.</span>
                    </div>
                  </button>

                  <button
                    type="button"
                    className={`ao-validity-option ${
                      validityMode === VALIDITY_MODES.CUSTOM_RANGE ? "selected" : ""
                    }`}
                    onClick={() => handleSelectMode(VALIDITY_MODES.CUSTOM_RANGE)}
                  >
                    <span className="ao-radio-dot" />
                    <div>
                      <strong>Custom date range</strong>
                      <span>
                        Remains scheduled until the start date and expires automatically after
                        the end date.
                      </span>
                    </div>
                  </button>

                  <button
                    type="button"
                    className={`ao-validity-option ${
                      validityMode === VALIDITY_MODES.IMMEDIATE_EXPIRY ? "selected" : ""
                    }`}
                    onClick={() => handleSelectMode(VALIDITY_MODES.IMMEDIATE_EXPIRY)}
                  >
                    <span className="ao-radio-dot" />
                    <div>
                      <strong>Start immediately with expiry</strong>
                      <span>Becomes active immediately and expires automatically on your chosen date.</span>
                    </div>
                  </button>
                </div>
              </div>

              {/* Dynamic Date Fields */}
              {validityMode === VALIDITY_MODES.CUSTOM_RANGE && (
                <div className="ao-date-grid">
                  <div className="ao-field-group">
                    <label className="ao-field-label" htmlFor="ao-start-date">
                      Start Date
                    </label>
                    <input
                      id="ao-start-date"
                      type="date"
                      className="ao-input"
                      value={startDateInput}
                      onChange={(e) => {
                        setStartDateInput(e.target.value);
                        setFormError("");
                      }}
                    />
                  </div>
                  <div className="ao-field-group">
                    <label className="ao-field-label" htmlFor="ao-end-date">
                      End Date
                    </label>
                    <input
                      id="ao-end-date"
                      type="date"
                      className="ao-input"
                      min={startDateInput || getTodayDateString()}
                      value={endDateInput}
                      onChange={(e) => {
                        setEndDateInput(e.target.value);
                        setFormError("");
                      }}
                    />
                  </div>
                </div>
              )}

              {validityMode === VALIDITY_MODES.IMMEDIATE_EXPIRY && (
                <div className="ao-field-group">
                  <label className="ao-field-label" htmlFor="ao-expiry-date">
                    Expiry Date
                  </label>
                  <input
                    id="ao-expiry-date"
                    type="date"
                    className="ao-input"
                    min={getTodayDateString()}
                    value={endDateInput}
                    onChange={(e) => {
                      setEndDateInput(e.target.value);
                      setFormError("");
                    }}
                  />
                </div>
              )}

              {/* Live Price Preview */}
              <div className="ao-preview-box">
                <div className="ao-preview-title">Live Price Preview</div>
                <div className="ao-preview-row">
                  <span>Original artist fee</span>
                  <span>{formatINR(preview.original)}</span>
                </div>
                <div className="ao-preview-row">
                  <span>Discount</span>
                  <span>{preview.valid ? formatPercent(preview.pct) : "—"}</span>
                </div>
                <div className="ao-preview-row">
                  <span>Amount saved</span>
                  <span style={{ color: preview.valid ? "#4ade80" : undefined }}>
                    {preview.valid ? formatINR(preview.discountAmount) : "—"}
                  </span>
                </div>
                <div className="ao-preview-row total">
                  <span>Final offer price</span>
                  <span>{formatINR(preview.finalPrice)}</span>
                </div>
                <div className="ao-preview-note">
                  Preview only. The final discounted price is calculated on the server.
                </div>
              </div>

              <div className="ao-modal-footer">
                <button
                  type="button"
                  className="ao-btn ao-btn-secondary"
                  onClick={closeModal}
                  disabled={submitting}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="ao-btn ao-btn-primary"
                  disabled={submitting}
                >
                  {submitting && <Loader2 size={16} className="ao-spin" />}
                  {editingOffer ? "Save Changes" : "Create Offer"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Confirmation Modal for Activate / Deactivate */}
      {confirmState.open && confirmState.offer && (
        <div
          className="ao-modal-overlay"
          role="dialog"
          aria-modal="true"
          aria-labelledby="ao-confirm-title"
          onClick={closeToggleConfirm}
        >
          <div className="ao-modal ao-modal-sm" onClick={(e) => e.stopPropagation()}>
            <div className="ao-modal-header">
              <div>
                <h2 id="ao-confirm-title">
                  {confirmState.targetActive ? "Activate Offer?" : "Deactivate Offer?"}
                </h2>
                <p>
                  {formatPercent(confirmState.offer.discount_percentage)} off (
                  {formatINR(confirmState.offer.original_price)} →{" "}
                  {formatINR(confirmState.offer.discounted_price)})
                </p>
              </div>
              <button
                type="button"
                className="ao-icon-btn"
                onClick={closeToggleConfirm}
                aria-label="Close confirmation"
                disabled={confirmState.busy}
              >
                <X size={18} />
              </button>
            </div>

            {confirmState.error && (
              <div className="ao-alert ao-alert-error" role="alert" style={{ marginBottom: 14 }}>
                <div className="ao-alert-body">
                  <AlertCircle size={17} />
                  <span>{confirmState.error}</span>
                </div>
              </div>
            )}

            <p className="ao-confirm-text">
              {confirmState.targetActive
                ? "Activating this offer will make it your artist profile's active or scheduled offer based on its validity dates."
                : "Deactivating this offer will stop it immediately. Your original starting fee remains unchanged."}
            </p>

            <div className="ao-modal-footer">
              <button
                type="button"
                className="ao-btn ao-btn-secondary"
                onClick={closeToggleConfirm}
                disabled={confirmState.busy}
              >
                Cancel
              </button>
              <button
                type="button"
                className={`ao-btn ${confirmState.targetActive ? "ao-btn-primary" : "ao-btn-danger"}`}
                onClick={handleConfirmToggle}
                disabled={confirmState.busy}
              >
                {confirmState.busy && <Loader2 size={16} className="ao-spin" />}
                {confirmState.targetActive ? "Confirm Activate" : "Confirm Deactivate"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
