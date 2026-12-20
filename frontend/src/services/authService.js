const API = '/api/auth'

// Read the response safely to prevent unexpected JSON parse exceptions
async function readResponse(response) {
  const text = await response.text()

  try {
    return JSON.parse(text)
  } catch {
    throw new Error(
      `Server returned an invalid response. Status: ${response.status}`
    )
  }
}

// Get CSRF token from Django
export async function getCsrfToken() {
  const response = await fetch(`${API}/csrf/`, {
    credentials: 'include',
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Unable to get CSRF token')
  }

  return data.csrfToken
}

// Register user
export async function registerUser({ username, email, password, role }) {
  const token = await getCsrfToken()

  const response = await fetch(`${API}/register/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': token,
    },
    body: JSON.stringify({
      username,
      email,
      password,
      role,
    }),
  })

  const data = await readResponse(response)

  if (!response.ok) {
    const errorMsg = data.error || (data.errors ? JSON.stringify(data.errors) : 'Registration failed.')
    throw new Error(errorMsg)
  }

  return data
}

// Check username availability
export async function checkUsernameAvailability(username, signal = null) {
  const options = {
    method: 'GET',
    credentials: 'include',
  };
  if (signal) {
    options.signal = signal;
  }
  const response = await fetch(
    `${API}/check-username/?username=${encodeURIComponent(username)}`,
    options
  );
  const data = await readResponse(response);
  if (!response.ok) {
    throw new Error(data.error || 'Unable to check username.');
  }
  return data;
}

// Login user
export async function loginUser(usernameOrEmail, password) {
  const token = await getCsrfToken()

  const response = await fetch(`${API}/login/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': token,
    },
    body: JSON.stringify({
      username_or_email: usernameOrEmail,
      password: password,
    }),
  })

  const data = await readResponse(response)

  if (!response.ok) {
    const errors = data.errors
      ? Object.values(data.errors)
        .flat()
        .map((error) => error.message)
        .join(' ')
      : data.error

    throw new Error(errors || 'Login failed')
  }

  return data
}

// Google login
export async function googleLogin(credential, role = 'customer') {
  const token = await getCsrfToken()

  const response = await fetch(`${API}/google/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': token,
    },
    body: JSON.stringify({ credential, role }),
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Google sign-in failed.')
  }

  return data
}

// Fetch all artists with optional filter query string
export async function fetchArtists(params = {}) {
  const query = new URLSearchParams()
  Object.entries(params).forEach(([key, val]) => {
    if (val !== undefined && val !== null && val !== '') {
      query.append(key, val)
    }
  })

  const qs = query.toString() ? `?${query.toString()}` : ''
  const response = await fetch(`/api/artists/${qs}`, {
    credentials: 'include',
  })

  const data = await readResponse(response)
  if (!response.ok) {
    throw new Error(data.error || 'Unable to load artists.')
  }
  return data
}

// Fetch single artist details by ID
export async function fetchArtistDetail(artistId) {
  const response = await fetch(`/api/artists/${artistId}/`, {
    credentials: 'include',
  })

  const data = await readResponse(response)
  if (!response.ok) {
    throw new Error(data.error || 'Artist profile not found.')
  }
  return data.artist
}

// Create a booking request for an artist
export async function createBooking(bookingData) {
  const token = await getCsrfToken()

  const response = await fetch('/api/bookings/', {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': token,
    },
    body: JSON.stringify(bookingData),
  })

  const data = await readResponse(response)
  if (!response.ok) {
    const err = new Error(data.error || 'Unable to submit booking request.')
    err.status = response.status
    throw err
  }
  return data
}

// Get currently logged-in user
export async function getCurrentUser() {
  const response = await fetch(`${API}/me/`, {
    credentials: 'include',
  })

  if (response.status === 401) {
    return null
  }

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Unable to get user')
  }

  return data
}

// Logout user
export async function logoutUser() {
  const token = await getCsrfToken()

  const response = await fetch(`${API}/logout/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'X-CSRFToken': token,
    },
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Logout failed')
  }

  return data
}

