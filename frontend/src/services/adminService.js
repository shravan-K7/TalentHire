/**
 * Admin API Service for TalentHire Administration.
 * Connects directly to Django /api/admin/ endpoints.
 */

import { getCsrfToken } from '../services/authService';

const BASE_URL = '/api/admin';

async function handleResponse(response) {
  const text = await response.text();
  let data;
  try {
    data = JSON.parse(text);
  } catch {
    throw new Error(`Server returned invalid response (${response.status})`);
  }

  if (!response.ok) {
    throw new Error(data.error || data.message || `Request failed with status ${response.status}`);
  }

  return data;
}

// 1. Overview KPIs & Analytics
export async function fetchAdminOverview() {
  const response = await fetch(`${BASE_URL}/overview/`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

// 2. Users Management
export async function fetchAdminUsers({ search = '', role = 'all', status = 'all', page = 1, pageSize = 20 } = {}) {
  const params = new URLSearchParams({
    search,
    role,
    status,
    page: String(page),
    page_size: String(pageSize),
  });
  const response = await fetch(`${BASE_URL}/users/?${params.toString()}`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

export async function toggleUserStatus(userId) {
  const csrfToken = await getCsrfToken();
  const response = await fetch(`${BASE_URL}/users/${userId}/toggle-status/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': csrfToken,
    },
  });
  return handleResponse(response);
}

// 3. Artists & Verifications
export async function fetchAdminArtists({ search = '', status = 'all', categoryId = '' } = {}) {
  const params = new URLSearchParams({ search, status });
  if (categoryId) params.append('category_id', categoryId);
  const response = await fetch(`${BASE_URL}/artists/?${params.toString()}`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

export async function fetchVerificationQueue() {
  const response = await fetch(`${BASE_URL}/artists/verifications/`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

export async function verifyArtistAction(artistId, action, reason = '') {
  const csrfToken = await getCsrfToken();
  const response = await fetch(`${BASE_URL}/artists/${artistId}/verify/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': csrfToken,
    },
    body: JSON.stringify({ action, reason }),
  });
  return handleResponse(response);
}

// 4. Bookings Management
export async function fetchAdminBookings({ search = '', status = 'all', fromDate = '', toDate = '', page = 1 } = {}) {
  const params = new URLSearchParams({
    search,
    status,
    from_date: fromDate,
    to_date: toDate,
    page: String(page),
  });
  const response = await fetch(`${BASE_URL}/bookings/?${params.toString()}`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

export async function fetchAdminBookingDetail(bookingId) {
  const response = await fetch(`${BASE_URL}/bookings/${bookingId}/`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

// 5. Financial Management
export async function fetchAdminTransactions({ search = '', status = 'all' } = {}) {
  const params = new URLSearchParams({ search, status });
  const response = await fetch(`${BASE_URL}/finance/transactions/?${params.toString()}`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

export async function fetchAdminRefunds() {
  const response = await fetch(`${BASE_URL}/finance/refunds/`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

export async function fetchAdminTeamCancellations() {
  const response = await fetch(`${BASE_URL}/finance/team-cancellations/`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

export async function fetchAdminTeamReconciliation() {
  const response = await fetch(`${BASE_URL}/finance/team-reconciliation/`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

export async function respondAdminTeamCancellation(bookingId, action, decisionNote = '') {
  const csrfToken = await getCsrfToken();
  const response = await fetch(`${BASE_URL}/team-bookings/${bookingId}/cancellation/respond/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': csrfToken,
    },
    body: JSON.stringify({ action, decision_note: decisionNote }),
  });
  return handleResponse(response);
}

// 6. Categories
export async function fetchAdminCategories() {
  const response = await fetch(`${BASE_URL}/categories/`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

export async function createAdminCategory({ name, description }) {
  const csrfToken = await getCsrfToken();
  const response = await fetch(`${BASE_URL}/categories/create/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': csrfToken,
    },
    body: JSON.stringify({ name, description }),
  });
  return handleResponse(response);
}

export async function editAdminCategory(categoryId, { name, description }) {
  const csrfToken = await getCsrfToken();
  const response = await fetch(`${BASE_URL}/categories/${categoryId}/edit/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': csrfToken,
    },
    body: JSON.stringify({ name, description }),
  });
  return handleResponse(response);
}

// 7. Complaints & Support
export async function fetchAdminComplaints() {
  const response = await fetch(`${BASE_URL}/complaints/`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

export async function resolveAdminComplaint(complaintId, resolution) {
  const csrfToken = await getCsrfToken();
  const response = await fetch(`${BASE_URL}/complaints/${complaintId}/resolve/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': csrfToken,
    },
    body: JSON.stringify({ resolution }),
  });
  return handleResponse(response);
}

// 8. Reviews
export async function fetchAdminReviews() {
  const response = await fetch(`${BASE_URL}/reviews/`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

export async function deleteAdminReview(reviewId) {
  const csrfToken = await getCsrfToken();
  const response = await fetch(`${BASE_URL}/reviews/${reviewId}/delete/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': csrfToken,
    },
  });
  return handleResponse(response);
}

// 9. Notifications / Broadcast Announcements
export async function fetchAdminAnnouncements() {
  const response = await fetch(`${BASE_URL}/notifications/history/`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

export async function sendAdminAnnouncement({ title, message, recipientType = 'all' }) {
  const csrfToken = await getCsrfToken();
  const response = await fetch(`${BASE_URL}/notifications/send/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': csrfToken,
    },
    body: JSON.stringify({ title, message, recipient_type: recipientType }),
  });
  return handleResponse(response);
}

// 10. Chatbot Monitoring
export async function fetchAdminChatbotStats(page = 1, pageSize = 10) {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  const response = await fetch(`${BASE_URL}/chatbot/?${params.toString()}`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

// 11. Reports & Analytics
export async function fetchAdminReports() {
  const response = await fetch(`${BASE_URL}/reports/`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

export function getExportCsvUrl(type = 'bookings') {
  return `${BASE_URL}/reports/export-csv/?type=${encodeURIComponent(type)}`;
}

// 12. Settings & Activity Logs
export async function fetchAdminSettings() {
  const response = await fetch(`${BASE_URL}/settings/`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

export async function fetchAdminActivityLogs() {
  const response = await fetch(`${BASE_URL}/activity-logs/`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

// 13. Support Management (Artist Help & Support Tickets)
export async function fetchAdminSupportTickets({
  search = '',
  status = 'all',
  category = 'all',
  page = 1,
  pageSize = 15,
} = {}) {
  const params = new URLSearchParams({
    search,
    status,
    category,
    page: String(page),
    page_size: String(pageSize),
  });
  const response = await fetch(`${BASE_URL}/support/tickets/?${params.toString()}`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

export async function fetchAdminSupportTicketDetail(ticketId) {
  const response = await fetch(`${BASE_URL}/support/tickets/${ticketId}/`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

export async function replyAdminSupportTicket(ticketId, { message, attachment = null, status = '' }) {
  const csrfToken = await getCsrfToken();
  const formData = new FormData();
  formData.append('message', message || '');
  if (status) formData.append('status', status);
  if (attachment) formData.append('attachment', attachment);

  const response = await fetch(`${BASE_URL}/support/tickets/${ticketId}/reply/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'X-CSRFToken': csrfToken,
    },
    body: formData,
  });
  return handleResponse(response);
}

export async function updateAdminSupportTicketStatus(ticketId, status) {
  const csrfToken = await getCsrfToken();
  const response = await fetch(`${BASE_URL}/support/tickets/${ticketId}/status/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': csrfToken,
    },
    body: JSON.stringify({ status }),
  });
  return handleResponse(response);
}

// 11. Collaboration Teams Management
export async function fetchAdminTeams({ search = '', status = 'all', page = 1, pageSize = 20 } = {}) {
  const params = new URLSearchParams({
    search,
    status,
    page: String(page),
    page_size: String(pageSize),
  });
  const response = await fetch(`${BASE_URL}/teams/?${params.toString()}`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

export async function fetchAdminTeamDetail(teamId) {
  const response = await fetch(`${BASE_URL}/teams/${teamId}/`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

export async function toggleAdminTeamStatus(teamId, action = 'toggle_active') {
  const csrfToken = await getCsrfToken();
  const response = await fetch(`${BASE_URL}/teams/${teamId}/toggle-status/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': csrfToken,
    },
    body: JSON.stringify({ action }),
  });
  return handleResponse(response);
}

// 12. Contact Messages Management
export async function fetchAdminContactMessages({ search = '', status = 'all', category = 'all', page = 1, pageSize = 20 } = {}) {
  const params = new URLSearchParams({
    search,
    status,
    category,
    page: String(page),
    page_size: String(pageSize),
  });
  const response = await fetch(`${BASE_URL}/contact-messages/?${params.toString()}`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

export async function fetchAdminContactMessageDetail(msgId) {
  const response = await fetch(`${BASE_URL}/contact-messages/${msgId}/`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

export async function updateAdminContactMessage(msgId, payload) {
  const csrfToken = await getCsrfToken();
  const response = await fetch(`${BASE_URL}/contact-messages/${msgId}/update/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': csrfToken,
    },
    body: JSON.stringify(payload),
  });
  return handleResponse(response);
}

// 13. Account Deactivation Requests
export async function fetchAdminDeactivationRequests({ status = 'all', search = '' } = {}) {
  const params = new URLSearchParams();
  if (status && status !== 'all') params.set('status', status);
  if (search) params.set('search', search);
  const response = await fetch(`${BASE_URL}/deactivation-requests/?${params.toString()}`, {
    credentials: 'include',
  });
  return handleResponse(response);
}

export async function respondAdminDeactivationRequest(reqId, { action, admin_notes = '' }) {
  const csrfToken = await getCsrfToken();
  const response = await fetch(`${BASE_URL}/deactivation-requests/${reqId}/respond/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': csrfToken,
    },
    body: JSON.stringify({ action, admin_notes }),
  });
  return handleResponse(response);
}

