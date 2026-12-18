const DURATION_OPTIONS = [
  { label: '30 minutes', hours: 0.5 },
  { label: '1 hour', hours: 1 },
  { label: '1.5 hours', hours: 1.5 },
  { label: '2 hours', hours: 2 },
  { label: '2.5 hours', hours: 2.5 },
  { label: '3 hours', hours: 3 },
  { label: '3.5 hours', hours: 3.5 },
  { label: '4 hours', hours: 4 },
  { label: '5 hours', hours: 5 },
  { label: '6 hours', hours: 6 },
  { label: '8 hours', hours: 8 },
  { label: '4+ hours', hours: null },
  { label: 'To be discussed', hours: null },
];

export default function PerformanceRequirements({
  formData,
  handleChange,
  fieldError = { field: '', message: '' },
  onFocusField,
  maxPerformingHours = null,
}) {
  const maxHoursNum =
    maxPerformingHours !== null &&
    maxPerformingHours !== undefined &&
    maxPerformingHours !== '' &&
    !Number.isNaN(Number(maxPerformingHours))
      ? Number(maxPerformingHours)
      : null;

  const availableOptions = DURATION_OPTIONS.filter((opt) => {
    if (maxHoursNum === null) {
      return opt.hours === null || [0.5, 1, 1.5, 2, 2.5, 3].includes(opt.hours);
    }
    return opt.hours !== null && opt.hours <= maxHoursNum;
  });
  return (
    <div className="booking-card" id="performanceRequirementsCard">
      <div className="booking-card-header">
        <span className="booking-card-step-badge">3</span>
        <div>
          <h2 className="booking-card-title">Contact &amp; performance requirements</h2>
          <p className="booking-card-desc">Help the artist plan for your event.</p>
        </div>
      </div>

      <div className="booking-grid-two-col">
        {/* Phone number */}
        <div className="booking-field" id="customerPhoneField">
          <label htmlFor="customerPhone" className="booking-field-label">
            Phone number <span className="booking-req">*</span>
          </label>
          <input
            id="customerPhone"
            name="customer_phone"
            type="tel"
            className={`booking-control ${fieldError.field === 'customerPhone' ? 'booking-control-highlight' : ''}`}
            placeholder="e.g. 7907899186"
            value={formData.customer_phone || ''}
            onChange={handleChange}
            onFocus={() => onFocusField && onFocusField('customerPhone')}
            required
            autoComplete="tel"
          />
          {fieldError.field === 'customerPhone' && (
            <div className="booking-field-pointer" role="alert">
              <span>{fieldError.message}</span>
            </div>
          )}
        </div>

        {/* Performance duration */}
        <div className="booking-field" id="performanceDurationField">
          <label htmlFor="performanceDuration" className="booking-field-label">
            Performance duration <span className="booking-req">*</span>
          </label>
          <select
            id="performanceDuration"
            name="performance_duration"
            className={`booking-control ${fieldError.field === 'performanceDuration' ? 'booking-control-highlight' : ''}`}
            value={formData.performance_duration || ''}
            onChange={handleChange}
            onFocus={() => onFocusField && onFocusField('performanceDuration')}
            required
          >
            <option value="" disabled>Select duration</option>
            {availableOptions.map((opt) => (
              <option key={opt.label} value={opt.label}>
                {opt.label}
              </option>
            ))}
          </select>
          {maxHoursNum !== null && (
            <p className="booking-field-hint" style={{ marginTop: '6px', fontSize: '0.82rem', color: '#a0a0a0' }}>
              Artist performs up to {maxHoursNum} {maxHoursNum === 1 ? 'hour' : 'hours'} max.
            </p>
          )}
          {fieldError.field === 'performanceDuration' && (
            <div className="booking-field-pointer" role="alert">
              <span>{fieldError.message}</span>
            </div>
          )}
        </div>
      </div>

      <div className="booking-grid-two-col">
        {/* Expected audience size */}
        <div className="booking-field" id="expectedAudienceSizeField">
          <label htmlFor="expectedAudienceSize" className="booking-field-label">
            Expected audience size <span className="booking-req">*</span>
          </label>
          <input
            id="expectedAudienceSize"
            name="expected_audience_size"
            type="number"
            min="1"
            className={`booking-control ${fieldError.field === 'expectedAudienceSize' ? 'booking-control-highlight' : ''}`}
            placeholder="e.g. 250"
            value={formData.expected_audience_size || ''}
            onChange={handleChange}
            onFocus={() => onFocusField && onFocusField('expectedAudienceSize')}
            required
          />
          {fieldError.field === 'expectedAudienceSize' && (
            <div className="booking-field-pointer" role="alert">
              <span>{fieldError.message}</span>
            </div>
          )}
        </div>

        {/* Budget */}
        <div className="booking-field" id="budgetField">
          <label htmlFor="budget" className="booking-field-label">
            Your budget (₹) <span className="booking-optional">Optional</span>
          </label>
          <input
            id="budget"
            name="budget"
            type="number"
            min="0"
            className={`booking-control ${fieldError.field === 'budget' ? 'booking-control-highlight' : ''}`}
            placeholder="e.g. 5000"
            value={formData.budget || ''}
            onChange={handleChange}
          />
          {fieldError.field === 'budget' && (
            <div className="booking-field-pointer" role="alert">
              <span>{fieldError.message}</span>
            </div>
          )}
        </div>
      </div>

      {/* Additional requirements */}
      <div className="booking-field">
        <label htmlFor="additionalRequirements" className="booking-field-label">
          Additional requirements <span className="booking-optional">Optional</span>
        </label>
        <textarea
          id="additionalRequirements"
          name="additional_requirements"
          rows={3}
          className="booking-control booking-textarea"
          placeholder="Sound system, instruments, accommodation, travel, dress code or other instructions"
          value={formData.additional_requirements || ''}
          onChange={handleChange}
        />
      </div>
    </div>
  );
}