// ============================================================================
// Customer Dashboard APIs
// ============================================================================

export async function fetchCustomerDashboard() {
  const response = await fetch('/api/customer/dashboard/', {
    credentials: 'include',
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to load customer dashboard data.')
  }

  return data
}

export async function updateCustomerProfile(payload) {
  const token = await getCsrfToken()

  const isFormData = payload instanceof FormData
  const headers = {
    'X-CSRFToken': token,
  }
  if (!isFormData) {
    headers['Content-Type'] = 'application/json'
  }

  const response = await fetch('/api/customer/profile/', {
    method: 'POST',
    credentials: 'include',
    headers,
    body: isFormData ? payload : JSON.stringify(payload),
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to update profile.')
  }

  return data
}

export async function changeCustomerPassword({ current_password, new_password, confirm_password }) {
  const token = await getCsrfToken()

  const response = await fetch('/api/customer/change-password/', {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': token,
    },
    body: JSON.stringify({ current_password, new_password, confirm_password }),
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to change password.')
  }

  return data
}

export async function deactivateCustomerAccount({ password, reason = '', confirm = true }) {
  const token = await getCsrfToken()

  const response = await fetch('/api/customer/deactivate/', {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': token,
    },
    body: JSON.stringify({ password, reason, confirm }),
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to submit deactivation request.')
  }

  return data
}

export async function cancelCustomerDeactivation() {
  const token = await getCsrfToken()

  const response = await fetch('/api/customer/deactivate/cancel/', {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': token,
    },
    body: JSON.stringify({}),
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to cancel deactivation request.')
  }

  return data
}

export async function toggleFavoriteArtist(artistId) {
  const token = await getCsrfToken()

  const response = await fetch(`/api/customer/favorites/${artistId}/toggle/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'X-CSRFToken': token,
    },
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to update favorites.')
  }

  return data
}

export async function submitBookingReview(bookingId, { rating, comment = '' }) {
  const token = await getCsrfToken()

  const response = await fetch(`/api/customer/bookings/${bookingId}/review/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': token,
    },
    body: JSON.stringify({ rating, comment }),
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to submit review.')
  }

  return data
}

export async function fetchCustomerCancelPreview(bookingId) {
  const response = await fetch(`/api/customer/bookings/${bookingId}/cancel-preview/`, {
    method: 'GET',
    credentials: 'include',
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to load cancellation preview.')
  }

  return data
}

export async function cancelCustomerBooking(bookingId, reason = '') {
  const token = await getCsrfToken()

  const response = await fetch(`/api/customer/bookings/${bookingId}/cancel/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': token,
    },
    body: JSON.stringify({ reason }),
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to cancel booking.')
  }

  return data
}

export async function requestCustomerReschedule(bookingId, { new_event_date, reason = '' }) {
  const token = await getCsrfToken()

  const response = await fetch(`/api/customer/bookings/${bookingId}/reschedule/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': token,
    },
    body: JSON.stringify({ new_event_date, reason }),
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to submit rescheduling request.')
  }

  return data
}

export async function fetchCustomerRescheduleHistory(bookingId) {
  const response = await fetch(`/api/customer/bookings/${bookingId}/reschedule-history/`, {
    method: 'GET',
    credentials: 'include',
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to load rescheduling history.')
  }

  return data
}

export async function fetchArtistCancelPreview(bookingId) {
  const response = await fetch(`/api/artist/bookings/${bookingId}/cancel-preview/`, {
    method: 'GET',
    credentials: 'include',
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to load cancellation preview.')
  }

  return data
}

export async function cancelArtistBooking(bookingId, reason = '') {
  const token = await getCsrfToken()

  const response = await fetch(`/api/artist/bookings/${bookingId}/cancel/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': token,
    },
    body: JSON.stringify({ reason }),
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to cancel booking.')
  }

  return data
}

export async function fetchArtistPendingReschedulingRequests() {
  const response = await fetch('/api/artist/rescheduling-requests/', {
    method: 'GET',
    credentials: 'include',
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to load pending rescheduling requests.')
  }

  return data
}

export async function respondArtistReschedulingRequest(requestId, { action, reason = '' }) {
  const token = await getCsrfToken()

  const response = await fetch(`/api/artist/rescheduling-requests/${requestId}/respond/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': token,
    },
    body: JSON.stringify({ action, reason }),
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to process rescheduling response.')
  }

  return data
}

export async function retryBookingRefund(bookingId) {
  const token = await getCsrfToken()

  const response = await fetch(`/api/bookings/${bookingId}/refund/retry/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': token,
    },
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to retry refund.')
  }

  return data
}

export async function fetchPublicArtistAvailability(artistId, month) {
  const response = await fetch(`/api/artists/${artistId}/availability/?month=${encodeURIComponent(month)}`, {
    method: 'GET',
    credentials: 'include',
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to fetch artist availability.')
  }

  return data
}

export async function markNotificationsRead() {
  const token = await getCsrfToken()

  const response = await fetch('/api/customer/notifications/mark-read/', {
    method: 'POST',
    credentials: 'include',
    headers: {
      'X-CSRFToken': token,
    },
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to mark notifications as read.')
  }

  return data
}

export async function submitSupportInquiry({ subject, message }) {
  const token = await getCsrfToken()

  const response = await fetch('/api/customer/support/', {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': token,
    },
    body: JSON.stringify({ subject, message }),
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to submit support request.')
  }

  return data
}

// ============================================================================
// PERFORMING ARTIST DASHBOARD API CLIENT
// ============================================================================

export async function fetchArtistDashboard() {
  const response = await fetch('/api/artist/dashboard/', {
    method: 'GET',
    credentials: 'include',
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to load artist dashboard data.')
  }

  return data
}

export async function respondArtistBooking(bookingId, { action, reason = '', final_price }) {
  const token = await getCsrfToken()

  const response = await fetch(`/api/artist/bookings/${bookingId}/respond/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': token,
    },
    body: JSON.stringify({ action, reason, final_price }),
  })

  const data = await readResponse(response)

  if (!response.ok) {
    const err = new Error(data.error || 'Failed to respond to booking request.')
    err.status = response.status
    err.data = data
    throw err
  }

  return data
}

