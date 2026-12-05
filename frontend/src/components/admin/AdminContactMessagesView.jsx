import { useState, useEffect, useCallback } from "react";
import { Search, Mail, Eye, Send, X } from "lucide-react";
import {
  fetchAdminContactMessages,
  fetchAdminContactMessageDetail,
  updateAdminContactMessage,
} from "../../services/adminService";

const STATUS_OPTIONS = [
  { value: "new", label: "New" },
  { value: "in_progress", label: "In Progress" },
  { value: "resolved", label: "Resolved" },
  { value: "closed", label: "Closed" },
];

const CATEGORY_OPTIONS = [
  { value: "all", label: "All Categories" },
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

export default function AdminContactMessagesView() {
  const [messages, setMessages] = useState([]);
  const [summary, setSummary] = useState({ total: 0, new: 0, in_progress: 0, resolved: 0, closed: 0 });
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [page, setPage] = useState(1);
  const [bannerMsg, setBannerMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  const [selectedMsg, setSelectedMsg] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [editStatus, setEditStatus] = useState("new");
  const [editNotes, setEditNotes] = useState("");
  const [editResponse, setEditResponse] = useState("");
  const [saving, setSaving] = useState(false);

  const loadMessages = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchAdminContactMessages({
        search,
        status: statusFilter,
        category: categoryFilter,
        page,
      });
      setMessages(data.messages || []);
      setTotalCount(data.total_count || 0);
      if (data.summary) setSummary(data.summary);
      setErrorMsg("");
    } catch (err) {
      setErrorMsg(err.message || "Failed to load contact messages.");
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, categoryFilter, page]);

  useEffect(() => {
    loadMessages();
  }, [loadMessages]);

  async function handleOpenDetail(msgId) {
    setDetailLoading(true);
    setSelectedMsg({ id: msgId });
    try {
      const data = await fetchAdminContactMessageDetail(msgId);
      const item = data.contact_message;
      setSelectedMsg(item);
      setEditStatus(item.status || "new");
      setEditNotes(item.admin_notes || "");
      setEditResponse(item.admin_response || "");
    } catch (err) {
      setErrorMsg(err.message || "Failed to load message details.");
      setSelectedMsg(null);
    } finally {
      setDetailLoading(false);
    }
  }

  async function handleSaveUpdate(e) {
    e.preventDefault();
    if (!selectedMsg?.id) return;
    setSaving(true);
    try {
      const res = await updateAdminContactMessage(selectedMsg.id, {
        status: editStatus,
        admin_notes: editNotes,
        admin_response: editResponse,
        send_response: Boolean(editResponse.trim()),
      });
      setBannerMsg(
        res.email_sent
          ? `${res.message} Email response sent to ${selectedMsg.email}.`
          : res.message
      );
      setErrorMsg("");
      setSelectedMsg(null);
      loadMessages();
    } catch (err) {
      setErrorMsg(err.message || "Failed to update contact message.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div>
      <div className="admin-page-header">
        <div>
          <h1 className="admin-page-title">Contact Messages</h1>
          <p className="admin-page-subtitle">
            Manage public and customer Contact Us enquiries. Total: {summary.total} · New: {summary.new} · In Progress: {summary.in_progress} · Resolved: {summary.resolved}
          </p>
        </div>
      </div>

      {bannerMsg && (
        <div
          style={{
            padding: "10px 16px",
            background: "rgba(16, 185, 129, 0.15)",
            color: "var(--admin-status-success)",
            borderRadius: "6px",
            marginBottom: "16px",
            fontSize: "0.94rem",
          }}
        >
          {bannerMsg}
        </div>
      )}

      {errorMsg && (
        <div
          style={{
            padding: "10px 16px",
            background: "rgba(239, 68, 68, 0.15)",
            color: "var(--admin-status-danger)",
            borderRadius: "6px",
            marginBottom: "16px",
            fontSize: "0.94rem",
          }}
        >
          {errorMsg}
        </div>
      )}

      <div className="admin-toolbar">
        <div className="admin-toolbar-group" style={{ flexWrap: "wrap" }}>
          <div className="admin-search-box" style={{ width: "270px" }}>
            <Search size={15} className="admin-search-icon" />
            <input
              type="text"
              className="admin-search-input"
              placeholder="Search ref #, name, or email..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
            />
          </div>

          <select
            className="admin-select"
            value={categoryFilter}
            onChange={(e) => {
              setCategoryFilter(e.target.value);
              setPage(1);
            }}
          >
            {CATEGORY_OPTIONS.map((c) => (
              <option key={c.value} value={c.value}>
                {c.label}
              </option>
            ))}
          </select>

          <div className="admin-filter-tabs">
            {[{ value: "all", label: "All" }, ...STATUS_OPTIONS].map((s) => (
              <button
                key={s.value}
                type="button"
                className={`admin-filter-tab ${statusFilter === s.value ? "active" : ""}`}
                onClick={() => {
                  setStatusFilter(s.value);
                  setPage(1);
                }}
              >
                {s.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="admin-card">
        {loading ? (
          <div style={{ padding: "32px", textAlign: "center", color: "var(--admin-text-muted)" }}>
            Loading contact messages...
          </div>
        ) : messages.length === 0 ? (
          <div style={{ padding: "40px", textAlign: "center", color: "var(--admin-text-muted)" }}>
            <Mail size={28} style={{ marginBottom: "8px", opacity: 0.6 }} />
            <div>No contact messages match the current filters.</div>
          </div>
        ) : (
          <div className="admin-table-container">
            <table className="admin-table">
              <thead>
                <tr>
                  <th>Reference</th>
                  <th>Submitter</th>
                  <th>Category</th>
                  <th>Status</th>
                  <th>Submitted</th>
                  <th style={{ textAlign: "right" }}>Action</th>
                </tr>
              </thead>
              <tbody>
                {messages.map((m) => (
                  <tr key={m.id}>
                    <td style={{ fontFamily: "monospace", fontWeight: 600, color: "#ff8a65" }}>
                      {m.reference_number}
                    </td>
                    <td>
                      <div style={{ fontWeight: 500, color: "#fff" }}>{m.full_name}</div>
                      <div style={{ fontSize: "0.8rem", color: "var(--admin-text-muted)" }}>
                        {m.email} {m.username ? `(@${m.username})` : "(Guest)"}
                      </div>
                    </td>
                    <td>{m.category_display}</td>
                    <td>
                      <span
                        className={`admin-status-pill ${
                          m.status === "resolved"
                            ? "active"
                            : m.status === "in_progress"
                              ? "pending"
                              : m.status === "closed"
                                ? "inactive"
                                : "info"
                        }`}
                      >
                        {m.status_display}
                      </span>
                    </td>
                    <td style={{ fontSize: "0.82rem", color: "var(--admin-text-muted)" }}>
                      {m.created_at}
                    </td>
                    <td style={{ textAlign: "right" }}>
                      <button
                        type="button"
                        className="admin-btn admin-btn-secondary admin-btn-sm"
                        onClick={() => handleOpenDetail(m.id)}
                      >
                        <Eye size={14} /> Inspect
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {totalCount > 20 && (
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "14px 18px", borderTop: "1px solid var(--admin-border)" }}>
            <span style={{ fontSize: "0.85rem", color: "var(--admin-text-muted)" }}>
              Page {page} · {totalCount} total messages
            </span>
            <div style={{ display: "flex", gap: "8px" }}>
              <button
                type="button"
                className="admin-btn admin-btn-secondary admin-btn-sm"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                Previous
              </button>
              <button
                type="button"
                className="admin-btn admin-btn-secondary admin-btn-sm"
                disabled={page * 20 >= totalCount}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>

      {selectedMsg && (
        <div className="admin-modal-overlay" onClick={() => setSelectedMsg(null)}>
          <div className="admin-modal-card wide" onClick={(e) => e.stopPropagation()}>
            <div className="admin-modal-header">
              <h3 className="admin-modal-title">
                {detailLoading ? "Loading enquiry..." : `Enquiry ${selectedMsg.reference_number}`}
              </h3>
              <button
                type="button"
                className="admin-modal-close-btn"
                onClick={() => setSelectedMsg(null)}
                aria-label="Close modal"
              >
                <X size={18} />
              </button>
            </div>
            <div className="admin-modal-body">
              {detailLoading ? (
                <div style={{ padding: "24px", textAlign: "center" }}>Loading...</div>
              ) : (
                <form onSubmit={handleSaveUpdate} style={{ display: "flex", flexDirection: "column", gap: "14px" }}>
                  <div style={{ fontSize: "0.86rem", color: "var(--admin-text-muted)" }}>
                    From <strong style={{ color: "#fff" }}>{selectedMsg.full_name}</strong> ({selectedMsg.email}) ·{" "}
                    {selectedMsg.category_display} · {selectedMsg.created_at}
                  </div>
                  <div style={{ background: "rgba(255,255,255,0.03)", border: "1px solid var(--admin-border)", borderRadius: "8px", padding: "12px", color: "#e5e7eb", fontSize: "0.9rem", whiteSpace: "pre-wrap" }}>
                    {selectedMsg.message}
                  </div>

                  <div>
                    <label style={{ display: "block", fontSize: "0.82rem", marginBottom: "6px" }}>Status</label>
                    <select
                      className="admin-select"
                      style={{ width: "100%" }}
                      value={editStatus}
                      onChange={(e) => setEditStatus(e.target.value)}
                    >
                      {STATUS_OPTIONS.map((s) => (
                        <option key={s.value} value={s.value}>
                          {s.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label style={{ display: "block", fontSize: "0.82rem", marginBottom: "6px" }}>
                      Internal Admin Notes (private)
                    </label>
                    <textarea
                      className="admin-textarea"
                      rows={3}
                      value={editNotes}
                      onChange={(e) => setEditNotes(e.target.value)}
                      placeholder="Internal notes for moderators..."
                    />
                  </div>

                  <div>
                    <label style={{ display: "block", fontSize: "0.82rem", marginBottom: "6px" }}>
                      Response to Submitter (sends email when provided)
                    </label>
                    <textarea
                      className="admin-textarea"
                      rows={4}
                      value={editResponse}
                      onChange={(e) => setEditResponse(e.target.value)}
                      placeholder="Write a helpful response to send to the user..."
                    />
                  </div>

                  <div className="admin-modal-footer" style={{ padding: 0, border: "none" }}>
                    <button
                      type="button"
                      className="admin-btn admin-btn-secondary"
                      onClick={() => setSelectedMsg(null)}
                      disabled={saving}
                    >
                      Cancel
                    </button>
                    <button type="submit" className="admin-btn admin-btn-primary" disabled={saving}>
                      <Send size={14} /> {saving ? "Saving..." : "Save & Send"}
                    </button>
                  </div>
                </form>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
