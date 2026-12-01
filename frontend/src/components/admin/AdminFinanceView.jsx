import { useState, useEffect, useCallback } from "react";
import { Search } from "lucide-react";
import {
  fetchAdminTransactions,
  fetchAdminRefunds,
  fetchAdminTeamCancellations,
  fetchAdminTeamReconciliation,
  respondAdminTeamCancellation,
} from "../../services/adminService";

export default function AdminFinanceView({ initialTab = "transactions" }) {
  const [activeTab, setActiveTab] = useState(initialTab);
  const [transactions, setTransactions] = useState([]);
  const [refunds, setRefunds] = useState([]);
  const [teamCancellations, setTeamCancellations] = useState([]);
  const [reconciliations, setReconciliations] = useState([]);
  const [ledgerEntries, setLedgerEntries] = useState([]);
  const [actionLoadingId, setActionLoadingId] = useState(null);
  const [summary, setSummary] = useState({});
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");

  const loadFinanceData = useCallback(async () => {
    setLoading(true);
    try {
      if (activeTab === "refunds") {
        const [refData, cancelData] = await Promise.all([
          fetchAdminRefunds(),
          fetchAdminTeamCancellations(),
        ]);
        setRefunds(refData.refunds || []);
        setTeamCancellations(cancelData.cancellations || []);
      } else if (activeTab === "reconciliation") {
        const recData = await fetchAdminTeamReconciliation();
        setReconciliations(recData.reconciliations || []);
        setLedgerEntries(recData.ledger_entries || []);
      } else {
        const data = await fetchAdminTransactions({ search });
        setTransactions(data.transactions || []);
        setSummary(data.summary || {});
      }
    } catch (err) {
      console.error("Error loading financial data:", err);
    } finally {
      setLoading(false);
    }
  }, [activeTab, search]);

  useEffect(() => {
    loadFinanceData();
  }, [loadFinanceData]);

  async function handleTeamCancelAction(teamBookingId, action) {
    setActionLoadingId(teamBookingId);
    try {
      await respondAdminTeamCancellation(teamBookingId, action);
      await loadFinanceData();
    } catch (err) {
      console.error("Failed to review team cancellation:", err);
    } finally {
      setActionLoadingId(null);
    }
  }

  return (
    <div>
      <div className="admin-page-header">
        <div>
          <h1 className="admin-page-title">Financial Management</h1>
          <p className="admin-page-subtitle">
            Razorpay gateway settlement, 8% platform commissions, 92% artist earnings, and refund status.
          </p>
        </div>
      </div>

      {/* Financial Summary Cards */}
      <div className="admin-kpi-grid" style={{ gridTemplateColumns: "repeat(4, 1fr)" }}>
        <div className="admin-kpi-card">
          <div className="admin-kpi-label">Gross Transaction Volume</div>
          <div className="admin-kpi-value">₹{Number(summary.total_volume || 0).toLocaleString("en-IN")}</div>
        </div>

        <div className="admin-kpi-card">
          <div className="admin-kpi-label">TalentHire Commission (8%)</div>
          <div className="admin-kpi-value" style={{ color: "var(--admin-accent)" }}>
            ₹{Number(summary.total_commission || 0).toLocaleString("en-IN")}
          </div>
        </div>

        <div className="admin-kpi-card">
          <div className="admin-kpi-label">Artist Total Payouts (92%)</div>
          <div className="admin-kpi-value" style={{ color: "var(--admin-status-success)" }}>
            ₹{Number(summary.total_artist_payout || 0).toLocaleString("en-IN")}
          </div>
        </div>

        <div className="admin-kpi-card">
          <div className="admin-kpi-label">Successful Transactions</div>
          <div className="admin-kpi-value">{summary.successful_count || 0}</div>
        </div>
      </div>

      {/* Tabs */}
      <div className="admin-toolbar">
        <div className="admin-filter-tabs">
          <button
            type="button"
            className={`admin-filter-tab ${activeTab === "transactions" ? "active" : ""}`}
            onClick={() => setActiveTab("transactions")}
          >
            Razorpay Transactions
          </button>
          <button
            type="button"
            className={`admin-filter-tab ${activeTab === "refunds" ? "active" : ""}`}
            onClick={() => setActiveTab("refunds")}
          >
            Refunds & Cancellations
          </button>
          <button
            type="button"
            className={`admin-filter-tab ${activeTab === "reconciliation" ? "active" : ""}`}
            onClick={() => setActiveTab("reconciliation")}
          >
            Team Reconciliation
          </button>
        </div>

        {activeTab === "transactions" && (
          <div className="admin-search-box" style={{ width: "260px" }}>
            <Search size={15} className="admin-search-icon" />
            <input
              type="text"
              className="admin-search-input"
              placeholder="Search by order or txn ID..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        )}
      </div>

      {/* Table Content */}
      <div className="admin-panel-card">
        <div className="admin-table-wrapper">
          {activeTab === "transactions" ? (
            <table className="admin-table">
              <thead>
                <tr>
                  <th>Payment ID</th>
                  <th>Booking</th>
                  <th>Customer</th>
                  <th>Artist</th>
                  <th>Total Amount</th>
                  <th>Platform (8%)</th>
                  <th>Artist (92%)</th>
                  <th>Transaction ID</th>
                  <th>Status</th>
                  <th>Date</th>
                </tr>
              </thead>
              <tbody>
                {loading ? (
                  <tr>
                    <td colSpan="10" style={{ textAlign: "center", padding: "36px" }}>
                      <div className="admin-spinner" style={{ margin: "0 auto 10px" }} />
                      <span>Loading transactions...</span>
                    </td>
                  </tr>
                ) : transactions.length > 0 ? (
                  transactions.map((tx) => (
                    <tr key={tx.id}>
                      <td className="strong">#{tx.id}</td>
                      <td>{tx.booking_id}</td>
                      <td>{tx.customer}</td>
                      <td>{tx.artist}</td>
                      <td className="strong">₹{Number(tx.total_amount).toLocaleString("en-IN")}</td>
                      <td style={{ color: "var(--admin-accent)", fontWeight: 600 }}>
                        ₹{Number(tx.commission_amount).toLocaleString("en-IN")}
                      </td>
                      <td style={{ color: "var(--admin-status-success)", fontWeight: 600 }}>
                        ₹{Number(tx.artist_amount).toLocaleString("en-IN")}
                      </td>
                      <td>
                        <code style={{ fontSize: "0.92rem", color: "var(--admin-text-secondary)" }}>
                          {tx.transaction_id || tx.razorpay_order_id}
                        </code>
                      </td>
                      <td>
                        <span className={`admin-status-pill ${tx.status.toLowerCase()}`}>
                          {tx.status}
                        </span>
                      </td>
                      <td>{tx.created_at}</td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan="10" style={{ textAlign: "center", padding: "36px" }}>
                      No payment transactions recorded.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          ) : activeTab === "reconciliation" ? (
            <div>
              <h3 style={{ margin: "0 0 12px", fontSize: "1rem", color: "#fff" }}>
                Booking-Wise Financial Reconciliation
              </h3>
              <table className="admin-table">
                <thead>
                  <tr>
                    <th>Booking</th>
                    <th>Team</th>
                    <th>Customer</th>
                    <th>Gross Paid</th>
                    <th>Refunded</th>
                    <th>Net Commission (8%)</th>
                    <th>Net Artist Pool (92%)</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {reconciliations.length > 0 ? (
                    reconciliations.map((rec) => (
                      <tr key={rec.team_booking_id}>
                        <td className="strong">{rec.booking_ref}</td>
                        <td>{rec.team_name}</td>
                        <td>{rec.customer}</td>
                        <td>₹{Number(rec.gross_paid).toLocaleString("en-IN")}</td>
                        <td style={{ color: "#f59e0b" }}>₹{Number(rec.refunded_amount).toLocaleString("en-IN")}</td>
                        <td style={{ color: "var(--admin-accent)" }}>₹{Number(rec.net_commission).toLocaleString("en-IN")}</td>
                        <td style={{ color: "var(--admin-status-success)" }}>₹{Number(rec.net_artist_pool).toLocaleString("en-IN")}</td>
                        <td>
                          <span className={`admin-status-pill ${rec.payment_status.toLowerCase()}`}>
                            {rec.payment_status}
                          </span>
                        </td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan="8" style={{ textAlign: "center", padding: "24px", color: "#888" }}>
                        No team booking financial records found.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>

              <div style={{ marginTop: "28px", paddingTop: "18px", borderTop: "1px solid var(--admin-border)" }}>
                <h3 style={{ margin: "0 0 12px", fontSize: "1rem", color: "#fff" }}>
                  Immutable Commission & Allocation Ledger
                </h3>
                <table className="admin-table">
                  <thead>
                    <tr>
                      <th>Booking</th>
                      <th>Type</th>
                      <th>Party</th>
                      <th>Amount</th>
                      <th>Description</th>
                      <th>Date</th>
                    </tr>
                  </thead>
                  <tbody>
                    {ledgerEntries.length > 0 ? (
                      ledgerEntries.map((le) => {
                        const amt = Number(le.amount);
                        return (
                          <tr key={le.id}>
                            <td className="strong">{le.booking_ref}</td>
                            <td>{le.entry_type_display}</td>
                            <td>{le.artist_name}</td>
                            <td className="strong" style={{ color: amt >= 0 ? "#4ade80" : "#f59e0b" }}>
                              {amt >= 0 ? `+₹${amt.toLocaleString("en-IN")}` : `−₹${Math.abs(amt).toLocaleString("en-IN")}`}
                            </td>
                            <td>{le.description}</td>
                            <td>{le.created_at}</td>
                          </tr>
                        );
                      })
                    ) : (
                      <tr>
                        <td colSpan="6" style={{ textAlign: "center", padding: "24px", color: "#888" }}>
                          No ledger entries recorded yet.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          ) : (
            <div>
              <table className="admin-table">
                <thead>
                  <tr>
                    <th>Refund ID</th>
                    <th>Booking</th>
                    <th>Customer</th>
                    <th>Artist / Team</th>
                    <th>Refund Amount</th>
                    <th>Razorpay Refund ID</th>
                    <th>Status</th>
                    <th>Reason</th>
                    <th>Date</th>
                  </tr>
                </thead>
                <tbody>
                  {loading ? (
                    <tr>
                      <td colSpan="9" style={{ textAlign: "center", padding: "36px" }}>
                        <div className="admin-spinner" style={{ margin: "0 auto 10px" }} />
                        <span>Loading refunds...</span>
                      </td>
                    </tr>
                  ) : refunds.length > 0 ? (
                    refunds.map((rf) => (
                      <tr key={rf.id}>
                        <td className="strong">#RF-{rf.id}</td>
                        <td>{rf.booking_id}</td>
                        <td>{rf.customer}</td>
                        <td>{rf.artist}</td>
                        <td className="strong" style={{ color: "var(--admin-status-warning)" }}>
                          ₹{Number(rf.amount).toLocaleString("en-IN")}
                        </td>
                        <td>
                          <code>{rf.razorpay_refund_id}</code>
                        </td>
                        <td>
                          <span className={`admin-status-pill ${rf.status.toLowerCase()}`}>
                            {rf.status}
                          </span>
                        </td>
                        <td>{rf.reason || "Booking cancellation refund"}</td>
                        <td>{rf.created_at}</td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan="9" style={{ textAlign: "center", padding: "36px" }}>
                        No refund requests logged.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>

              <div style={{ marginTop: "28px", paddingTop: "18px", borderTop: "1px solid var(--admin-border)" }}>
                <h3 style={{ margin: "0 0 12px", fontSize: "1rem", color: "#fff" }}>
                  Team Booking Cancellation Audit & Requests
                </h3>
                <table className="admin-table">
                  <thead>
                    <tr>
                      <th>Booking</th>
                      <th>Team / Package</th>
                      <th>Customer</th>
                      <th>By</th>
                      <th>Policy & Refund</th>
                      <th>Status</th>
                      <th>Gateway Ref</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {teamCancellations.length > 0 ? (
                      teamCancellations.map((tc) => (
                        <tr key={tc.id}>
                          <td className="strong">{tc.booking_ref}</td>
                          <td>{tc.team_name} — {tc.package_name}</td>
                          <td>{tc.customer}</td>
                          <td style={{ textTransform: "capitalize" }}>{tc.cancelled_by}</td>
                          <td>
                            ₹{Number(tc.refund_amount).toLocaleString("en-IN")} ({tc.refund_percentage}%)
                            <div style={{ fontSize: "0.75rem", color: "#888" }}>{tc.policy_applied}</div>
                          </td>
                          <td>
                            <span className={`admin-status-pill ${tc.status.toLowerCase()}`}>
                              {tc.status}
                            </span>
                          </td>
                          <td>
                            <code>{tc.razorpay_refund_id || (tc.refund_status || "N/A")}</code>
                          </td>
                          <td>
                            {tc.status === "pending" ? (
                              <div style={{ display: "flex", gap: "6px" }}>
                                <button
                                  type="button"
                                  className="admin-btn-sm primary"
                                  disabled={actionLoadingId === tc.team_booking_id}
                                  onClick={() => handleTeamCancelAction(tc.team_booking_id, "approve")}
                                >
                                  Approve
                                </button>
                                <button
                                  type="button"
                                  className="admin-btn-sm danger"
                                  disabled={actionLoadingId === tc.team_booking_id}
                                  onClick={() => handleTeamCancelAction(tc.team_booking_id, "reject")}
                                >
                                  Decline
                                </button>
                              </div>
                            ) : (
                              <span style={{ fontSize: "0.78rem", color: "#888" }}>
                                {tc.reviewed_by ? `By ${tc.reviewed_by}` : "Reviewed"}
                              </span>
                            )}
                          </td>
                        </tr>
                      ))
                    ) : (
                      <tr>
                        <td colSpan="8" style={{ textAlign: "center", padding: "24px", color: "#888" }}>
                          No team booking cancellation records found.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
