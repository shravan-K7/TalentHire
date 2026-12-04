/**
 * Location API Client for TalentHire.
 * Interfaces with Photon Geocoding API (OpenStreetMap-based, no API key required),
 * Photon Reverse Geocoding, and safe backend Google Maps link resolver.
 */

import { getCsrfToken } from '../services/authService';

/**
 * Autocompletes Indian locations (areas, villages, towns, cities, districts, streets)
 * using the Photon Geocoding API via the TalentHire backend.
 * Returns coordinates directly in each suggestion.
 * @param {string} query
 * @returns {Promise<{suggestions: Array, error?: string, provider_unavailable?: boolean}>}
 */
export async function autocompleteLocations(query) {
  const clean = (query || '').trim();
  if (clean.length < 2) {
    return { suggestions: [] };
  }

  try {
    const res = await fetch(`/api/locations/autocomplete/?query=${encodeURIComponent(clean)}`, {
      method: 'GET',
      credentials: 'include',
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      return {
        suggestions: [],
        error: data.error || 'Failed to search locations.',
        provider_unavailable: Boolean(data.provider_unavailable),
      };
    }
    return data;
  } catch {
    return {
      suggestions: [],
      error: 'Unable to reach location service. You can enter your location manually.',
      provider_unavailable: true,
    };
  }
}

/**
 * Reverse geocodes coordinates (lat, lon) to a readable address via Photon.
 * @param {number} lat
 * @param {number} lon
 * @returns {Promise<{success: boolean, place_name?: string, formatted_address?: string, city?: string, state?: string, district?: string, error?: string}>}
 */
export async function reverseGeocodeLocation(lat, lon) {
  if (lat == null || lon == null) {
    return { success: false, error: 'Coordinates are required.' };
  }

  try {
    const res = await fetch(`/api/locations/reverse/?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}`, {
      method: 'GET',
      credentials: 'include',
    });
    const data = await res.json().catch(() => ({}));
    return data;
  } catch {
    return { success: false, error: 'Network error performing reverse geocode.' };
  }
}

/**
 * Retrieves coordinates and detailed address for backwards-compatibility.
 * @param {string} placeId
 * @param {object} [moreData]
 * @returns {Promise<object>}
 */
export async function fetchLocationDetails(placeId, moreData) {
  if (!placeId) {
    return { error: 'Place ID is required' };
  }

  try {
    let url = `/api/locations/details/?place_id=${encodeURIComponent(placeId)}`;
    if (moreData && typeof moreData === 'object') {
      url += `&more=${encodeURIComponent(JSON.stringify(moreData))}`;
    }

    const res = await fetch(url, {
      method: 'GET',
      credentials: 'include',
    });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      return { error: errData.error || 'Failed to retrieve place details.' };
    }
    return await res.json();
  } catch {
    return { error: 'Unable to retrieve location details.' };
  }
}

/**
 * Safely resolves a pasted Google Maps sharing link (e.g. maps.app.goo.gl)
 * to extract coordinates via SSRF-protected backend.
 * @param {string} mapUrl
 * @returns {Promise<{success: boolean, latitude?: number, longitude?: number, error?: string}>}
 */
export async function resolveGoogleMapsLink(mapUrl) {
  const clean = (mapUrl || '').trim();
  if (!clean) {
    return { success: false, error: 'Please enter a Google Maps link.' };
  }

  try {
    const token = await getCsrfToken();
    const res = await fetch('/api/locations/resolve-map-link/', {
      method: 'POST',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': token,
      },
      body: JSON.stringify({ url: clean }),
    });

    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.success) {
      return {
        success: false,
        error: data.error || 'Could not extract location from link.',
      };
    }
    return data;
  } catch {
    return {
      success: false,
      error: 'Network error verifying Google Maps link.',
    };
  }
}

/**
 * Fetches all Indian states and union territories.
 * @returns {Promise<{states: Array, error?: string}>}
 */
