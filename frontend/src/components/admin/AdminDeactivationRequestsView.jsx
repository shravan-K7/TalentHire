import { useState, useEffect, useCallback } from "react";
import { UserX, Search, CheckCircle, XCircle, Clock, AlertTriangle } from "lucide-react";
import {
  fetchAdminDeactivationRequests,
  respondAdminDeactivationRequest,
} from "../../services/adminService";

const STATUS_BADGE_MAP = {
  pending: { label: "Pending Approval", color: "#fbbf24", bg: "rgba(251, 191, 36, 0.14)" },
  approved: { label: "Approved", color: "#34d399", bg: "rgba(52, 211, 153, 0.14)" },
  rejected: { label: "Rejected", color: "#f87171", bg: "rgba(248, 113, 113, 0.14)" },
  cancelled: { label: "Cancelled by User", color: "#9ca3af", bg: "rgba(156, 163, 175, 0.14)" },
  auto_deleted: { label: "Auto-Deleted (7d)", color: "#fb7185", bg: "rgba(251, 113, 133, 0.14)" },
};

export default function AdminDeactivationRequestsView({ onCountChange }) {
  const [requests, setRequests] = useState([]);
  const [counts, setCounts] = useState({});
  const [statusFilter, setStatusFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionMsg, setActionMsg] = useState("");
  const [processingId, setProcessingId] = useState(null);
  const [notesMap, setNotesMap] = useState({});

  const loadRequests = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await fetchAdminDeactivationRequests({
        status: statusFilter,
        search,
      });
      setRequests(data.requests || []);
      setCounts(data.counts || {});
    } catch (err) {
      setError(err.message || "Failed to load deactivation requests.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, search]);

  useEffect(() => {
    loadRequests();
  }, [loadRequests]);

  async function handleRespond(reqId, action) {
    setProcessingId(reqId);
    setError("");
    setActionMsg("");
    try {
      const res = await respondAdminDeactivationRequest(reqId, {
        action,
        admin_notes: notesMap[reqId] || "",
      });
      setActionMsg(res.message || "Request updated.");
      await loadRequests();
      if (onCountChange) onCountChange();
    } catch (err) {
      setError(err.message || "Failed to process deactivation request.");
    } finally {
      setProcessingId(null);
    }
  }

  const tabs = [
    { id: "all", label: `All (${counts.total || 0})` },
    { id: "pending", label: `Pending (${counts.pending || 0})` },
    { id: "approved", label: `Approved (${counts.approved || 0})` },
    { id: "auto_deleted", label: `Auto-Deleted (${counts.auto_deleted || 0})` },
    { id: "rejected", label: `Rejected (${counts.rejected || 0})` },
    { id: "cancelled", label: `Cancelled (${counts.cancelled || 0})` },
  ];

  return (
    <div>
      <div className="admin-page-header">
        <div>
          <h1 className="admin-page-title" style={{ display: "flex", alignItems: "center", gap: "10px" }}>
            <UserX size={22} color="#FF5722" />
            Account Deactivation Requests
          </h1>
          <p className="admin-page-subtitle">
            Review customer deactivation requests. Unreviewed requests auto-delete after 7 days.
          </p>
        </div>
      </div>

      <div className="admin-toolbar" style={{ flexWrap: "wrap", gap: "12px", marginBottom: "18px" }}>
        <div className="admin-toolbar-group" style={{ flexWrap: "wrap", gap: "8px" }}>
          {tabs.map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setStatusFilter(tab.id)}
              style={{
                padding: "7px 14px",
                borderRadius: "999px",
                border: statusFilter === tab.id ? "1px solid #FF5722" : "1px solid #2e3240",
                background: statusFilter === tab.id ? "rgba(255, 87, 34, 0.16)" : "#181a22",
                color: statusFilter === tab.id ? "#FF8A65" : "#d1d5db",
                fontSize: "0.84rem",
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="admin-search-box" style={{ minWidth: "240px", flex: "1 1 240px", maxWidth: "340px" }}>
          <Search size={15} className="admin-search-icon" />
          <input
            type="text"
            className="admin-search-input"
            placeholder="Search username, email, reason..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
      </div>

      {error && (
        <div
          style={{
            padding: "10px 14px",
            borderRadius: "8px",
            background: "rgba(239, 68, 68, 0.14)",
            border: "1px solid rgba(239, 68, 68, 0.4)",
            color: "#fca5a5",
            marginBottom: "14px",
          }}
        >
          {error}
        </div>
      )}

      {actionMsg && (
        <div
          style={{
            padding: "10px 14px",
            borderRadius: "8px",
            background: "rgba(16, 185, 129, 0.14)",
            border: "1px solid rgba(16, 185, 129, 0.4)",
            color: "#6ee7b7",
            marginBottom: "14px",
          }}
        >
          {actionMsg}
        </div>
      )}

      {loading ? (
        <div style={{ padding: "40px", textAlign: "center", color: "#9ca3af" }}>
          Loading deactivation requests...
        </div>
      ) : requests.length === 0 ? (
        <div
          style={{
            padding: "40px",
            textAlign: "center",
            color: "#9ca3af",
            background: "#16181f",
            borderRadius: "12px",
            border: "1px solid #262934",
          }}
        >
          No deactivation requests match the selected filter.
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
          {requests.map((item) => {
            const badge = STATUS_BADGE_MAP[item.status] || STATUS_BADGE_MAP.pending;
            const isPending = item.status === "pending";
            return (
              <div
                key={item.id}
                style={{
                  background: "#16181f",
                  border: "1px solid #262934",
                  borderRadius: "12px",
                  padding: "16px 18px",
                  display: "flex",
                  flexDirection: "column",
                  gap: "10px",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "10px", alignItems: "center" }}>
                  <div>
                    <strong style={{ color: "#ffffff", fontSize: "1rem" }}>{item.username || `User #${item.user_id}`}</strong>
                    <span style={{ color: "#9ca3af", marginLeft: "10px", fontSize: "0.86rem" }}>
                      {item.email} · {item.role}
                    </span>
                  </div>
                  <span
                    style={{
                      padding: "4px 10px",
                      borderRadius: "999px",
                      fontSize: "0.78rem",
                      fontWeight: 700,
                      color: badge.color,
                      background: badge.bg,
                    }}
                  >
                    {badge.label}
                  </span>
                </div>

                <div style={{ display: "flex", flexWrap: "wrap", gap: "16px", fontSize: "0.84rem", color: "#9ca3af" }}>
                  <span>
                    Requested:{" "}
                    {item.requested_at
                      ? new Date(item.requested_at).toLocaleString("en-IN")
                      : "—"}
                  </span>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: "5px", color: isPending ? "#fbbf24" : "#9ca3af" }}>
                    <Clock size={14} />
                    Scheduled Deletion:{" "}
                    {item.scheduled_deletion_at
                      ? new Date(item.scheduled_deletion_at).toLocaleDateString("en-IN")
                      : "—"}
                    {isPending ? ` (${item.days_remaining}d left)` : ""}
                  </span>
                  {item.active_bookings_count > 0 && (
                    <span style={{ display: "inline-flex", alignItems: "center", gap: "5px", color: "#f87171", fontWeight: 600 }}>
                      <AlertTriangle size={14} />
                      {item.active_bookings_count} active booking(s)
                    </span>
                  )}
                </div>

                {item.reason && (
                  <p style={{ margin: 0, fontSize: "0.88rem", color: "#d1d5db" }}>
                    <strong>Reason:</strong> {item.reason}
                  </p>
                )}

                {item.admin_notes && !isPending && (
                  <p style={{ margin: 0, fontSize: "0.84rem", color: "#9ca3af" }}>
                    <strong>Admin Note:</strong> {item.admin_notes}
                    {item.reviewed_by ? ` (by ${item.reviewed_by})` : ""}
                  </p>
                )}

                {isPending && (
                  <div style={{ display: "flex", flexWrap: "wrap", gap: "10px", alignItems: "center", marginTop: "4px" }}>
                    <input
                      type="text"
                      placeholder="Optional admin note..."
                      value={notesMap[item.id] || ""}
                      onChange={(e) =>
                        setNotesMap((prev) => ({ ...prev, [item.id]: e.target.value }))
                      }
                      style={{
                        flex: "1 1 220px",
                        padding: "7px 10px",
                        borderRadius: "8px",
                        border: "1px solid #2e3240",
                        background: "#121318",
                        color: "#f3f4f6",
                        fontSize: "0.84rem",
                      }}
                    />
                    <button
                      type="button"
                      disabled={processingId === item.id}
                      onClick={() => handleRespond(item.id, "approve")}
                      style={{
                        display: "inline-flex",
                        alignItems: "center",
                        gap: "6px",
                        padding: "7px 14px",
                        borderRadius: "8px",
                        border: "none",
                        background: "#dc2626",
                        color: "#ffffff",
                        fontWeight: 600,
                        fontSize: "0.84rem",
                        cursor: "pointer",
                      }}
                    >
                      <CheckCircle size={15} />
                      {processingId === item.id ? "Processing..." : "Approve & Delete"}
                    </button>
                    <button
                      type="button"
                      disabled={processingId === item.id}
                      onClick={() => handleRespond(item.id, "reject")}
                      style={{
                        display: "inline-flex",
                        alignItems: "center",
                        gap: "6px",
                        padding: "7px 14px",
                        borderRadius: "8px",
                        border: "1px solid #374151",
                        background: "#1f2937",
                        color: "#e5e7eb",
                        fontWeight: 600,
                        fontSize: "0.84rem",
                        cursor: "pointer",
                      }}
                    >
                      <XCircle size={15} />
                      Reject
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
