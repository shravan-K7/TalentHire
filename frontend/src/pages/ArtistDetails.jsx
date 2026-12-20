import { useState, useEffect, useMemo, useRef } from 'react';
import { Heart } from 'lucide-react';
import Navbar from '../components/common/Navbar';
import Footer from '../components/common/Footer';
import FavoriteHeartButton from '../components/common/FavoriteHeartButton';
import useScrollReveal from '../hooks/useScrollReveal';
import { fetchArtistDetail, toggleFavoriteArtist } from '../services/authService';
import '../css/Artists.css';
import '../css/ArtistDetails.css';

// Default curated stage imagery matching the design reference
const DEFAULT_STAGE_PHOTOS = [
  {
    url: 'https://images.unsplash.com/photo-1516450360452-9312f5e86fc7?auto=format&fit=crop&w=1200&q=80',
    title: 'Live Concert Performance',
  },
  {
    url: 'https://images.unsplash.com/photo-1511578314322-379afb476865?auto=format&fit=crop&w=700&q=80',
    title: 'Live Event - Close Up',
  },
  {
    url: 'https://images.unsplash.com/photo-1517457373958-b7bdd4587205?auto=format&fit=crop&w=700&q=80',
    title: 'Corporate Event Setup',
  },
  {
    url: 'https://images.unsplash.com/photo-1465847899084-d164df4dedc6?auto=format&fit=crop&w=700&q=80',
    title: 'Orchestra Performance',
  },
  {
    url: 'https://images.unsplash.com/photo-1492684223066-81342ee5ff30?auto=format&fit=crop&w=700&q=80',
    title: 'Festival Crowd',
  },
];

// Curated performance reel fallbacks matching the design reference
const DEFAULT_REEL_ITEMS = [
  {
    id: 'def-reel-1',
    title: 'Live Concert Highlights',
    duration: '03:24',
    thumbnail_url: 'https://images.unsplash.com/photo-1516450360452-9312f5e86fc7?auto=format&fit=crop&w=700&q=80',
    youtube_embed_url: 'https://www.youtube.com/embed/dQw4w9WgXcQ?autoplay=1',
  },
  {
    id: 'def-reel-2',
    title: 'Wedding Performance',
    duration: '02:46',
    thumbnail_url: 'https://images.unsplash.com/photo-1511578314322-379afb476865?auto=format&fit=crop&w=700&q=80',
    youtube_embed_url: 'https://www.youtube.com/embed/dQw4w9WgXcQ?autoplay=1',
  },
  {
    id: 'def-reel-3',
    title: 'Orchestra Collaboration',
    duration: '04:10',
    thumbnail_url: 'https://images.unsplash.com/photo-1465847899084-d164df4dedc6?auto=format&fit=crop&w=700&q=80',
    youtube_embed_url: 'https://www.youtube.com/embed/dQw4w9WgXcQ?autoplay=1',
  },
];