export async function completeArtistBooking(bookingId) {
  const token = await getCsrfToken()

  const response = await fetch(`/api/artist/bookings/${bookingId}/complete/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'X-CSRFToken': token,
    },
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to mark performance as completed.')
  }

  return data
}

export async function fetchArtistPortfolio() {
  const response = await fetch('/api/artist/portfolio/', {
    method: 'GET',
    credentials: 'include',
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to load portfolio items.')
  }

  return data
}

export async function addArtistPortfolio(payload) {
  const token = await getCsrfToken()
  const isFormData = payload instanceof FormData

  const headers = {
    'X-CSRFToken': token,
  }
  if (!isFormData) {
    headers['Content-Type'] = 'application/json'
  }

  const response = await fetch('/api/artist/portfolio/', {
    method: 'POST',
    credentials: 'include',
    headers,
    body: isFormData ? payload : JSON.stringify(payload),
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to add portfolio item.')
  }

  return data
}

export async function updateArtistPortfolio(itemId, payload) {
  const token = await getCsrfToken()
  const isFormData = payload instanceof FormData

  const headers = {
    'X-CSRFToken': token,
  }
  if (!isFormData) {
    headers['Content-Type'] = 'application/json'
  }

  const response = await fetch(`/api/artist/portfolio/${itemId}/update/`, {
    method: 'POST',
    credentials: 'include',
    headers,
    body: isFormData ? payload : JSON.stringify(payload),
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to update portfolio item.')
  }

  return data
}

export async function setArtistPortfolioFeatured(itemId) {
  const token = await getCsrfToken()

  const response = await fetch(`/api/artist/portfolio/${itemId}/set-featured/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'X-CSRFToken': token,
    },
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to set featured item.')
  }

  return data
}

