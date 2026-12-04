import { useState, useEffect, useCallback } from "react";
import { Search, Eye, EyeOff, ShieldAlert, CheckCircle2, Ban, Users, MapPin, X } from "lucide-react";
import {
  fetchAdminTeams,
  fetchAdminTeamDetail,
  toggleAdminTeamStatus,
} from "../../services/adminService";

export default function AdminTeamsView() {
  const [teams, setTeams] = useState([]);
  const [summary, setSummary] = useState({ total: 0, active: 0, inactive: 0, publicly_visible: 0 });
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("all");
  const [page, setPage] = useState(1);
  const [message, setMessage] = useState("");
  const [errorMsg, setErrorMsg] = useState("");
  const [actionLoading, setActionLoading] = useState(null);

  const [selectedTeam, setSelectedTeam] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const loadTeams = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchAdminTeams({ search, status, page });
      setTeams(data.teams || []);
      setTotalCount(data.total_count || 0);
      if (data.summary) setSummary(data.summary);
      setErrorMsg("");
    } catch (err) {
      setErrorMsg(err.message || "Failed to load collaboration teams.");
    } finally {
      setLoading(false);
    }
  }, [search, status, page]);

  useEffect(() => {
    loadTeams();
  }, [loadTeams]);

  async function handleViewDetail(teamId) {
    setDetailLoading(true);
    setSelectedTeam({ id: teamId });
    try {
      const data = await fetchAdminTeamDetail(teamId);
      setSelectedTeam(data.team || null);
    } catch (err) {
      setErrorMsg(err.message || "Failed to load team details.");
      setSelectedTeam(null);
    } finally {
      setDetailLoading(false);
    }
  }

  async function handleToggle(teamId, action) {
    setActionLoading(`${teamId}-${action}`);
    try {
      const res = await toggleAdminTeamStatus(teamId, action);
      setMessage(res.message);
      setErrorMsg("");
      setTeams((prev) =>
        prev.map((t) =>
          t.id === teamId
            ? { ...t, is_active: res.is_active, is_publicly_visible: res.is_publicly_visible }
            : t
        )
      );
      if (selectedTeam && selectedTeam.id === teamId) {
        setSelectedTeam((prev) => ({
          ...prev,
          is_active: res.is_active,
          is_publicly_visible: res.is_publicly_visible,
        }));
      }
      loadTeams();
    } catch (err) {
      setErrorMsg(err.message || "Failed to update team status.");
    } finally {
      setActionLoading(null);
    }
  }

  return (
    <div>
      <div className="admin-page-header">
        <div>
          <h1 className="admin-page-title">Collaboration Teams</h1>
          <p className="admin-page-subtitle">
            Inspect and moderate artist collaboration teams, member invitations, and shared service-district coverage.
            Total: {summary.total} · Active: {summary.active} · Public: {summary.publicly_visible} · Suspended: {summary.inactive}
          </p>
        </div>
      </div>

      {message && (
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
          {message}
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

      {/* Toolbar */}
      <div className="admin-toolbar">
        <div className="admin-toolbar-group">
          <div className="admin-search-box" style={{ width: "280px" }}>
            <Search size={15} className="admin-search-icon" />
            <input
              type="text"
              className="admin-search-input"
              placeholder="Search team, owner, or username..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
            />
          </div>

          <div className="admin-filter-tabs">
            {[
              { id: "all", label: "All" },
              { id: "active", label: "Active" },
              { id: "inactive", label: "Suspended" },
              { id: "public", label: "Public" },
              { id: "hidden", label: "Hidden" },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                className={`admin-filter-tab ${status === tab.id ? "active" : ""}`}
                onClick={() => {
                  setStatus(tab.id);
                  setPage(1);
                }}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Table */}
      <div className="admin-card">
        {loading ? (
          <div style={{ padding: "32px", textAlign: "center", color: "var(--admin-text-muted)" }}>
            Loading collaboration teams...
          </div>
        ) : teams.length === 0 ? (
          <div style={{ padding: "40px", textAlign: "center", color: "var(--admin-text-muted)" }}>
            <Users size={30} style={{ marginBottom: "8px", opacity: 0.6 }} />
            <div>No collaboration teams match the current filter.</div>
          </div>
        ) : (
          <div className="admin-table-container">
            <table className="admin-table">
              <thead>
                <tr>
                  <th>Team</th>
                  <th>Owner</th>
                  <th>Members</th>
                  <th>Shared Coverage</th>
                  <th>Status</th>
                  <th style={{ textAlign: "right" }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {teams.map((team) => (
                  <tr key={team.id}>
                    <td>
                      <div style={{ fontWeight: 600, color: "#fff" }}>{team.name}</div>
                      <div style={{ fontSize: "0.8rem", color: "var(--admin-text-muted)" }}>
                        {team.category_name} · Created {team.created_at}
                      </div>
                    </td>
                    <td>
                      <div style={{ fontWeight: 500 }}>{team.owner?.stage_name}</div>
                      <div style={{ fontSize: "0.8rem", color: "var(--admin-text-muted)" }}>
                        @{team.owner?.username}
                      </div>
                    </td>
                    <td>
                      <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                        <span className="admin-status-pill active">{team.active_members_count} active</span>
                        {team.pending_invites_count > 0 && (
                          <span className="admin-status-pill pending">{team.pending_invites_count} pending</span>
                        )}
                      </div>
                      <div style={{ fontSize: "0.78rem", color: "var(--admin-text-muted)", marginTop: "4px" }}>
                        {team.packages_count} packages · {team.bookings_count} bookings
                      </div>
                    </td>
                    <td>
                      <div style={{ fontWeight: 500 }}>
                        {team.shared_coverage?.count > 0
                          ? `${team.shared_coverage.count} district${team.shared_coverage.count === 1 ? "" : "s"}`
                          : "No common coverage"}
                      </div>
                      {team.shared_coverage?.states?.length > 0 && (
                        <div style={{ fontSize: "0.78rem", color: "var(--admin-text-muted)" }}>
                          {team.shared_coverage.states.join(", ")}
                        </div>
                      )}
                    </td>
                    <td>
                      <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                        <span className={`admin-status-pill ${team.is_active ? "active" : "inactive"}`}>
                          {team.is_active ? "Active" : "Suspended"}
                        </span>
                        <span className={`admin-status-pill ${team.is_publicly_visible ? "info" : "warning"}`}>
                          {team.is_publicly_visible ? "Public" : "Hidden"}
                        </span>
                      </div>
                      {!team.is_eligible && (
                        <div style={{ fontSize: "0.76rem", color: "var(--admin-status-warning)", marginTop: "4px", display: "flex", alignItems: "center", gap: "4px" }}>
                          <ShieldAlert size={12} /> {team.eligibility_reason}
                        </div>
                      )}
                    </td>
                    <td>
                      <div style={{ display: "flex", justifyContent: "flex-end", gap: "8px", flexWrap: "wrap" }}>
                        <button
                          type="button"
                          className="admin-btn admin-btn-secondary admin-btn-sm"
                          onClick={() => handleViewDetail(team.id)}
                        >
                          <Eye size={14} /> View
                        </button>
                        <button
                          type="button"
                          className={`admin-btn admin-btn-sm ${team.is_publicly_visible ? "admin-btn-secondary" : "admin-btn-primary"}`}
                          disabled={actionLoading === `${team.id}-toggle_visibility`}
                          onClick={() => handleToggle(team.id, "toggle_visibility")}
                        >
                          {team.is_publicly_visible ? <EyeOff size={14} /> : <Eye size={14} />}
                          {team.is_publicly_visible ? "Hide" : "Show"}
                        </button>
                        <button
                          type="button"
                          className={`admin-btn admin-btn-sm ${team.is_active ? "admin-btn-danger" : "admin-btn-success"}`}
                          disabled={actionLoading === `${team.id}-toggle_active`}
                          onClick={() => handleToggle(team.id, "toggle_active")}
                        >
                          {team.is_active ? <Ban size={14} /> : <CheckCircle2 size={14} />}
                          {team.is_active ? "Suspend" : "Activate"}
                        </button>
                      </div>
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
              Page {page} · {totalCount} total teams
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

      {/* Team Detail Modal */}
      {selectedTeam && (
        <div className="admin-modal-overlay" onClick={() => setSelectedTeam(null)}>
          <div className="admin-modal-card wide" onClick={(e) => e.stopPropagation()}>
            <div className="admin-modal-header">
              <h3 className="admin-modal-title">
                {detailLoading ? "Loading team details..." : selectedTeam.name}
              </h3>
              <button
                type="button"
                className="admin-modal-close-btn"
                onClick={() => setSelectedTeam(null)}
                aria-label="Close modal"
              >
                <X size={18} />
              </button>
            </div>
            <div className="admin-modal-body">
              {detailLoading ? (
                <div style={{ padding: "24px", textAlign: "center", color: "var(--admin-text-muted)" }}>
                  Loading...
                </div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: "18px" }}>
                  <div>
                    <div style={{ fontSize: "0.82rem", color: "var(--admin-text-muted)", marginBottom: "4px" }}>
                      Owner: <strong style={{ color: "#fff" }}>{selectedTeam.owner?.stage_name}</strong> (@{selectedTeam.owner?.username}) · {selectedTeam.category_name}
                    </div>
                    {selectedTeam.description && (
                      <p style={{ margin: "6px 0 0", color: "#d1d5db", fontSize: "0.9rem" }}>
                        {selectedTeam.description}
                      </p>
                    )}
                  </div>

                  {/* Shared Coverage */}
                  <div style={{ background: "rgba(255,255,255,0.03)", border: "1px solid var(--admin-border)", borderRadius: "8px", padding: "12px 14px" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: "6px", fontWeight: 600, marginBottom: "8px" }}>
                      <MapPin size={15} color="#FF5722" />
                      <span>
                        Shared Service Coverage ({selectedTeam.shared_coverage?.count || 0} districts)
                      </span>
                    </div>
                    {selectedTeam.shared_coverage?.districts?.length > 0 ? (
                      <div style={{ display: "flex", flexWrap: "wrap", gap: "6px" }}>
                        {selectedTeam.shared_coverage.districts.map((d) => (
                          <span
                            key={d.id}
                            style={{
                              fontSize: "0.78rem",
                              padding: "3px 9px",
                              borderRadius: "6px",
                              background: "#232632",
                              color: "#e5e7eb",
                              border: "1px solid #323646",
                            }}
                          >
                            {d.name} ({d.state_name})
                          </span>
                        ))}
                      </div>
                    ) : (
                      <div style={{ fontSize: "0.85rem", color: "var(--admin-text-muted)" }}>
                        {selectedTeam.shared_coverage?.message || "No common service coverage."}
                      </div>
                    )}
                  </div>

                  {/* Members & Invitations */}
                  <div>
                    <h4 style={{ margin: "0 0 8px", fontSize: "0.95rem" }}>
                      Members &amp; Invitations ({selectedTeam.members?.length || 0})
                    </h4>
                    <div className="admin-table-container">
                      <table className="admin-table">
                        <thead>
                          <tr>
                            <th>Artist</th>
                            <th>Role</th>
                            <th>Status</th>
                            <th>Invited By / Joined</th>
                          </tr>
                        </thead>
                        <tbody>
                          {(selectedTeam.members || []).map((m) => (
                            <tr key={m.id}>
                              <td>
                                <div style={{ fontWeight: 500 }}>{m.stage_name}</div>
                                <div style={{ fontSize: "0.78rem", color: "var(--admin-text-muted)" }}>
                                  @{m.username} · {m.category_name}
                                </div>
                              </td>
                              <td style={{ textTransform: "capitalize" }}>{m.role}</td>
                              <td>
                                <span className={`admin-status-pill ${m.status}`}>
                                  {m.status}
                                </span>
                              </td>
                              <td style={{ fontSize: "0.82rem", color: "var(--admin-text-muted)" }}>
                                {m.joined_at ? `Joined ${m.joined_at}` : m.invited_by ? `Invited by ${m.invited_by}` : m.created_at}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </div>
              )}
            </div>
            <div className="admin-modal-footer">
              <button
                type="button"
                className="admin-btn admin-btn-secondary"
                onClick={() => setSelectedTeam(null)}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
