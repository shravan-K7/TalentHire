import { useState, useEffect, useRef } from 'react';
import { searchLocationsByQuery } from '../../services/locationService';

/**
 * Searchable City / District autocomplete for the Hero search bar.
 * - Uses existing /api/locations/districts/ and /api/locations/cities/ APIs
 * - Debounces input, supports keyboard navigation (ArrowUp/Down/Enter/Escape)
 * - Displays loading, empty, and error states
 * - Clears selectedLocation whenever input text is manually edited
 */
export default function HeroLocationAutocomplete({
  inputId = 'search-city',
  value = '',
  selectedLocation = null,
  onInputChange,
  onSelectLocation,
  placeholder = 'City or district',
}) {
  const [isOpen, setIsOpen] = useState(false);
  const [suggestions, setSuggestions] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [activeIndex, setActiveIndex] = useState(-1);

  const containerRef = useRef(null);
  const debounceRef = useRef(null);
  const abortRef = useRef(null);

  // Close dropdown on outside click
  useEffect(() => {
    function handleOutsideClick(e) {
      if (containerRef.current && !containerRef.current.contains(e.target)) {
        setIsOpen(false);
        setActiveIndex(-1);
      }
    }
    document.addEventListener('mousedown', handleOutsideClick);
    document.addEventListener('touchstart', handleOutsideClick);
    return () => {
      document.removeEventListener('mousedown', handleOutsideClick);
      document.removeEventListener('touchstart', handleOutsideClick);
    };
  }, []);

  // Debounced search when input text changes and no location is currently locked in
  useEffect(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    if (abortRef.current) abortRef.current.abort();

    const trimmed = (value || '').trim();
    if (selectedLocation || trimmed.length < 2) {
      setSuggestions([]);
      setLoading(false);
      setError('');
      setActiveIndex(-1);
      return undefined;
    }

    setLoading(true);
    setError('');
    setIsOpen(true);

    debounceRef.current = setTimeout(async () => {
      const controller = new AbortController();
      abortRef.current = controller;
      const res = await searchLocationsByQuery(trimmed, controller.signal);
      if (res.aborted) return;

      setLoading(false);
      if (res.error) {
        setError(res.error);
        setSuggestions([]);
      } else {
        setError('');
        setSuggestions(res.suggestions || []);
      }
      setActiveIndex(-1);
    }, 250);

    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
      if (abortRef.current) abortRef.current.abort();
    };
  }, [value, selectedLocation]);

  function handleChange(e) {
    const nextVal = e.target.value;
    onInputChange(nextVal);
    if (nextVal.trim().length >= 2) {
      setIsOpen(true);
    } else {
      setIsOpen(false);
    }
  }

  function handlePick(item) {
    onSelectLocation(item);
    setIsOpen(false);
    setActiveIndex(-1);
  }

  function handleKeyDown(e) {
    if (!isOpen) {
      if (e.key === 'ArrowDown' && suggestions.length > 0) {
        setIsOpen(true);
        setActiveIndex(0);
        e.preventDefault();
      }
      return;
    }

    if (e.key === 'ArrowDown') {
      e.preventDefault();
      if (suggestions.length > 0) {
        setActiveIndex((prev) => (prev + 1) % suggestions.length);
      }
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      if (suggestions.length > 0) {
        setActiveIndex((prev) => (prev <= 0 ? suggestions.length - 1 : prev - 1));
      }
    } else if (e.key === 'Enter') {
      if (activeIndex >= 0 && activeIndex < suggestions.length) {
        e.preventDefault();
        handlePick(suggestions[activeIndex]);
      }
    } else if (e.key === 'Escape') {
      setIsOpen(false);
      setActiveIndex(-1);
    }
  }

  const showDropdown = isOpen && !selectedLocation && (value || '').trim().length >= 2;

  return (
    <div className="hero-loc-autocomplete" ref={containerRef}>
      <input
        id={inputId}
        type="text"
        autoComplete="off"
        placeholder={placeholder}
        value={value}
        onChange={handleChange}
        onFocus={() => {
          if (!selectedLocation && (value || '').trim().length >= 2) {
            setIsOpen(true);
          }
        }}
        onKeyDown={handleKeyDown}
        role="combobox"
        aria-expanded={showDropdown}
        aria-autocomplete="list"
        aria-controls={`${inputId}-listbox`}
        aria-activedescendant={
          activeIndex >= 0 && suggestions[activeIndex]
            ? `${inputId}-option-${suggestions[activeIndex].key}`
            : undefined
        }
      />

      {showDropdown && (
        <div
          id={`${inputId}-listbox`}
          className="hero-loc-dropdown"
          role="listbox"
          aria-label="Location suggestions"
        >
          {loading && (
            <div className="hero-loc-status" role="status">
              Searching locations...
            </div>
          )}

          {!loading && error && (
            <div className="hero-loc-status is-error" role="alert">
              {error}
            </div>
          )}

          {!loading && !error && suggestions.length === 0 && (
            <div className="hero-loc-status">
              No matching city or district found
            </div>
          )}

          {!loading &&
            !error &&
            suggestions.map((item, idx) => (
              <button
                key={item.key}
                id={`${inputId}-option-${item.key}`}
                type="button"
                role="option"
                aria-selected={idx === activeIndex}
                className={`hero-loc-option ${idx === activeIndex ? 'is-active' : ''}`}
                onMouseDown={(e) => {
                  // Prevent input blur before selection
                  e.preventDefault();
                  handlePick(item);
                }}
              >
                <span className="hero-loc-primary">{item.primary}</span>
                {item.secondary && (
                  <span className="hero-loc-secondary">{item.secondary}</span>
                )}
              </button>
            ))}
        </div>
      )}
    </div>
  );
}