function ArtistDetails({ artistId, user, onLogout, navigate }) {
  const revealRoot = useRef(null);
  useScrollReveal(revealRoot);
  const [artist, setArtist] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Shortlist / Favorite State
  const [isShortlisted, setIsShortlisted] = useState(false);
  const [shortlistLoading, setShortlistLoading] = useState(false);
  const [shortlistMsg, setShortlistMsg] = useState('');

  // Video Reel & Gallery Lightbox Modals
  const [activeVideo, setActiveVideo] = useState(null);
  const [showGalleryLightbox, setShowGalleryLightbox] = useState(false);
  const [lightboxIndex, setLightboxIndex] = useState(0);
  const [imageErrors, setImageErrors] = useState({});

  useEffect(() => {
    let ignore = false;

    async function loadArtist() {
      setLoading(true);
      setError('');
      try {
        const data = await fetchArtistDetail(artistId);
        if (!ignore) {
          setArtist(data);
          setIsShortlisted(Boolean(data.is_favorited));
        }
      } catch (err) {
        if (!ignore) {
          setError(err.message || 'Could not load artist profile.');
        }
      } finally {
        if (!ignore) {
          setLoading(false);
        }
      }
    }

    if (artistId) {
      loadArtist();
    }

    return () => {
      ignore = true;
    };
  }, [artistId]);

  // Build the 5 Hero Gallery photos: featured photo first, followed by photo gallery items
  const heroPhotos = useMemo(() => {
    const list = [...DEFAULT_STAGE_PHOTOS];

    // Priority 1: explicitly selected featured item
    if (artist?.featured_item?.media_url) {
      list[0] = {
        url: artist.featured_item.media_url,
        title: artist.featured_item.title || artist.stage_name,
      };
    } else if (artist?.photos?.length) {
      list[0] = {
        url: artist.photos[0].media_url,
        title: artist.photos[0].title || artist.stage_name,
      };
    } else if (artist?.profile_image) {
      list[0] = {
        url: artist.profile_image,
        title: artist.stage_name,
      };
    }

    // Slots 1 to 4 from uploaded photos
    if (artist?.photos?.length) {
      const remainingUploaded = artist.photos.filter(
        (p) => p.media_url !== list[0]?.url
      );
      remainingUploaded.forEach((item, idx) => {
        if (idx + 1 < list.length && item.media_url) {
          list[idx + 1] = {
            url: item.media_url,
            title: item.title || `Stage photo ${idx + 1}`,
          };
        }
      });
    }

    return list;
  }, [artist]);

  // All photos for lightbox viewing
  const allLightboxPhotos = useMemo(() => {
    if (artist?.photos && artist.photos.length > 0) {
      const seen = new Set();
      const combined = [];
      if (artist.featured_item?.media_url) {
        seen.add(artist.featured_item.media_url);
        combined.push({
          url: artist.featured_item.media_url,
          title: artist.featured_item.title || artist.stage_name,
        });
      }
      artist.photos.forEach((p) => {
        if (p.media_url && !seen.has(p.media_url)) {
          seen.add(p.media_url);
          combined.push({
            url: p.media_url,
            title: p.title || 'Stage Photo',
          });
        }
      });
      if (combined.length > 0) return combined;
    }
    return heroPhotos;
  }, [artist, heroPhotos]);

  // Additional photos count for hero slot 4 overlay (+ 3 More Photos)
  const morePhotosCount = useMemo(() => {
    if (artist?.photos && artist.photos.length > 4) {
      return artist.photos.length - 4;
    }
    return 3; // matching reference showcase default
  }, [artist]);

  // Performance Reel items
  const reelItems = useMemo(() => {
    if (artist?.performance_reel && artist.performance_reel.length > 0) {
      return artist.performance_reel;
    }
    return DEFAULT_REEL_ITEMS;
  }, [artist]);

  // Photo Gallery section items (4 photos)
  const photoGalleryItems = useMemo(() => {
    if (artist?.photos && artist.photos.length >= 4) {
      return artist.photos.slice(0, 4);
    }
    if (artist?.photos && artist.photos.length > 0) {
      // pad with default photos up to 4
      const padded = [...artist.photos];
      for (let i = 1; i < DEFAULT_STAGE_PHOTOS.length && padded.length < 4; i++) {
        padded.push({
          id: `def-p-${i}`,
          media_url: DEFAULT_STAGE_PHOTOS[i].url,
          title: DEFAULT_STAGE_PHOTOS[i].title,
        });
      }
      return padded;
    }
    return DEFAULT_STAGE_PHOTOS.slice(1, 5).map((p, idx) => ({
      id: `def-p-${idx}`,
      media_url: p.url,
      title: p.title,
    }));
  }, [artist]);

  // Completed Shows
  const completedShows = useMemo(() => {
    if (artist?.completed_shows && artist.completed_shows.length > 0) {
      return artist.completed_shows;
    }
    return [
      {
        id: 1,
        event_name: 'Wedding Reception - Kannur',
        date_str: 'Dec 12, 2026',
      },
      {
        id: 2,
        event_name: 'Corporate Event - Mangalore',
        date_str: 'Dec 05, 2026',
      },
      {
        id: 3,
        event_name: 'College Fest - Kasaragod',
        date_str: 'Nov 20, 2026',
      },
    ];
  }, [artist]);

  // Reviews
  const reviewsList = useMemo(() => {
    if (artist?.reviews && artist.reviews.length > 0) {
      return artist.reviews;
    }
    return [
      {
        id: 101,
        customer_name: 'Anil Mathew',
        event_type: 'Corporate Event',
        date_str: 'Dec 05, 2026',
        rating: 5,
        comment: 'Excellent performance and great audience engagement!',
      },
      {
        id: 102,
        customer_name: 'Neha S',
        event_type: 'Wedding Reception',
        date_str: 'Dec 12, 2026',
        rating: 5,
        comment: 'Very professional and talented. Highly recommended!',
      },
    ];
  }, [artist]);

  function handleImageError(idx) {
    setImageErrors((prev) => ({ ...prev, [idx]: true }));
  }

  async function handleToggleShortlist() {
    if (!user) {
      const dest = `/login?redirect=${encodeURIComponent(`/artists/${artistId}`)}`;
      if (navigate) navigate(dest);
      else window.location.assign(dest);
      return;
    }
    if (isArtistAccount || isAdminAccount || isOwner) {
      return;
    }

    setShortlistLoading(true);
    setShortlistMsg('');
    try {
      const res = await toggleFavoriteArtist(artist.id);
      const nextFav = Boolean(res.is_favorite ?? res.is_favorited);
      setIsShortlisted(nextFav);
      setShortlistMsg(
        res.message ||
          (nextFav
            ? 'Saved to your favourites!'
            : 'Removed from your favourites.')
      );
      setTimeout(() => setShortlistMsg(''), 3500);
    } catch (err) {
      setShortlistMsg(err.message || 'Could not update favourites.');
      setTimeout(() => setShortlistMsg(''), 3500);
    } finally {
      setShortlistLoading(false);
    }
  }

  function openLightbox(index) {
    setLightboxIndex(index % allLightboxPhotos.length);
    setShowGalleryLightbox(true);
  }

  function handlePlayVideo(item) {
    let embedUrl = item.youtube_embed_url;
    if (!embedUrl && item.youtube_url) {
      const match = item.youtube_url.match(
        /(?:youtu\.be\/|youtube\.com\/(?:embed\/|v\/|watch\?v=|watch\?.+&v=))([\w-]{11})/
      );
      if (match) {
        embedUrl = `https://www.youtube.com/embed/${match[1]}?autoplay=1`;
      }
    }
    setActiveVideo({
      title: item.title,
      embedUrl,
      mediaUrl: item.media_url,
      itemType: item.item_type,
    });
  }

  const isOwner = user && artist && user.artist_profile && user.artist_profile.id === artist.id;
  const isArtistAccount = Boolean(
    user && (user.role === 'artist' || user.is_artist || user.artist_profile)
  );
  const isAdminAccount = Boolean(
    user && (user.role === 'admin' || user.is_staff || user.is_superuser)
  );
  const rawTravel = artist?.travel_availability_display || 'Across my state';
  const travelDisplay =
    (artist?.travel_availability === 'city' || rawTravel.toLowerCase() === 'within my city') && artist?.location
      ? `${rawTravel} (${artist.location})`
      : rawTravel;

  const serviceStates = Array.isArray(artist?.service_states) ? artist.service_states : [];
  const totalDistrictsCount = Array.isArray(artist?.service_districts)
    ? artist.service_districts.length
    : serviceStates.reduce((acc, st) => acc + (st.districts?.length || 0), 0);
  const coverageLabel = artist?.service_coverage_label || 'Coverage not specified';
  const coverageStatValue =
    totalDistrictsCount === 0
      ? 'Coverage not specified'
      : serviceStates.length > 1
        ? `${serviceStates.length} States`
        : coverageLabel;
  const coverageStatSupport =
    totalDistrictsCount > 0
      ? `${totalDistrictsCount} district${totalDistrictsCount === 1 ? '' : 's'} covered`
      : null;
  const coveredStateNames = serviceStates.map((st) => st.name).filter(Boolean).join(', ');

  return (
    <div className="artist-details-wrapper">
      <Navbar user={user} onLogout={onLogout} currentPath="/artists" navigate={navigate} />

      <main className="artist-details-content" ref={revealRoot}>
        {/* Top Breadcrumb Navigation */}
        <nav className="artist-breadcrumb-nav" aria-label="Breadcrumb">
          <button
            type="button"
            className="artist-breadcrumb-link"
            onClick={() => (navigate ? navigate('/artists') : window.location.assign('/artists'))}
          >
            <svg
              width="14"
              height="14"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <polyline points="15 18 9 12 15 6" />
            </svg>
            <span>Explore Artists</span>
          </button>
          <span className="artist-breadcrumb-sep">›</span>
          <span className="artist-breadcrumb-muted">
            {artist?.category_name || 'Singers & Vocalists'}
          </span>
          <span className="artist-breadcrumb-sep">›</span>
          <span className="artist-breadcrumb-current">
            {artist?.stage_name || 'Performer Profile'}
          </span>
        </nav>

        {error && (
          <div className="auth-alert-error" role="alert" style={{ marginBottom: 20 }}>
            {error}
          </div>
        )}

        {shortlistMsg && (
          <div
            className="auth-alert-status"
            role="status"
            style={{
              marginBottom: 20,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 12,
              flexWrap: 'wrap',
            }}
          >
            <span>{shortlistMsg}</span>
            {isShortlisted &&
              user &&
              !isOwner &&
              !isArtistAccount &&
              user.role !== 'admin' &&
              !user.is_staff && (
                <button
                  type="button"
                  className="fav-toast-link"
                  onClick={() => {
                    const target = '/customer-dashboard?tab=favorites';
                    if (navigate) navigate(target);
                    else window.location.assign(target);
                  }}
                >
                  View Favourites →
                </button>
              )}
          </div>
        )}

        {loading ? (
          <div style={{ padding: '80px 20px', textAlign: 'center', color: '#A0A0A0' }}>
            <div
              style={{
                width: '38px',
                height: '38px',
                borderRadius: '50%',
                border: '3px solid rgba(255, 87, 34, 0.2)',
                borderTopColor: '#FF5722',
                animation: 'spin 0.8s linear infinite',
                margin: '0 auto 16px',
              }}
            />
            <style>{`@keyframes spin { to { transform: rotate(360deg); } }`}</style>
            <p>Loading performing artist profile...</p>
          </div>
        ) : !artist ? (
          <div className="artists-empty-state" style={{ padding: '60px 20px', textAlign: 'center' }}>
            <h2 style={{ fontSize: '1.5rem', color: '#FFFFFF', marginBottom: 10 }}>Artist Not Found</h2>
            <p style={{ color: '#A0A0A0', marginBottom: 20 }}>
              The requested performer profile could not be found or is temporarily unavailable.
            </p>
            <button
              type="button"
              className="booking-btn-primary"
              style={{ maxWidth: 220, margin: '0 auto' }}
              onClick={() => (navigate ? navigate('/artists') : window.location.assign('/artists'))}
            >
              Browse All Artists
            </button>
          </div>
        ) : (
          <>
            {/* 1. Hero Gallery Collage (Top 5 Photos) */}
            <section className="artist-gallery-grid" aria-label="Artist photo showcase">
              {/* Left Large Slot: Featured / Main Performance Photo */}
              <div
                className="gallery-main-slot"
                onClick={() => openLightbox(0)}
                title="Click to view full image"
              >
                {!imageErrors[0] ? (
                  <img
                    src={heroPhotos[0].url}
                    alt={`${artist.stage_name} featured performance`}
                    className="gallery-img"
                    onError={() => handleImageError(0)}
                  />
                ) : (
                  <div className="gallery-placeholder-card">
                    <span className="gallery-placeholder-label">[Main performance photo]</span>
                  </div>
                )}
              </div>

              {/* Right 2x2 Subgrid */}
              <div className="gallery-subgrid">
                {/* Photo 1 (Top-Left) */}
                <div
                  className="gallery-sub-slot"
                  onClick={() => openLightbox(1)}
                  title="Click to view stage photo 1"
                >
                  {!imageErrors[1] ? (
                    <img
                      src={heroPhotos[1]?.url}
                      alt={`${artist.stage_name} photo 1`}
                      className="gallery-img"
                      onError={() => handleImageError(1)}
                    />
                  ) : (
                    <div className="gallery-placeholder-card">
                      <span className="gallery-placeholder-label">[Photo 1]</span>
                    </div>
                  )}
                </div>

                {/* Photo 2 (Top-Right) */}
                <div
                  className="gallery-sub-slot"
                  onClick={() => openLightbox(2)}
                  title="Click to view stage photo 2"
                >
                  {!imageErrors[2] ? (
                    <img
                      src={heroPhotos[2]?.url}
                      alt={`${artist.stage_name} photo 2`}
                      className="gallery-img"
                      onError={() => handleImageError(2)}
                    />
                  ) : (
                    <div className="gallery-placeholder-card">
                      <span className="gallery-placeholder-label">[Photo 2]</span>
                    </div>
                  )}
                </div>

                {/* Photo 3 (Bottom-Left) */}
                <div
                  className="gallery-sub-slot"
                  onClick={() => openLightbox(3)}
                  title="Click to view stage photo 3"
                >
                  {!imageErrors[3] ? (
                    <img
                      src={heroPhotos[3]?.url}
                      alt={`${artist.stage_name} photo 3`}
                      className="gallery-img"
                      onError={() => handleImageError(3)}
                    />
                  ) : (
                    <div className="gallery-placeholder-card">
                      <span className="gallery-placeholder-label">[Photo 3]</span>
                    </div>
                  )}
                </div>

                {/* Photo 4 (Bottom-Right with + N More Photos overlay) */}
                <div
                  className="gallery-sub-slot"
                  onClick={() => openLightbox(4)}
                  title="Click to view full photo gallery"
                >
                  {!imageErrors[4] ? (
                    <img
                      src={heroPhotos[4]?.url}
                      alt={`${artist.stage_name} photo 4`}
                      className="gallery-img"
                      onError={() => handleImageError(4)}
                    />
                  ) : (
                    <div className="gallery-placeholder-card">
                      <span className="gallery-placeholder-label">[Photo 4]</span>
                    </div>
                  )}
                  <div className="gallery-more-overlay">
                    <span>+ {morePhotosCount} More Photos</span>
                  </div>
                </div>
              </div>
            </section>

            {/* 2. Main Two-Column Layout */}
            <div className="artist-main-layout">
              {/* Left Column */}
              <div className="artist-col-left">
                {/* Badges Row */}
                <div className="artist-badges-row">
                  <span className="artist-category-badge">
                    {artist.category_name || 'Singers & Vocalists'}
                  </span>
                  {artist.is_verified && (
                    <span className="artist-verified-badge">
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
                        <polyline points="20 6 9 17 4 12" />
                      </svg>
                      <span>Verified Performer</span>
                    </span>
                  )}
                  <FavoriteHeartButton
                    artistId={artist.id}
                    artistName={artist.stage_name}
                    isFavorited={isShortlisted}
                    user={user}
                    navigate={navigate}
                    variant="inline"
                    showLabel={true}
                    className="artist-header-fav-btn"
                    onToggle={(_id, nextFav) => setIsShortlisted(nextFav)}
                    onFeedback={(msg) => {
                      setShortlistMsg(msg);
                      setTimeout(() => setShortlistMsg(''), 3500);
                    }}
                  />
                </div>

                {/* Artist Stage Name */}
                <h1 className="artist-name-title">{artist.stage_name}</h1>

                {/* Subtitle Line */}
                <div className="artist-meta-subtitle">
                  <span className="meta-icon-item">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                      <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z" />
                      <circle cx="12" cy="10" r="3" />
                    </svg>
                    <span>{artist.location || 'India'}</span>
                  </span>
                  <span className="meta-divider">•</span>
                  <span className="meta-icon-item artist-travel-meta">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#FF5722" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                      <path d="M17.8 19.2L16 11l3.5-3.5C21 6 21.5 4 21 3c-1-.5-3 0-4.5 1.5L13 8 4.8 6.2c-.5-.1-.9.1-1.1.5l-.3.5c-.2.5-.1 1 .3 1.3L9 12l-2 3H4l-1 1 3 2 2 3 1-1v-3l3-2 3.5 5.3c.3.4.8.5 1.3.3l.5-.2c.4-.3.6-.7.5-1.2z" />
                    </svg>
                    <span>Service Coverage: <strong>{coverageLabel}</strong></span>
                  </span>
                  <span className="meta-divider">•</span>
                  <span>{artist.languages || 'English & Hindi'}</span>
                  <span className="meta-divider">•</span>
                  <span className="artist-rating-snippet">
                    <span className="artist-star-icon">★</span>
                    <strong style={{ color: '#FFFFFF' }}>{artist.average_rating || '4.8'}</strong>
                    <span style={{ color: '#8E8E8E' }}>
                      ({artist.total_reviews || 24} reviews)
                    </span>
                  </span>
                </div>

                {/* 5 Key Stat Cards */}
                <section className="artist-stats-grid" aria-label="Key artist statistics">
                  <div className="artist-stat-card">
                    <span className="artist-stat-value">
                      {artist.years_of_experience || 3} yrs
                    </span>
                    <span className="artist-stat-label">Stage experience</span>
                  </div>

                  <div className="artist-stat-card">
                    <span className="artist-stat-value">
                      {artist.shows_completed || 60}
                    </span>
                    <span className="artist-stat-label">Shows completed</span>
                  </div>

                  <div className="artist-stat-card">
                    <span className="artist-stat-value highlight-travel-stat">
                      {coverageStatValue}
                    </span>
                    {coverageStatSupport && (
                      <span className="artist-stat-sublabel">{coverageStatSupport}</span>
                    )}
                    <span className="artist-stat-label">Service Coverage</span>
                  </div>

                  <div className="artist-stat-card">
                    <span className="artist-stat-value">
                      {artist.average_rating || '4.8'}
                    </span>
                    <span className="artist-stat-label">Average rating</span>
                  </div>

                  <div className="artist-stat-card">
                    <span className="artist-stat-value">
                      {artist.max_performing_hours} hr
                    </span>
                    <span className="artist-stat-label">Performing hours</span>
                  </div>
                </section>

                {/* Section: About the Performer */}
                <article className="artist-card-section" data-reveal>
                  <h2 className="artist-section-title">About the Performer</h2>
                  <p className="artist-bio-text">
                    {artist.bio ||
                      'A singer is a vocal artist who uses the voice as a musical instrument to produce melody, harmony, and rhythm, connecting with listeners through emotion and technique.'}
                  </p>

                  {artist.performance_types && artist.performance_types.length > 0 && (
                    <div className="artist-tags-row">
                      {artist.performance_types.map((type) => (
                        <span key={type} className="artist-tag-pill">
                          {type}
                        </span>
                      ))}
                    </div>
                  )}
                </article>

                {/* Section: Service Coverage */}
                <article className="artist-card-section artist-coverage-section" id="service-coverage" data-reveal>
                  <div className="artist-coverage-header">
                    <div className="artist-coverage-heading-wrap">
                      <div className="artist-coverage-title-row">
                        <h2 className="artist-section-title">Service Coverage</h2>
                        {totalDistrictsCount > 0 && (
                          <span className="artist-coverage-counter-badge">
                            {totalDistrictsCount} District{totalDistrictsCount === 1 ? '' : 's'} Covered
                          </span>
                        )}
                      </div>
                      <p className="artist-section-sub">
                        Specific districts where {artist.stage_name} accepts direct event bookings and live performances.
                      </p>
                    </div>
                  </div>

                  {/* Service Coverage Summary & Secondary Travel Preference */}
                  <div className="artist-coverage-distinction-banner">
                    <div className="coverage-distinction-col">
                      <span className="coverage-distinction-label">Service Coverage</span>
                      <span className="coverage-distinction-value">{coverageLabel}</span>
                      <span className="coverage-distinction-hint">
                        {totalDistrictsCount > 0
                          ? `Bookings are accepted in ${totalDistrictsCount} selected district${totalDistrictsCount === 1 ? '' : 's'} across ${serviceStates.length} state${serviceStates.length === 1 ? '' : 's'}.`
                          : 'No service districts specified.'}
                      </span>
                    </div>
                    <div className="coverage-distinction-divider" />
                    <div className="coverage-distinction-col coverage-distinction-col--secondary">
                      <span className="coverage-distinction-label">Travel Preference</span>
                      <span className="coverage-distinction-value coverage-distinction-value--secondary">{travelDisplay}</span>
                      <span className="coverage-distinction-hint">General artist preference only</span>
                    </div>
                  </div>

                  {/* Districts Grouped by State */}
                  {serviceStates && serviceStates.length > 0 ? (
                    <div className="artist-coverage-states-container">
                      {serviceStates.map((st) => {
                        const selectedCount = st.selected_count ?? st.districts?.length ?? 0;
                        const totalInState = st.total_districts_in_state ?? 0;
                        const stateCountLabel = st.is_all_districts
                          ? 'All districts'
                          : totalInState > 0
                            ? `${selectedCount} of ${totalInState} districts`
                            : `${selectedCount} district${selectedCount === 1 ? '' : 's'}`;

                        return (
                        <div key={st.id || st.name} className="artist-coverage-state-card">
                          <div className="artist-coverage-state-header">
                            <div className="artist-coverage-state-name-wrap">
                              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#FF5722" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                                <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z" />
                                <circle cx="12" cy="10" r="3" />
                              </svg>
                              <h3 className="artist-coverage-state-name">{st.name}</h3>
                              {st.is_union_territory && (
                                <span className="artist-coverage-ut-tag">UT</span>
                              )}
                            </div>
                            <span className={`artist-coverage-state-count${st.is_all_districts ? ' is-all-districts' : ''}`}>
                              {stateCountLabel}
                            </span>
                          </div>

                          <div className="artist-coverage-chips-list">
                            {(st.districts || []).map((district) => (
                              <span key={district.id || district.name} className="artist-district-chip">
                                <span className="district-chip-dot" aria-hidden="true" />
                                <span className="district-chip-name">{district.name}</span>
                              </span>
                            ))}
                          </div>
                        </div>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="artist-coverage-empty-box">
                      <div className="coverage-empty-icon-wrap" aria-hidden="true">
                        <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#888888" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                          <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z" />
                          <circle cx="12" cy="10" r="3" />
                        </svg>
                      </div>
                      <h3 className="coverage-empty-title">Coverage not specified</h3>
                      <p className="coverage-empty-message">
                        This performer has not selected any service districts yet.
                      </p>
                    </div>
                  )}
                </article>

                {/* Section: Performance Reel */}
                <article className="artist-card-section" data-reveal>
                  <h2 className="artist-section-title">Performance Reel</h2>
                  <p className="artist-section-sub">
                    Watch highlights from live shows and performances.
                  </p>

                  <div className="artist-reel-cards-grid">
                    {reelItems.map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        className="artist-reel-card"
                        onClick={() => handlePlayVideo(item)}
                        title={`Watch ${item.title}`}
                      >
                        <div className="artist-reel-thumb-box">
                          <img
                            src={
                              item.thumbnail_url ||
                              (item.item_type === 'photo' ? item.media_url : '') ||
                              DEFAULT_REEL_ITEMS[0].thumbnail_url
                            }
                            alt={item.title}
                            className="artist-reel-thumb-img"
                            onError={(e) => {
                              e.target.src = DEFAULT_REEL_ITEMS[0].thumbnail_url;
                            }}
                          />
                          <div className="artist-reel-play-circle">
                            <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor">
                              <polygon points="6 4 20 12 6 20" />
                            </svg>
                          </div>
                          {item.duration && (
                            <span className="artist-reel-duration-badge">
                              {item.duration}
                            </span>
                          )}
                        </div>
                        <div className="artist-reel-card-title">{item.title}</div>
                      </button>
                    ))}
                  </div>
                </article>

                {/* Section: Photo Gallery */}
                <article className="artist-card-section" data-reveal>
                  <h2 className="artist-section-title">Photo Gallery</h2>
                  <p className="artist-section-sub">
                    Moments from past performances and events.
                  </p>

                  <div className="artist-public-photos-grid">
                    {photoGalleryItems.map((photo, pIdx) => (
                      <div
                        key={photo.id || pIdx}
                        className="artist-public-photo-card"
                        onClick={() => openLightbox(pIdx)}
                        title={photo.title || 'Click to enlarge'}
                      >
                        <img
                          src={photo.media_url}
                          alt={photo.title || 'Performance Moment'}
                          className="artist-public-photo-img"
                        />
                      </div>
                    ))}
                  </div>
                </article>

                {/* Section: Completed Shows */}
                <article className="artist-card-section" data-reveal>
                  <h2 className="artist-section-title">Completed Shows</h2>
                  <p className="artist-section-sub">
                    A few recent events performed by {artist.stage_name}.
                  </p>

                  <div className="artist-clean-shows-list">
                    {completedShows.map((show) => (
                      <div key={show.id} className="artist-clean-show-row">
                        <span className="artist-clean-show-name">{show.event_name}</span>
                        <span className="artist-clean-show-date">{show.date_str}</span>
                      </div>
                    ))}
                  </div>
                </article>

                {/* Section: Reviews & Ratings */}
                <article className="artist-card-section" data-reveal>
                  <h2 className="artist-section-title">Reviews & Ratings</h2>
                  <p className="artist-section-sub">
                    What event organizers say about the performance.
                  </p>

                  <div className="artist-reviews-flex-grid">
                    {/* Left Score Box */}
                    <div className="artist-reviews-score-card">
                      <div className="artist-reviews-score-num">
                        {artist.average_rating || '4.8'}{' '}
                        <span className="artist-reviews-score-denom">/ 5</span>
                      </div>
                      <div className="artist-reviews-gold-stars">★★★★★</div>
                      <div className="artist-reviews-count-text">
                        {artist.total_reviews || 24} reviews
                      </div>
                    </div>

                    {/* Right Review Cards Column */}
                    <div className="artist-reviews-cards-column">
                      {reviewsList.map((rev) => (
                        <div key={rev.id} className="artist-review-card-rect">
                          <div className="artist-review-rect-header">
                            <span className="artist-review-rect-author">
                              {rev.customer_name}
                            </span>
                            <span className="artist-review-rect-stars">
                              {'★'.repeat(rev.rating || 5)}
                              {'☆'.repeat(Math.max(0, 5 - (rev.rating || 5)))}
                            </span>
                          </div>
                          <div className="artist-review-rect-sub">
                            {rev.event_type || 'Live Performance'} · {rev.date_str || rev.created_at}
                          </div>
                          <p className="artist-review-rect-comment">{rev.comment}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                </article>
              </div>

              {/* Right Column: Sticky Booking Panel */}
              <aside className="artist-col-right" aria-label="Book performer panel">
                <div className="artist-booking-widget">
                  <div className="booking-fee-label">Performance fee</div>
                  {artist.active_offer && artist.active_offer.status === 'active' ? (() => {
                    const offer = artist.active_offer;
                    const pct = Number(offer.discount_percentage);
                    const pctLabel = Number.isFinite(pct)
                      ? `${pct % 1 === 0 ? pct.toFixed(0) : pct}% OFF`
                      : '';
                    const originalFee = Number(offer.original_price || artist.starting_price || 0);
                    const discountedFee = Number(offer.discounted_price || artist.starting_price || 0);
                    const savedFee = Number(offer.discount_amount || 0);
                    return (
                      <div className="booking-fee-offer">
                        <div className="booking-fee-offer-meta">
                          <span className="booking-fee-original">
                            ₹{originalFee.toLocaleString('en-IN')}
                          </span>
                          {pctLabel && (
                            <span className="booking-fee-discount-badge">{pctLabel}</span>
                          )}
                        </div>
                        <div className="booking-fee-price">
                          ₹{discountedFee.toLocaleString('en-IN')}
                        </div>
                        {savedFee > 0 && (
                          <div className="booking-fee-savings">
                            You save ₹{savedFee.toLocaleString('en-IN')}
                          </div>
                        )}
                      </div>
                    );
                  })() : (
                    <div className="booking-fee-price">
                      ₹{Number(artist.starting_price || 5000).toLocaleString('en-IN')}
                    </div>
                  )}
                  <div className="booking-fee-note">
                    Final quote depends on duration and location.
                  </div>

                  <div className="booking-travel-highlight">
                    <div className="booking-travel-icon-wrap" aria-hidden="true">
                      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#FF5722" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                        <path d="M17.8 19.2L16 11l3.5-3.5C21 6 21.5 4 21 3c-1-.5-3 0-4.5 1.5L13 8 4.8 6.2c-.5-.1-.9.1-1.1.5l-.3.5c-.2.5-.1 1 .3 1.3L9 12l-2 3H4l-1 1 3 2 2 3 1-1v-3l3-2 3.5 5.3c.3.4.8.5 1.3.3l.5-.2c.4-.3.6-.7.5-1.2z" />
                      </svg>
                    </div>
                    <div className="booking-travel-content">
                      <span className="booking-travel-title">Service Coverage</span>
                      <span className="booking-travel-value">
                        {coverageLabel}
                      </span>
                      {totalDistrictsCount > 0 ? (
                        <>
                          <a href="#service-coverage" className="booking-coverage-link">
                            {serviceStates.length} state{serviceStates.length === 1 ? '' : 's'} · {totalDistrictsCount} district{totalDistrictsCount === 1 ? '' : 's'}
                            {coveredStateNames ? ` (${coveredStateNames})` : ''}
                          </a>
                          <span className="booking-coverage-subtext">
                            Bookings are accepted in the listed service districts.
                          </span>
                        </>
                      ) : (
                        <span className="booking-coverage-subtext">Coverage not specified</span>
                      )}
                    </div>
                  </div>

                  <div className="booking-travel-highlight">
                    <div className="booking-travel-icon-wrap" aria-hidden="true">
                      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#FF5722" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                        <circle cx="12" cy="12" r="10" />
                        <polyline points="12 6 12 12 16 14" />
                      </svg>
                    </div>
                    <div className="booking-travel-content">
                      <span className="booking-travel-title">Performing Hours</span>
                      <span className="booking-travel-value">
                        {artist.max_performing_hours
                          ? `Up to ${Number(artist.max_performing_hours)} ${Number(artist.max_performing_hours) === 1 ? 'hour' : 'hours'} max`
                          : 'Flexible duration'}
                      </span>
                      <span className="booking-coverage-subtext">
                        {artist.max_performing_hours
                          ? `Customers can book 30 mins up to ${Number(artist.max_performing_hours)} ${Number(artist.max_performing_hours) === 1 ? 'hour' : 'hours'}.`
                          : 'Duration options can be selected in the booking form.'}
                      </span>
                    </div>
                  </div>

                  {isOwner ? (
                    <button
                      type="button"
                      className="booking-btn-primary"
                      style={{ background: '#673AB7' }}
                      onClick={() =>
                        navigate ? navigate('/artist-dashboard') : window.location.assign('/artist-dashboard')
                      }
                    >
                      Manage My Artist Studio
                    </button>
                  ) : isArtistAccount ? (
                    <p className="booking-fee-note" role="status">
                      Artist accounts cannot book other artists. Only customer accounts can make bookings.
                    </p>
                  ) : (
                    <button
                      type="button"
                      className="booking-btn-primary"
                      onClick={() => {
                        if (!user) {
                          const dest = `/login?redirect=${encodeURIComponent(`/book-artist/${artist.id}`)}`;
                          if (navigate) navigate(dest);
                          else window.location.assign(dest);
                        } else {
                          if (navigate) navigate(`/book-artist/${artist.id}`);
                          else window.location.assign(`/book-artist/${artist.id}`);
                        }
                      }}
                    >
                      Book Now
                    </button>
                  )}

                  <div className="booking-checklist">
                    <div className="booking-check-item">
                      <span className="booking-check-icon">✓</span>
                      <span>Verified stage performer</span>
                    </div>
                    <div className="booking-check-item">
                      <span className="booking-check-icon">✓</span>
                      <span>No middleman markups</span>
                    </div>
                    <div className="booking-check-item">
                      <span className="booking-check-icon">✓</span>
                      <span>Direct artist communication</span>
                    </div>
                  </div>

                  {!isOwner && !isArtistAccount && !isAdminAccount && (
                    <button
                      type="button"
                      className={`booking-btn-shortlist ${isShortlisted ? 'is-shortlisted' : ''}`}
                      onClick={handleToggleShortlist}
                      disabled={shortlistLoading}
                      aria-pressed={isShortlisted}
                      title={
                        isShortlisted
                          ? 'Saved in your favourites — click to remove'
                          : 'Save this artist to your favourites'
                      }
                    >
                      <Heart
                        size={17}
                        fill={isShortlisted ? '#FF5722' : 'none'}
                        stroke={isShortlisted ? '#FF5722' : 'currentColor'}
                        strokeWidth={2.2}
                        aria-hidden="true"
                      />
                      <span>
                        {isShortlisted ? 'Saved to Favourites' : 'Save to Favourites'}
                      </span>
                    </button>
                  )}
                </div>
              </aside>
            </div>
          </>
        )}
      </main>

      {/* Video Reel Modal */}
      {activeVideo && (
        <div className="modal-overlay" onClick={() => setActiveVideo(null)}>
          <div className="video-modal-box" onClick={(e) => e.stopPropagation()}>
            <div className="video-modal-header">
              <h3 className="video-modal-title">
                {activeVideo.title} — {artist?.stage_name}
              </h3>
              <button
                type="button"
                className="modal-close-icon-btn"
                onClick={() => setActiveVideo(null)}
                aria-label="Close video player"
              >
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                  <line x1="18" y1="6" x2="6" y2="18" />
                  <line x1="6" y1="6" x2="18" y2="18" />
                </svg>
              </button>
            </div>
            <div className="video-modal-player-wrap">
              {activeVideo.embedUrl ? (
                <iframe
                  src={activeVideo.embedUrl}
                  title={activeVideo.title}
                  allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                  allowFullScreen
                />
              ) : activeVideo.mediaUrl ? (
                <video
                  src={activeVideo.mediaUrl}
                  controls
                  autoPlay
                  style={{ width: '100%', height: '100%', objectFit: 'contain' }}
                />
              ) : (
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100%', color: '#888' }}>
                  No video player available
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Photo Lightbox Modal */}
      {showGalleryLightbox && (
        <div className="modal-overlay" onClick={() => setShowGalleryLightbox(false)}>
          <div className="gallery-lightbox-box" onClick={(e) => e.stopPropagation()}>
            <div className="gallery-lightbox-header">
              <span style={{ color: '#F7F7F7', fontWeight: 600, fontSize: '1rem' }}>
                {allLightboxPhotos[lightboxIndex]?.title || 'Stage Photo'} ({lightboxIndex + 1} of {allLightboxPhotos.length})
              </span>
              <button
                type="button"
                className="modal-close-icon-btn"
                onClick={() => setShowGalleryLightbox(false)}
                aria-label="Close photo gallery"
              >
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                  <line x1="18" y1="6" x2="6" y2="18" />
                  <line x1="6" y1="6" x2="18" y2="18" />
                </svg>
              </button>
            </div>

            <div className="gallery-lightbox-view">
              <img
                src={allLightboxPhotos[lightboxIndex]?.url}
                alt={allLightboxPhotos[lightboxIndex]?.title}
              />
            </div>

            <div className="gallery-lightbox-nav">
              <button
                type="button"
                className="gallery-nav-btn"
                onClick={() =>
                  setLightboxIndex((prev) => (prev > 0 ? prev - 1 : allLightboxPhotos.length - 1))
                }
              >
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                  <polyline points="15 18 9 12 15 6" />
                </svg>
                Previous
              </button>
              <button
                type="button"
                className="gallery-nav-btn"
                onClick={() =>
                  setLightboxIndex((prev) => (prev < allLightboxPhotos.length - 1 ? prev + 1 : 0))
                }
              >
                Next
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                  <polyline points="9 18 15 12 9 6" />
                </svg>
              </button>
            </div>
          </div>
        </div>
      )}

      <Footer navigate={navigate} />
    </div>
  );
}

export default ArtistDetails;
