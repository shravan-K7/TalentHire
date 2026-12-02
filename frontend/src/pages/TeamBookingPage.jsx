import { useState, useEffect, useRef, useCallback, useMemo } from 'react';
import Navbar from '../components/common/Navbar';
import Footer from '../components/common/Footer';
import BookingCalendarPicker from '../components/artist/BookingCalendarPicker';
import GoogleMapsLink from '../components/booking/GoogleMapsLink';
import LocationPreview from '../components/booking/LocationPreview';
import LocationMapPicker from '../components/booking/LocationMapPicker';
import { reverseGeocodeLocation } from '../services/locationService';
import {
  fetchPublicTeamDetail,
  fetchTeamPackageAvailability,
  createTeamBooking,
} from '../services/authService';
import '../css/BookingPage.css';

const EVENT_TYPE_OPTIONS = [
  'Corporate Event',
  'Wedding',
  'Private Party / Birthday',
  'Music / Cultural Festival',
  'Sangeet / Reception',
  'College Event',
  'Other',
];

function pad2(num) {
  return String(num).padStart(2, '0');
}

function getInitialMonthAndDate() {
  const now = new Date();
  const future = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
  return {
    month: `${future.getFullYear()}-${pad2(future.getMonth() + 1)}`,
    date: `${future.getFullYear()}-${pad2(future.getMonth() + 1)}-${pad2(future.getDate())}`,
  };
}

function format12Hour(timeStr) {
  if (!timeStr) return '';
  const [hh, mm] = timeStr.split(':').map(Number);
  const period = hh >= 12 ? 'PM' : 'AM';
  const h12 = hh % 12 === 0 ? 12 : hh % 12;
  return `${h12}:${pad2(mm || 0)} ${period}`;
}

function formatDisplayDate(dateStr) {
  if (!dateStr) return '';
  const parts = dateStr.split('-').map(Number);
  if (parts.length !== 3 || isNaN(parts[0])) return dateStr;
  const d = new Date(parts[0], parts[1] - 1, parts[2]);
  const weekday = d.toLocaleDateString('en-US', { weekday: 'short' });
  const day = d.getDate();
  const month = d.toLocaleDateString('en-US', { month: 'short' });
  const year = d.getFullYear();
  return `${weekday}, ${day} ${month} ${year}`;
}