export async function removeArtistPortfolioFeatured() {
  const token = await getCsrfToken()

  const response = await fetch('/api/artist/portfolio/remove-featured/', {
    method: 'POST',
    credentials: 'include',
    headers: {
      'X-CSRFToken': token,
    },
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to remove featured item.')
  }

  return data
}

export async function reorderArtistPortfolio(order) {
  const token = await getCsrfToken()

  const response = await fetch('/api/artist/portfolio/reorder/', {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': token,
    },
    body: JSON.stringify({ order }),
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to reorder portfolio.')
  }

  return data
}

export async function deleteArtistPortfolio(itemId) {
  const token = await getCsrfToken()

  const response = await fetch(`/api/artist/portfolio/${itemId}/delete/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'X-CSRFToken': token,
    },
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to delete portfolio item.')
  }

  return data
}

export async function fetchArtistAvailability(artistId, month) {
  if (artistId && month) {
    return fetchPublicArtistAvailability(artistId, month)
  }
  const response = await fetch('/api/artist/availability/', {
    method: 'GET',
    credentials: 'include',
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to load availability.')
  }

  return data
}

export async function updateArtistAvailability({ date, is_available, reason = '' }) {
  const token = await getCsrfToken()

  const response = await fetch('/api/artist/availability/', {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': token,
    },
    body: JSON.stringify({ date, is_available, reason }),
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to update availability.')
  }

  return data
}

export async function deleteArtistAvailability(availId) {
  const token = await getCsrfToken()

  const response = await fetch(`/api/artist/availability/${availId}/delete/`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'X-CSRFToken': token,
    },
  })

  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(data.error || 'Failed to delete availability record.')
  }

  return data
}

export async function fetchArtistCategories() {
  const response = await fetch('/api/artist/categories/', {
    credentials: 'include',
  })
  const data = await readResponse(response)
  if (!response.ok) {
    throw new Error(data.error || 'Failed to load artist categories.')
  }
  return data.categories || []
}

export async function fetchArtistCategoriesSummary() {
  const response = await fetch('/api/artist/categories/', {
    credentials: 'include',
  })
  const data = await readResponse(response)
  if (!response.ok) {
    throw new Error(data.error || 'Failed to load artist categories.')
  }
  return {
    categories: data.categories || [],
    total_artists: typeof data.total_artists === 'number' ? data.total_artists : 0,
  }
}

export async function updateArtistProfileData(formData) {
  const token = await getCsrfToken()

  const response = await fetch('/api/artist/profile/', {
    method: 'POST',
    credentials: 'include',
    headers: {
      'X-CSRFToken': token,
    },
    body: formData,
  })

  const data = await readResponse(response)

  if (!response.ok) {
    const errorMsg = data.error || (data.errors ? JSON.stringify(data.errors) : 'Failed to save artist profile.')
    throw new Error(errorMsg)
  }

  return data
}

export async function createPaymentOrder(bookingId) {
    const token = await getCsrfToken();

    const response = await fetch(
        `/api/payments/bookings/${bookingId}/create-order/`,
        {
            method: "POST",
            credentials: "include",
            headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": token,
            },
            body: JSON.stringify({}),
        }
    );

    const data = await readResponse(response);

    if (!response.ok) {
        throw new Error(data.error || "Unable to create payment order.");
    }

    return data;
}


export async function verifyPayment(payload) {
    const token = await getCsrfToken();

    const response = await fetch("/api/payments/verify/", {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
        body: JSON.stringify(payload),
    });

    const data = await readResponse(response);

    if (!response.ok) {
        throw new Error(data.error || "Payment verification failed.");
    }

    return data;
}

export async function checkBookingExpiry(bookingId) {
    const token = await getCsrfToken();
    const response = await fetch(`/api/bookings/${bookingId}/check-expiry/`, {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
        body: JSON.stringify({}),
    });
    const data = await readResponse(response);
    return data;
}

// ============================================================================
// ARTIST HELP & SUPPORT TICKETS API
// ============================================================================

export async function fetchArtistSupportTickets({
    status = "all",
    category = "all",
    search = "",
    page = 1,
    pageSize = 10,
} = {}) {
    const params = new URLSearchParams({
        status,
        category,
        search,
        page: String(page),
        page_size: String(pageSize),
    });
    const response = await fetch(`/api/artist/support/tickets/?${params.toString()}`, {
        method: "GET",
        credentials: "include",
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to load support tickets.");
    }
    return data;
}

export async function createArtistSupportTicket({ category, subject, message, attachment = null }) {
    const token = await getCsrfToken();
    const formData = new FormData();
    formData.append("category", category || "general_query");
    formData.append("subject", subject || "");
    formData.append("message", message || "");
    if (attachment) {
        formData.append("attachment", attachment);
    }

    const response = await fetch("/api/artist/support/tickets/", {
        method: "POST",
        credentials: "include",
        headers: {
            "X-CSRFToken": token,
        },
        body: formData,
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to submit support ticket.");
    }
    return data;
}

export async function fetchArtistSupportTicketDetail(ticketId) {
    const response = await fetch(`/api/artist/support/tickets/${ticketId}/`, {
        method: "GET",
        credentials: "include",
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to load ticket conversation.");
    }
    return data;
}

export async function replyArtistSupportTicket(ticketId, { message, attachment = null }) {
    const token = await getCsrfToken();
    const formData = new FormData();
    formData.append("message", message || "");
    if (attachment) {
        formData.append("attachment", attachment);
    }

    const response = await fetch(`/api/artist/support/tickets/${ticketId}/reply/`, {
        method: "POST",
        credentials: "include",
        headers: {
            "X-CSRFToken": token,
        },
        body: formData,
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to send reply.");
    }
    return data;
}

// ============================================================================
// Collaboration Discovery APIs (Phase 3)
// ============================================================================

export async function fetchCollaborationRecommendations(params = {}) {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, val]) => {
        if (val !== null && val !== undefined && val !== "") {
            query.append(key, val);
        }
    });
    const queryString = query.toString();
    const url = `/api/artist/collaborations/recommendations/${queryString ? `?${queryString}` : ""}`;
    const response = await fetch(url, {
        method: "GET",
        credentials: "include",
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to load collaboration recommendations.");
    }
    return data;
}

export async function calculateSharedCoverage(artistIds = []) {
    const token = await getCsrfToken();
    const response = await fetch("/api/artist/collaborations/shared-coverage/", {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
        body: JSON.stringify({ artist_ids: artistIds }),
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to calculate shared coverage.");
    }
    return data;
}

// ============================================================================
// Collaboration Team Management APIs (Phase 4)
// ============================================================================

export async function fetchArtistTeams() {
    const response = await fetch("/api/artist/teams/", {
        method: "GET",
        credentials: "include",
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to load teams.");
    }
    return data;
}

export async function createArtistTeam({ name, description }) {
    const token = await getCsrfToken();
    const response = await fetch("/api/artist/teams/", {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
        body: JSON.stringify({ name, description }),
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to create team.");
    }
    return data;
}

export async function fetchArtistTeamDetail(teamId) {
    const response = await fetch(`/api/artist/teams/${teamId}/`, {
        method: "GET",
        credentials: "include",
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to load team details.");
    }
    return data;
}

export async function inviteArtistToTeam(teamId, { artist_id, message }) {
    const token = await getCsrfToken();
    const response = await fetch(`/api/artist/teams/${teamId}/invite/`, {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
        body: JSON.stringify({ artist_id, message }),
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to send invitation.");
    }
    return data;
}

export async function fetchReceivedTeamInvitations() {
    const response = await fetch("/api/artist/teams/invitations/", {
        method: "GET",
        credentials: "include",
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to load invitations.");
    }
    return data;
}

export async function respondToTeamInvitation(invitationId, action) {
    const token = await getCsrfToken();
    const response = await fetch(`/api/artist/teams/invitations/${invitationId}/respond/`, {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
        body: JSON.stringify({ action }),
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to respond to invitation.");
    }
    return data;
}

export async function removeTeamMember(teamId, memberId) {
    const token = await getCsrfToken();
    const response = await fetch(`/api/artist/teams/${teamId}/members/${memberId}/remove/`, {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to remove member.");
    }
    return data;
}

export async function leaveTeam(teamId, payload = {}) {
    const token = await getCsrfToken();
    const response = await fetch(`/api/artist/teams/${teamId}/leave/`, {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
        body: JSON.stringify(payload),
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to leave team.");
    }
    return data;
}

export async function fetchTeamSharedCoverage(teamId) {
    const response = await fetch(`/api/artist/teams/${teamId}/coverage/`, {
        method: "GET",
        credentials: "include",
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to load team coverage.");
    }
    return data;
}

export async function fetchPublicTeamDetail(teamId) {
    const response = await fetch(`/api/teams/${teamId}/`, {
        method: "GET",
        credentials: "include",
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to load team details.");
    }
    return data;
}

export async function fetchPublicTeams(params = {}) {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, val]) => {
        if (val !== undefined && val !== null && val !== "") {
            query.append(key, val);
        }
    });
    const qs = query.toString() ? `?${query.toString()}` : "";
    const response = await fetch(`/api/teams/${qs}`, {
        method: "GET",
        credentials: "include",
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to load collaboration teams.");
    }
    return data;
}

export async function updateTeamProfile(teamId, payload) {
    const token = await getCsrfToken();
    const isFormData = payload instanceof FormData;
    const headers = {
        "X-CSRFToken": token,
    };
    if (!isFormData) {
        headers["Content-Type"] = "application/json";
    }

    const response = await fetch(`/api/artist/teams/${teamId}/profile/`, {
        method: "POST",
        credentials: "include",
        headers,
        body: isFormData ? payload : JSON.stringify(payload),
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to update team profile.");
    }
    return data;
}

export async function fetchTeamPortfolio(teamId) {
    const response = await fetch(`/api/artist/teams/${teamId}/portfolio/`, {
        method: "GET",
        credentials: "include",
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to load team portfolio.");
    }
    return data;
}

export async function createTeamPortfolioItem(teamId, payload) {
    const token = await getCsrfToken();
    const isFormData = payload instanceof FormData;
    const headers = {
        "X-CSRFToken": token,
    };
    if (!isFormData) {
        headers["Content-Type"] = "application/json";
    }

    const response = await fetch(`/api/artist/teams/${teamId}/portfolio/`, {
        method: "POST",
        credentials: "include",
        headers,
        body: isFormData ? payload : JSON.stringify(payload),
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to create portfolio item.");
    }
    return data;
}

export async function updateTeamPortfolioItem(teamId, itemId, payload) {
    const token = await getCsrfToken();
    const headers = {
        "Content-Type": "application/json",
        "X-CSRFToken": token,
    };
    const response = await fetch(`/api/artist/teams/${teamId}/portfolio/${itemId}/`, {
        method: "PUT",
        credentials: "include",
        headers,
        body: JSON.stringify(payload),
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to update portfolio item.");
    }
    return data;
}

export async function deleteTeamPortfolioItem(teamId, itemId) {
    const token = await getCsrfToken();
    const response = await fetch(`/api/artist/teams/${teamId}/portfolio/${itemId}/`, {
        method: "DELETE",
        credentials: "include",
        headers: {
            "X-CSRFToken": token,
        },
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to delete portfolio item.");
    }
    return data;
}

export async function reorderTeamPortfolioItems(teamId, itemIds) {
    const token = await getCsrfToken();
    const response = await fetch(`/api/artist/teams/${teamId}/portfolio/reorder/`, {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
        body: JSON.stringify({ item_ids: itemIds }),
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to reorder portfolio items.");
    }
    return data;
}

export async function fetchTeamPackages(teamId) {
    const response = await fetch(`/api/artist/teams/${teamId}/packages/`, {
        method: "GET",
        credentials: "include",
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to fetch team packages.");
    }
    return data;
}

export async function createTeamPackage(teamId, payload) {
    const token = await getCsrfToken();
    const response = await fetch(`/api/artist/teams/${teamId}/packages/`, {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
        body: JSON.stringify(payload),
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to create team package.");
    }
    return data;
}

export async function updateTeamPackage(teamId, packageId, payload) {
    const token = await getCsrfToken();
    const response = await fetch(`/api/artist/teams/${teamId}/packages/${packageId}/`, {
        method: "PUT",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
        body: JSON.stringify(payload),
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to update team package.");
    }
    return data;
}

export async function deleteTeamPackage(teamId, packageId) {
    const token = await getCsrfToken();
    const response = await fetch(`/api/artist/teams/${teamId}/packages/${packageId}/`, {
        method: "DELETE",
        credentials: "include",
        headers: {
            "X-CSRFToken": token,
        },
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to delete team package.");
    }
    return data;
}

export async function fetchArtistCandidateSuggestions(query = "", teamId = null) {
    const params = new URLSearchParams();
    if (query) params.append("q", query);
    if (teamId) params.append("team_id", teamId);
    const response = await fetch(`/api/artist/candidates/?${params.toString()}`, {
        method: "GET",
        credentials: "include",
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to fetch artist suggestions.");
    }
    return data;
}

// ==============================================================================
// Collaboration Team Booking & Payments APIs (Phase 6)
// ==============================================================================

export async function fetchTeamPackageAvailability(teamId, packageId, month) {
    const response = await fetch(`/api/teams/${teamId}/packages/${packageId}/availability/?month=${encodeURIComponent(month)}`, {
        method: "GET",
        credentials: "include",
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to fetch team package availability.");
    }
    return data;
}

export async function createTeamBooking(teamId, packageId, payload) {
    const token = await getCsrfToken();
    const response = await fetch(`/api/teams/${teamId}/packages/${packageId}/book/`, {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
        body: JSON.stringify(payload),
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to submit team booking request.");
    }
    return data;
}

export async function fetchCustomerTeamBookings() {
    const response = await fetch("/api/customer/team-bookings/", {
        method: "GET",
        credentials: "include",
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to load team bookings.");
    }
    return data;
}

export async function fetchCustomerTeamBookingDetail(bookingId) {
    const response = await fetch(`/api/customer/team-bookings/${bookingId}/`, {
        method: "GET",
        credentials: "include",
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to load team booking detail.");
    }
    return data;
}

export async function fetchCustomerTeamBookingCancelPreview(bookingId) {
    const response = await fetch(`/api/customer/team-bookings/${bookingId}/cancel/preview/`, {
        method: "GET",
        credentials: "include",
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to load cancellation preview.");
    }
    return data;
}

export async function cancelCustomerTeamBooking(bookingId, reason = "") {
    const token = await getCsrfToken();
    const response = await fetch(`/api/customer/team-bookings/${bookingId}/cancel/`, {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
        body: JSON.stringify({ reason }),
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to cancel team booking.");
    }
    return data;
}

export async function cancelArtistTeamBooking(teamId, bookingId, reason = "") {
    const token = await getCsrfToken();
    const response = await fetch(`/api/artist/teams/${teamId}/bookings/${bookingId}/cancel/`, {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
        body: JSON.stringify({ reason }),
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to cancel team booking.");
    }
    return data;
}

export async function respondToTeamBookingCancellation(teamId, bookingId, action, decisionNote = "") {
    const token = await getCsrfToken();
    const response = await fetch(`/api/artist/teams/${teamId}/bookings/${bookingId}/cancellation/respond/`, {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
        body: JSON.stringify({ action, decision_note: decisionNote }),
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to review cancellation request.");
    }
    return data;
}

export async function retryTeamBookingRefund(bookingId) {
    const token = await getCsrfToken();
    const response = await fetch(`/api/team-bookings/${bookingId}/refund/retry/`, {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to retry team booking refund.");
    }
    return data;
}

export async function fetchArtistTeamBookings(teamId) {
    const response = await fetch(`/api/artist/teams/${teamId}/bookings/`, {
        method: "GET",
        credentials: "include",
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to load team bookings.");
    }
    return data;
}

export async function fetchArtistTeamBookingDetail(teamId, bookingId) {
    const response = await fetch(`/api/artist/teams/${teamId}/bookings/${bookingId}/`, {
        method: "GET",
        credentials: "include",
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to load team booking details.");
    }
    return data;
}

export async function respondToArtistTeamBooking(teamId, bookingId, action, message = "") {
    const token = await getCsrfToken();
    const response = await fetch(`/api/artist/teams/${teamId}/bookings/${bookingId}/respond/`, {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
        body: JSON.stringify({ action, message }),
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to respond to team booking.");
    }
    return data;
}

export async function fetchArtistMemberConfirmations() {
    const response = await fetch("/api/artist/team-bookings/confirmations/", {
        method: "GET",
        credentials: "include",
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to load member confirmations.");
    }
    return data;
}

export async function respondToArtistMemberConfirmation(confirmationId, action, message = "") {
    const token = await getCsrfToken();
    const response = await fetch(`/api/artist/team-bookings/confirmations/${confirmationId}/respond/`, {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
        body: JSON.stringify({ action, message }),
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to respond to confirmation request.");
    }
    return data;
}

export async function createRazorpayOrderTeamBooking(bookingId) {
    const token = await getCsrfToken();
    const response = await fetch(`/api/team-bookings/${bookingId}/create-order/`, {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to initialize payment for team booking.");
    }
    return data;
}

// ===========================================================================
// Artist Offers & Discounts API (Phase 2)
// ===========================================================================

function buildApiError(message, status, data) {
    const err = new Error(message);
    err.status = status;
    err.data = data;
    return err;
}

export async function fetchArtistOffers() {
    const response = await fetch("/api/artist/offers/", {
        method: "GET",
        credentials: "include",
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw buildApiError(
            data.error || "Failed to load offers.",
            response.status,
            data
        );
    }
    return data;
}

export async function fetchArtistOfferDetail(offerId) {
    const response = await fetch(`/api/artist/offers/${offerId}/`, {
        method: "GET",
        credentials: "include",
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw buildApiError(
            data.error || "Failed to load offer details.",
            response.status,
            data
        );
    }
    return data;
}

export async function createArtistOffer({ discount_percentage, start_date = null, end_date = null, is_active = true }) {
    const token = await getCsrfToken();
    const response = await fetch("/api/artist/offers/", {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
        body: JSON.stringify({
            discount_percentage,
            start_date,
            end_date,
            is_active,
        }),
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw buildApiError(
            data.error || "Failed to create offer.",
            response.status,
            data
        );
    }
    return data;
}

export async function updateArtistOffer(offerId, payload) {
    const token = await getCsrfToken();
    const body = {};
    if ("discount_percentage" in payload) body.discount_percentage = payload.discount_percentage;
    if ("start_date" in payload) body.start_date = payload.start_date;
    if ("end_date" in payload) body.end_date = payload.end_date;
    if ("is_active" in payload) body.is_active = payload.is_active;

    const response = await fetch(`/api/artist/offers/${offerId}/`, {
        method: "PATCH",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
        body: JSON.stringify(body),
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw buildApiError(
            data.error || "Failed to update offer.",
            response.status,
            data
        );
    }
    return data;
}

export async function toggleArtistOffer(offerId, isActive) {
    const token = await getCsrfToken();
    const hasExplicitState = typeof isActive === "boolean";
    const response = await fetch(`/api/artist/offers/${offerId}/toggle/`, {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": token,
        },
        body: hasExplicitState ? JSON.stringify({ is_active: isActive }) : JSON.stringify({}),
    });
    const data = await readResponse(response);
    if (!response.ok) {
        throw buildApiError(
            data.error || "Failed to update offer status.",
            response.status,
            data
        );
    }
    return data;
}