export async function fetchIndianStates() {
  try {
    const res = await fetch('/api/locations/states/?country=IN', {
      method: 'GET',
      credentials: 'include',
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      return { states: [], error: data.error || 'Failed to load states.' };
    }
    return { states: Array.isArray(data.states) ? data.states : [] };
  } catch {
    return { states: [], error: 'Network error loading states.' };
  }
}

/**
 * Fetches districts for a given state ID.
 * @param {number|string} stateId
 * @returns {Promise<{districts: Array, error?: string}>}
 */
export async function fetchDistrictsByState(stateId) {
  if (!stateId) {
    return { districts: [] };
  }
  try {
    const res = await fetch(`/api/locations/districts/?state_id=${encodeURIComponent(stateId)}`, {
      method: 'GET',
      credentials: 'include',
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      return { districts: [], error: data.error || 'Failed to load districts.' };
    }
    return { districts: Array.isArray(data.districts) ? data.districts : [] };
  } catch {
    return { districts: [], error: 'Network error loading districts.' };
  }
}

/**
 * Fetches optional cities/towns for a given district ID.
 * @param {number|string} districtId
 * @returns {Promise<{cities: Array, error?: string}>}
 */
export async function fetchCitiesByDistrict(districtId) {
  if (!districtId) {
    return { cities: [] };
  }
  try {
    const res = await fetch(`/api/locations/cities/?district_id=${encodeURIComponent(districtId)}`, {
      method: 'GET',
      credentials: 'include',
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      return { cities: [], error: data.error || 'Failed to load cities.' };
    }
    return { cities: Array.isArray(data.cities) ? data.cities : [] };
  } catch {
    return { cities: [], error: 'Network error loading cities.' };
  }
}

/**
 * Searches Indian districts and cities by name using existing location APIs.
 * Returns normalized suggestions with state_id, district_id, optional city_id, and state_name.
 * @param {string} query
 * @param {AbortSignal} [signal]
 * @returns {Promise<{suggestions: Array, error?: string}>}
 */
export async function searchLocationsByQuery(query, signal) {
  const clean = (query || '').trim();
  if (clean.length < 2) {
    return { suggestions: [] };
  }

  try {
    const [distRes, cityRes] = await Promise.all([
      fetch(`/api/locations/districts/?q=${encodeURIComponent(clean)}`, {
        method: 'GET',
        credentials: 'include',
        signal,
      }),
      fetch(`/api/locations/cities/?q=${encodeURIComponent(clean)}`, {
        method: 'GET',
        credentials: 'include',
        signal,
      }),
    ]);

    if (!distRes.ok && !cityRes.ok) {
      return { suggestions: [], error: 'Unable to load location suggestions.' };
    }

    const distData = distRes.ok ? await distRes.json().catch(() => ({})) : {};
    const cityData = cityRes.ok ? await cityRes.json().catch(() => ({})) : {};

    const districts = Array.isArray(distData.districts) ? distData.districts : [];
    const cities = Array.isArray(cityData.cities) ? cityData.cities : [];

    const suggestions = [];
    const seenDistrictKeys = new Set();

    for (const d of districts) {
      const stateName = d.state_name || '';
      const key = `district-${d.id}`;
      seenDistrictKeys.add(`${String(d.name).toLowerCase()}|${d.state_id}`);
      suggestions.push({
        key,
        type: 'district',
        primary: d.name,
        secondary: stateName,
        label: stateName ? `${d.name}, ${stateName}` : d.name,
        state_id: d.state_id,
        district_id: d.id,
        city_id: null,
      });
    }

    for (const c of cities) {
      const distName = c.district_name || '';
      const stateName = c.state_name || '';
      const cityLower = String(c.name || '').toLowerCase();
      if (seenDistrictKeys.has(`${cityLower}|${c.state_id}`)) {
        continue;
      }
      const secondary = [distName, stateName].filter(Boolean).join(', ');
      suggestions.push({
        key: `city-${c.id}`,
        type: 'city',
        primary: c.name,
        secondary,
        label: stateName ? `${c.name}, ${stateName}` : c.name,
        state_id: c.state_id,
        district_id: c.district_id,
        city_id: c.id,
      });
    }

    const qLower = clean.toLowerCase();
    suggestions.sort((a, b) => {
      const aStarts = a.primary.toLowerCase().startsWith(qLower) ? 0 : 1;
      const bStarts = b.primary.toLowerCase().startsWith(qLower) ? 0 : 1;
      if (aStarts !== bStarts) return aStarts - bStarts;
      if (a.type !== b.type) return a.type === 'district' ? -1 : 1;
      return a.primary.localeCompare(b.primary);
    });

    return { suggestions: suggestions.slice(0, 10) };
  } catch (err) {
    if (err && err.name === 'AbortError') {
      return { suggestions: [], aborted: true };
    }
    return { suggestions: [], error: 'Network error while searching locations.' };
  }
}