export default function TeamBookingPage({
  teamId,
  packageId,
  user,
  onLogout,
  navigate,
  checking = false,
}) {
  const initial = useMemo(() => getInitialMonthAndDate(), []);
  const [team, setTeam] = useState(null);
  const [selectedPackage, setSelectedPackage] = useState(null);
  const [loading, setLoading] = useState(true);
  const [fetchError, setFetchError] = useState('');

  const [formData, setFormData] = useState({
    event_type: '',
    event_date: initial.date,
    event_time: '19:00',
    expected_audience_size: '',
    state_id: '',
    state: '',
    district_id: '',
    city: '',
    venue_name: '',
    event_address: '',
    google_maps_url: '',
    latitude: null,
    longitude: null,
    customer_phone: user?.phone || user?.customer_profile?.phone || '',
    additional_requirements: '',
  });

  const [mapPickerOpen, setMapPickerOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState('');
  const [fieldError, setFieldError] = useState({ field: '', message: '' });
  const [bookingSuccessData, setBookingSuccessData] = useState(null);

  // Shared calendar availability state
  const [unavailableDates, setUnavailableDates] = useState(null);
  const [customerBookings, setCustomerBookings] = useState([]);
  const [availabilityLoading, setAvailabilityLoading] = useState(false);
  const [availabilityError, setAvailabilityError] = useState('');
  const [currentMonth, setCurrentMonth] = useState(initial.month);
  const availabilityReqIdRef = useRef(0);
  const currentMonthRef = useRef(currentMonth);

  useEffect(() => {
    currentMonthRef.current = currentMonth;
  }, [currentMonth]);

  // Auth redirect guard
  useEffect(() => {
    if (!checking && !user) {
      const redirectPath = `/book-team/${teamId}/package/${packageId}`;
      if (navigate) navigate(`/login?redirect=${encodeURIComponent(redirectPath)}`);
      else window.location.assign(`/login?redirect=${encodeURIComponent(redirectPath)}`);
    }
  }, [checking, user, teamId, packageId, navigate]);

  // Pre-fill customer phone once user loads
  useEffect(() => {
    if (user) {
      const phone = user.phone || user.customer_profile?.phone || '';
      if (phone) {
        setFormData((prev) => ({
          ...prev,
          customer_phone: prev.customer_phone || phone,
        }));
      }
    }
  }, [user]);

  // Fetch team & package details
  useEffect(() => {
    let cancelled = false;
    async function loadTeamAndPackage() {
      setLoading(true);
      setFetchError('');
      try {
        const data = await fetchPublicTeamDetail(teamId);
        if (cancelled) return;
        setTeam(data);
        const pkg = (data.packages || []).find((p) => String(p.id) === String(packageId));
        if (!pkg) {
          setFetchError('The requested performance package was not found or is currently inactive.');
          setSelectedPackage(null);
        } else {
          setSelectedPackage(pkg);
        }
      } catch (err) {
        if (!cancelled) {
          setFetchError(err.message || 'Failed to load team booking details.');
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }
    if (teamId && packageId) {
      loadTeamAndPackage();
    }
    return () => {
      cancelled = true;
    };
  }, [teamId, packageId]);

  // Fetch shared availability across all participating artists
  const loadAvailability = useCallback(
    async (monthStr) => {
      if (!teamId || !packageId || !monthStr) return;
      const reqId = ++availabilityReqIdRef.current;
      setAvailabilityLoading(true);
      setAvailabilityError('');

      try {
        const data = await fetchTeamPackageAvailability(teamId, packageId, monthStr);
        if (reqId === availabilityReqIdRef.current) {
          setUnavailableDates(data.unavailable_dates || []);
          setCustomerBookings(data.customer_bookings || []);
          setAvailabilityError('');
        }
      } catch (err) {
        if (reqId === availabilityReqIdRef.current) {
          console.warn('Failed to load team package availability:', err);
          setUnavailableDates(null);
          setCustomerBookings([]);
          setAvailabilityError(err.message || 'Unable to check team schedule. Please try again.');
        }
      } finally {
        if (reqId === availabilityReqIdRef.current) {
          setAvailabilityLoading(false);
        }
      }
    },
    [teamId, packageId]
  );

  const handleMonthChange = useCallback(
    (monthStr) => {
      setCurrentMonth(monthStr);
      loadAvailability(monthStr);
    },
    [loadAvailability]
  );

  useEffect(() => {
    if (!user || !selectedPackage) return;
    loadAvailability(currentMonthRef.current);
  }, [user, selectedPackage, loadAvailability]);

  // Dynamic common service coverage (only districts covered by ALL active participating members)
  const serviceCoverage = useMemo(() => {
    if (selectedPackage?.service_coverage) {
      return selectedPackage.service_coverage;
    }
    return team?.shared_coverage || { states: [], districts: [], count: 0, states_count: 0 };
  }, [selectedPackage, team]);

  const availableStates = useMemo(() => serviceCoverage.states || [], [serviceCoverage]);

  const availableDistricts = useMemo(() => {
    if (!formData.state_id) return [];
    const st = availableStates.find((s) => String(s.id) === String(formData.state_id));
    return st?.districts || [];
  }, [availableStates, formData.state_id]);

  // Auto-select state if only 1 state is in coverage
  useEffect(() => {
    if (availableStates.length === 1 && !formData.state_id) {
      const onlyState = availableStates[0];
      setFormData((prev) => ({
        ...prev,
        state_id: String(onlyState.id),
        state: onlyState.name,
      }));
    }
  }, [availableStates, formData.state_id]);

  const duplicateCustomerBooking = useMemo(() => {
    if (!formData.event_date || !customerBookings.length) return null;
    return customerBookings.find((b) => b.date === formData.event_date) || null;
  }, [formData.event_date, customerBookings]);

  const isArtistAccount = Boolean(user && (user.is_artist || user.role === 'artist'));

  function handleBackToTeam() {
    if (navigate) navigate(`/teams/${teamId}`);
    else window.location.assign(`/teams/${teamId}`);
  }

  function handleFocusField(fieldId) {
    if (fieldError.field === fieldId) {
      setFieldError({ field: '', message: '' });
    }
  }

  function pointOutField(fieldId, message) {
    setFieldError({ field: fieldId, message });
    const el = document.getElementById(fieldId);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  }

  function handleChange(e) {
    const { name, value } = e.target;
    setFormData((prev) => ({ ...prev, [name]: value }));
    if (fieldError.field) {
      setFieldError({ field: '', message: '' });
    }
    if (submitError) setSubmitError('');
  }

  function handleStateChange(e) {
    const selectedStateId = e.target.value;
    const stateObj = availableStates.find((s) => String(s.id) === String(selectedStateId));
    setFormData((prev) => ({
      ...prev,
      state_id: selectedStateId,
      state: stateObj ? stateObj.name : '',
      district_id: '',
      city: '',
    }));
    handleFocusField('stateField');
  }

  function handleDistrictChange(e) {
    const selectedDistId = e.target.value;
    const distObj = availableDistricts.find((d) => String(d.id) === String(selectedDistId));
    setFormData((prev) => ({
      ...prev,
      district_id: selectedDistId,
      city: distObj ? distObj.name : '',
    }));
    handleFocusField('districtField');
  }

  function handleGoogleMapsResolved({ latitude, longitude, finalUrl }) {
    setFormData((prev) => ({
      ...prev,
      latitude,
      longitude,
      google_maps_url: finalUrl,
    }));
  }

  async function handleConfirmMapPicker({ latitude, longitude }) {
    setFormData((prev) => ({
      ...prev,
      latitude,
      longitude,
    }));
    setMapPickerOpen(false);
    try {
      const rev = await reverseGeocodeLocation(latitude, longitude);
      if (rev && rev.success) {
        setFormData((prev) => ({
          ...prev,
          event_address: prev.event_address || rev.formatted_address || '',
        }));
      }
    } catch {
      // Non-blocking
    }
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setSubmitError('');

    if (!user) {
      const redirectPath = `/book-team/${teamId}/package/${packageId}`;
      if (navigate) navigate(`/login?redirect=${encodeURIComponent(redirectPath)}`);
      else window.location.assign(`/login?redirect=${encodeURIComponent(redirectPath)}`);
      return;
    }

    if (isArtistAccount) {
      setSubmitError('Artist accounts cannot book teams. Please use a customer account.');
      return;
    }

    if (!formData.event_type) {
      pointOutField('eventTypeField', 'Please select an event type.');
      return;
    }

    if (!formData.event_date || !formData.event_time) {
      pointOutField('eventDateTimeSection', 'Please select an available event date and start time.');
      return;
    }

    if (availabilityError) {
      pointOutField('eventDateTimeSection', 'Unable to verify team schedule. Please retry checking availability.');
      return;
    }

    if (duplicateCustomerBooking) {
      pointOutField('eventDateTimeSection', 'You already have an active booking request for this package on this date.');
      return;
    }

    if (unavailableDates && unavailableDates.includes(formData.event_date)) {
      pointOutField('eventDateTimeSection', 'One or more participating artists are unavailable on the selected date. Please choose another date.');
      return;
    }

    const combinedDt = new Date(`${formData.event_date}T${formData.event_time}:00`);
    if (isNaN(combinedDt.getTime()) || combinedDt <= new Date()) {
      pointOutField('eventDateTimeSection', 'Event date and time must be in the future.');
      return;
    }

    const audienceNum = parseInt(formData.expected_audience_size, 10);
    if (!formData.expected_audience_size || isNaN(audienceNum) || audienceNum < 1) {
      pointOutField('expectedAudienceSizeField', 'Please enter expected audience size (at least 1).');
      return;
    }

    if (availableStates.length === 0) {
      setSubmitError('This package currently has no common service districts across its participating artists.');
      return;
    }

    if (!formData.state_id) {
      pointOutField('stateField', 'Please select a state from the team’s service coverage.');
      return;
    }

    if (!formData.district_id) {
      pointOutField('districtField', 'Please select a district covered by all participating artists.');
      return;
    }

    if (!formData.event_address.trim()) {
      pointOutField('eventAddressField', 'Please enter the full event address.');
      return;
    }

    if (!formData.customer_phone.trim() || formData.customer_phone.trim().length < 7) {
      pointOutField('customerPhoneField', 'Please provide a valid contact phone number.');
      return;
    }

    setSubmitting(true);
    try {
      const eventDateIso = `${formData.event_date}T${formData.event_time}:00+05:30`;
      const locParts = [formData.venue_name.trim(), formData.city, formData.state].filter(Boolean);
      const reqNotes = [
        formData.additional_requirements.trim(),
        formData.google_maps_url.trim() ? `Google Maps: ${formData.google_maps_url.trim()}` : '',
      ]
        .filter(Boolean)
        .join('\n');

      const res = await createTeamBooking(team.id, selectedPackage.id, {
        event_type: formData.event_type,
        event_date: eventDateIso,
        venue_name: formData.venue_name.trim(),
        event_location: locParts.join(', ') || formData.event_address.trim(),
        event_address: formData.event_address.trim(),
        city: formData.city,
        state: formData.state,
        district_id: Number(formData.district_id),
        expected_audience_size: audienceNum,
        customer_phone: formData.customer_phone.trim(),
        performance_duration: selectedPackage.duration_display || `${selectedPackage.duration_minutes} mins`,
        additional_requirements: reqNotes,
        customer_message: formData.additional_requirements.trim(),
      });
      setBookingSuccessData(res.booking);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (err) {
      setSubmitError(err.message || 'Failed to submit team booking request.');
    } finally {
      setSubmitting(false);
    }
  }

  const packageDurationText = selectedPackage
    ? selectedPackage.duration_display || `${selectedPackage.duration_minutes} mins`
    : '—';

  const startingPriceText = selectedPackage
    ? `₹${Number(selectedPackage.starting_price).toLocaleString('en-IN')}`
    : '—';

  const dateFormatted = formatDisplayDate(formData.event_date);
  const timeFormatted = format12Hour(formData.event_time);
  const dateTimeString = [dateFormatted, timeFormatted].filter(Boolean).join(' • ') || '—';

  const participatingMembers = selectedPackage?.participating_members || [];

  return (
    <div className="booking-page-root">
      <Navbar
        user={user}
        onLogout={onLogout}
        currentPath={`/book-team/${teamId}/package/${packageId}`}
        navigate={navigate}
      />

      <main className="booking-page-container">
        <button
          type="button"
          className="booking-back-link"
          onClick={handleBackToTeam}
          aria-label="Back to team profile"
        >
          Back to team profile
        </button>

        <header className="booking-header-area">
          <h1 className="booking-page-title">Request a team booking</h1>
          <p className="booking-page-subtitle">
            Share your event details with the team. You won&apos;t be charged until the owner approves and all participating artists confirm.
          </p>
        </header>

        {loading && (
          <div className="booking-loading-box">
            <div className="booking-spinner" />
            <p>Loading team package &amp; shared availability...</p>
          </div>
        )}

        {!loading && fetchError && (
          <div className="booking-alert-banner" role="alert">
            <span>{fetchError}</span>
          </div>
        )}

        {!loading && !fetchError && isArtistAccount && (
          <div className="booking-alert-banner" role="alert">
            <span>Artist accounts cannot book collaboration teams. Please sign in with a customer account.</span>
          </div>
        )}

        {bookingSuccessData && (
          <div className="booking-success-box">
            <div className="booking-success-badge">REQUEST SUBMITTED</div>
            <h2 className="booking-success-title">Team Booking Request Sent</h2>
            <p className="booking-success-desc">
              Your booking request (#{bookingSuccessData.id}) for <strong>{selectedPackage?.name}</strong> with{' '}
              <strong>{team?.name}</strong> is now <span className="booking-status-tag">PENDING OWNER REVIEW</span>.
              Once the team owner approves and all participating artists confirm availability, you&apos;ll have 24 hours to complete payment.
            </p>

            <div className="booking-success-actions">
              <button
                type="button"
                className="booking-submit-btn booking-success-btn"
                onClick={() => {
                  if (navigate) navigate('/customer-dashboard?tab=bookings');
                  else window.location.assign('/customer-dashboard?tab=bookings');
                }}
              >
                Go to My Bookings
              </button>
              <button
                type="button"
                className="booking-btn-secondary"
                onClick={handleBackToTeam}
              >
                Back to Team Profile
              </button>
            </div>
          </div>
        )}

        {!loading && !fetchError && team && selectedPackage && !bookingSuccessData && (
          <div className="booking-layout">
            {/* Left Column: Structured Form */}
            <form onSubmit={handleSubmit} noValidate className="booking-form-stack">
              {submitError && (
                <div className="booking-alert-banner" role="alert">
                  <span>{submitError}</span>
                </div>
              )}

              {/* Section A: Event Details */}
              <div className="booking-card" id="eventDetailsCard">
                <div className="booking-card-header">
                  <span className="booking-card-step-badge">1</span>
                  <div>
                    <h2 className="booking-card-title">Event details</h2>
                    <p className="booking-card-desc">
                      Shared calendar checks real-time availability across all {participatingMembers.length} participating artists.
                    </p>
                  </div>
                </div>

                <div className="booking-grid-two-col">
                  {/* Event Type */}
                  <div className="booking-field" id="eventTypeField">
                    <label htmlFor="eventType" className="booking-field-label">
                      Event type <span className="booking-req">*</span>
                    </label>
                    <select
                      id="eventType"
                      name="event_type"
                      className={`booking-control ${fieldError.field === 'eventTypeField' ? 'booking-control-highlight' : ''}`}
                      value={formData.event_type}
                      onChange={handleChange}
                      onFocus={() => handleFocusField('eventTypeField')}
                      required
                    >
                      <option value="" disabled>Select event type</option>
                      {EVENT_TYPE_OPTIONS.map((opt) => (
                        <option key={opt} value={opt}>
                          {opt}
                        </option>
                      ))}
                    </select>
                    {fieldError.field === 'eventTypeField' && (
                      <div className="booking-field-pointer" role="alert">
                        <span>{fieldError.message}</span>
                      </div>
                    )}
                  </div>

                  {/* Expected Audience Size */}
                  <div className="booking-field" id="expectedAudienceSizeField">
                    <label htmlFor="expectedAudienceSize" className="booking-field-label">
                      Expected audience size <span className="booking-req">*</span>
                    </label>
                    <input
                      id="expectedAudienceSize"
                      name="expected_audience_size"
                      type="number"
                      min="1"
                      className={`booking-control ${fieldError.field === 'expectedAudienceSizeField' ? 'booking-control-highlight' : ''}`}
                      placeholder="e.g. 250"
                      value={formData.expected_audience_size}
                      onChange={handleChange}
                      onFocus={() => handleFocusField('expectedAudienceSizeField')}
                      required
                    />
                    {fieldError.field === 'expectedAudienceSizeField' && (
                      <div className="booking-field-pointer" role="alert">
                        <span>{fieldError.message}</span>
                      </div>
                    )}
                  </div>
                </div>

                {/* Read-only Performance Duration */}
                <div className="booking-field">
                  <label htmlFor="packageDurationReadOnly" className="booking-field-label">
                    Performance duration <span className="booking-optional">From selected package</span>
                  </label>
                  <input
                    id="packageDurationReadOnly"
                    type="text"
                    className="booking-control"
                    value={packageDurationText}
                    readOnly
                    disabled
                    style={{ opacity: 0.8, cursor: 'not-allowed' }}
                  />
                </div>

                {/* Shared Calendar Date & Time Picker */}
                <div
                  id="eventDateTimeSection"
                  className={`booking-field ${fieldError.field === 'eventDateTimeSection' ? 'booking-field-highlight' : ''}`}
                >
                  <label className="booking-field-label">
                    Event date &amp; start time <span className="booking-req">*</span>
                  </label>
                  <BookingCalendarPicker
                    selectedDate={formData.event_date}
                    selectedTime={formData.event_time}
                    onDateChange={(val) => {
                      setFormData((prev) => ({ ...prev, event_date: val }));
                      handleFocusField('eventDateTimeSection');
                    }}
                    onTimeChange={(val) => {
                      setFormData((prev) => ({ ...prev, event_time: val }));
                      handleFocusField('eventDateTimeSection');
                    }}
                    unavailableDates={unavailableDates}
                    onMonthChange={handleMonthChange}
                    isLoadingAvailability={availabilityLoading}
                    availabilityError={availabilityError}
                  />
                  {duplicateCustomerBooking && (
                    <div className="booking-duplicate-warning-box" role="alert">
                      <div className="booking-duplicate-warning-title">
                        You already have an active booking request for this package on {formData.event_date}.
                      </div>
                      <p className="booking-duplicate-warning-desc">
                        Status: <strong>{duplicateCustomerBooking.status}</strong> (#{duplicateCustomerBooking.id}). Visit{' '}
                        <strong>My Team Bookings</strong> to manage it.
                      </p>
                    </div>
                  )}
                  {fieldError.field === 'eventDateTimeSection' && (
                    <div className="booking-field-pointer" role="alert">
                      <span>{fieldError.message}</span>
                    </div>
                  )}
                </div>
              </div>

              {/* Section B: Event Location */}
              <div className="booking-card" id="eventLocationCard">
                <div className="booking-card-header">
                  <span className="booking-card-step-badge">2</span>
                  <div>
                    <h2 className="booking-card-title">Event location</h2>
                    <p className="booking-card-desc">
                      Restricted to districts covered by all participating artists of this package.
                    </p>
                  </div>
                </div>

                {availableStates.length === 0 ? (
                  <div className="booking-alert-banner" role="alert">
                    <span>
                      No common service districts are currently available across all participating artists in this package.
                      The team members must share at least one service district before this package can be booked.
                    </span>
                  </div>
                ) : (
                  <>
                    <div className="booking-travel-note-banner">
                      <span>
                        Shared service coverage: <strong>{serviceCoverage.count} district{serviceCoverage.count === 1 ? '' : 's'}</strong> across{' '}
                        <strong>{availableStates.length} state{availableStates.length === 1 ? '' : 's'}</strong>
                      </span>
                    </div>

                    <div className="booking-grid-two-col">
                      {/* State Dropdown */}
                      <div className="booking-field" id="stateField">
                        <label htmlFor="stateSelect" className="booking-field-label">
                          State <span className="booking-req">*</span>
                        </label>
                        <select
                          id="stateSelect"
                          name="state_id"
                          className={`booking-control ${fieldError.field === 'stateField' ? 'booking-control-highlight' : ''}`}
                          value={formData.state_id}
                          onChange={handleStateChange}
                          onFocus={() => handleFocusField('stateField')}
                          required
                        >
                          <option value="">Select state</option>
                          {availableStates.map((st) => (
                            <option key={st.id} value={st.id}>
                              {st.name}
                            </option>
                          ))}
                        </select>
                        {fieldError.field === 'stateField' && (
                          <div className="booking-field-pointer" role="alert">
                            <span>{fieldError.message}</span>
                          </div>
                        )}
                      </div>

                      {/* District Dropdown */}
                      <div className="booking-field" id="districtField">
                        <label htmlFor="districtSelect" className="booking-field-label">
                          District <span className="booking-req">*</span>
                        </label>
                        <select
                          id="districtSelect"
                          name="district_id"
                          className={`booking-control ${fieldError.field === 'districtField' ? 'booking-control-highlight' : ''}`}
                          value={formData.district_id}
                          onChange={handleDistrictChange}
                          onFocus={() => handleFocusField('districtField')}
                          disabled={!formData.state_id}
                          required
                        >
                          <option value="">
                            {formData.state_id ? 'Select district' : 'Select a state first'}
                          </option>
                          {availableDistricts.map((dist) => (
                            <option key={dist.id} value={dist.id}>
                              {dist.name}
                            </option>
                          ))}
                        </select>
                        {fieldError.field === 'districtField' && (
                          <div className="booking-field-pointer" role="alert">
                            <span>{fieldError.message}</span>
                          </div>
                        )}
                      </div>
                    </div>
                  </>
                )}

                <div className="booking-grid-two-col">
                  {/* Venue Name / Landmark */}
                  <div className="booking-field" id="venueNameField">
                    <label htmlFor="venueNameInput" className="booking-field-label">
                      Venue name / Landmark <span className="booking-optional">Optional</span>
                    </label>
                    <input
                      id="venueNameInput"
                      name="venue_name"
                      type="text"
                      className="booking-control"
                      placeholder="e.g. Grand Convention Centre"
                      value={formData.venue_name}
                      onChange={handleChange}
                    />
                  </div>

                  {/* Full Event Address */}
                  <div className="booking-field" id="eventAddressField">
                    <label htmlFor="eventAddressInput" className="booking-field-label">
                      Full event address <span className="booking-req">*</span>
                    </label>
                    <input
                      id="eventAddressInput"
                      name="event_address"
                      type="text"
                      className={`booking-control ${fieldError.field === 'eventAddressField' ? 'booking-control-highlight' : ''}`}
                      placeholder="Street address, area, pin code"
                      value={formData.event_address}
                      onChange={handleChange}
                      onFocus={() => handleFocusField('eventAddressField')}
                      required
                    />
                    {fieldError.field === 'eventAddressField' && (
                      <div className="booking-field-pointer" role="alert">
                        <span>{fieldError.message}</span>
                      </div>
                    )}
                  </div>
                </div>

                {/* Google Maps Link */}
                <div className="booking-field" id="googleMapsLinkField">
                  <GoogleMapsLink
                    id="googleMapsLinkInput"
                    value={formData.google_maps_url}
                    onChange={(val) => setFormData((prev) => ({ ...prev, google_maps_url: val }))}
                    onResolvedCoordinates={handleGoogleMapsResolved}
                  />
                </div>

                {/* Map Preview & Pin Picker */}
                <div className="booking-field">
                  <LocationPreview
                    latitude={formData.latitude}
                    longitude={formData.longitude}
                    areaName={formData.city || formData.state}
                    venueName={formData.venue_name}
                    onOpenPicker={() => setMapPickerOpen(true)}
                  />
                </div>

                <LocationMapPicker
                  isOpen={mapPickerOpen}
                  initialLat={formData.latitude}
                  initialLng={formData.longitude}
                  areaName={formData.city || formData.state}
                  venueName={formData.venue_name}
                  onConfirm={handleConfirmMapPicker}
                  onClose={() => setMapPickerOpen(false)}
                />
              </div>

              {/* Section C: Contact & Requirements */}
              <div className="booking-card" id="contactRequirementsCard">
                <div className="booking-card-header">
                  <span className="booking-card-step-badge">3</span>
                  <div>
                    <h2 className="booking-card-title">Contact &amp; requirements</h2>
                    <p className="booking-card-desc">Share contact details and any stage or setup notes.</p>
                  </div>
                </div>

                <div className="booking-field" id="customerPhoneField">
                  <label htmlFor="customerPhone" className="booking-field-label">
                    Contact phone <span className="booking-req">*</span>
                  </label>
                  <input
                    id="customerPhone"
                    name="customer_phone"
                    type="tel"
                    className={`booking-control ${fieldError.field === 'customerPhoneField' ? 'booking-control-highlight' : ''}`}
                    placeholder="e.g. 9876543210"
                    value={formData.customer_phone}
                    onChange={handleChange}
                    onFocus={() => handleFocusField('customerPhoneField')}
                    required
                    autoComplete="tel"
                  />
                  {fieldError.field === 'customerPhoneField' && (
                    <div className="booking-field-pointer" role="alert">
                      <span>{fieldError.message}</span>
                    </div>
                  )}
                </div>

                <div className="booking-field">
                  <label htmlFor="additionalRequirements" className="booking-field-label">
                    Special requirements / message <span className="booking-optional">Optional</span>
                  </label>
                  <textarea
                    id="additionalRequirements"
                    name="additional_requirements"
                    rows={3}
                    className="booking-control booking-textarea"
                    placeholder="Sound system, instruments, stage setup, or any special requests..."
                    value={formData.additional_requirements}
                    onChange={handleChange}
                  />
                </div>
              </div>

              <div className="booking-submit-wrapper">
                <button
                  type="submit"
                  className="booking-submit-btn"
                  disabled={
                    submitting ||
                    isArtistAccount ||
                    Boolean(duplicateCustomerBooking) ||
                    availableStates.length === 0
                  }
                >
                  {submitting
                    ? 'Submitting Team Request...'
                    : duplicateCustomerBooking
                    ? 'Date Already Requested'
                    : 'Submit Booking Request'}
                </button>
                <div className="booking-required-notice">* Required fields · No payment charged now</div>
              </div>
            </form>

            {/* Right Column: Sticky Summary */}
            <aside className="booking-sidebar">
              <div className="booking-artist-card">
                <div className="booking-artist-top">
                  <div className="booking-artist-avatar-wrap">
                    {team.profile_image ? (
                      <img
                        src={team.profile_image}
                        alt={team.name}
                        className="booking-artist-avatar-img"
                      />
                    ) : (
                      <div className="booking-artist-avatar-placeholder">
                        {team.name?.charAt(0).toUpperCase()}
                      </div>
                    )}
                  </div>
                  <div className="booking-artist-meta">
                    <h3 className="booking-artist-name">{team.name}</h3>
                    <p className="booking-artist-cat">{team.category_name || 'Collaboration Team'}</p>
                  </div>
                </div>

                <div className="booking-artist-divider" />

                <div className="booking-artist-stats-row">
                  <div className="booking-artist-stat">
                    <span className="booking-artist-stat-label">Selected package</span>
                    <span className="booking-artist-stat-val">{selectedPackage.name}</span>
                  </div>
                  <div className="booking-artist-stat text-right">
                    <span className="booking-artist-stat-label">Starting price</span>
                    <span className="booking-artist-price-val">{startingPriceText}</span>
                  </div>
                </div>

                <div className="booking-artist-travel-box">
                  <div className="booking-artist-travel-info">
                    <span className="booking-artist-travel-label">Service coverage</span>
                    <span className="booking-artist-travel-val">
                      {serviceCoverage.count > 0
                        ? `${serviceCoverage.count} common district${serviceCoverage.count === 1 ? '' : 's'} (${availableStates.map((s) => s.name).join(', ')})`
                        : 'No common service districts'}
                    </span>
                  </div>
                </div>

                {participatingMembers.length > 0 && (
                  <div style={{ marginTop: '14px', paddingTop: '12px', borderTop: '1px solid rgba(255,255,255,0.08)' }}>
                    <div className="booking-artist-stat-label" style={{ marginBottom: '8px', display: 'block' }}>
                      Participating artists ({participatingMembers.length})
                    </div>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                      {participatingMembers.map((m) => (
                        <span
                          key={m.id || m.artist_id}
                          style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '6px',
                            background: '#1e1e1e',
                            border: '1px solid #333',
                            borderRadius: '16px',
                            padding: '4px 10px',
                            fontSize: '0.8rem',
                            color: '#f3f4f6',
                          }}
                        >
                          <span>{m.stage_name}</span>
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              <div className="booking-summary-card">
                <h3 className="booking-summary-title">Booking summary</h3>
                <div className="booking-summary-list">
                  <div className="booking-summary-row is-datetime">
                    <span className="booking-summary-label">Date &amp; Time</span>
                    <span className="booking-summary-value">{dateTimeString}</span>
                  </div>
                  <div className="booking-summary-row">
                    <span className="booking-summary-label">Event type</span>
                    <span className="booking-summary-value">{formData.event_type || '—'}</span>
                  </div>
                  <div className="booking-summary-row">
                    <span className="booking-summary-label">Location</span>
                    <span className="booking-summary-value">
                      {[formData.city, formData.state].filter(Boolean).join(', ') || '—'}
                    </span>
                  </div>
                  <div className="booking-summary-row">
                    <span className="booking-summary-label">Venue</span>
                    <span className="booking-summary-value">{formData.venue_name || '—'}</span>
                  </div>
                  <div className="booking-summary-row">
                    <span className="booking-summary-label">Duration</span>
                    <span className="booking-summary-value">{packageDurationText}</span>
                  </div>
                  <div className="booking-summary-row">
                    <span className="booking-summary-label">Audience size</span>
                    <span className="booking-summary-value">{formData.expected_audience_size || '—'}</span>
                  </div>
                  <div className="booking-summary-row is-budget">
                    <span className="booking-summary-label">Package price</span>
                    <span className="booking-summary-budget-value">{startingPriceText}</span>
                  </div>
                </div>
              </div>

              <div className="booking-next-card">
                <h3 className="booking-next-title">Booking process &amp; payment</h3>
                <ol className="booking-next-steps">
                  <li className="booking-next-step-item">
                    <span className="booking-next-step-num">1</span>
                    <span className="booking-next-step-text">Team owner reviews and approves your request</span>
                  </li>
                  <li className="booking-next-step-item">
                    <span className="booking-next-step-num">2</span>
                    <span className="booking-next-step-text">All participating artists confirm availability (48h)</span>
                  </li>
                  <li className="booking-next-step-item">
                    <span className="booking-next-step-num">3</span>
                    <span className="booking-next-step-text">Pay securely within 24 hours after confirmation</span>
                  </li>
                </ol>
              </div>
            </aside>
          </div>
        )}
      </main>

      <Footer />
    </div>
  );
}
