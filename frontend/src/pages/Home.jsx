import { useState, useEffect, useRef } from 'react';
import gsap from 'gsap';
import Navbar from '../components/common/Navbar';
import Footer from '../components/common/Footer';
import FavoriteHeartButton from '../components/common/FavoriteHeartButton';
import HeroLocationAutocomplete from '../components/common/HeroLocationAutocomplete';
import useScrollReveal from '../hooks/useScrollReveal';
import '../css/Home.css';

// Default curated fallback artists to ensure flawless presentation matching layout
const DEFAULT_FEATURED_ARTISTS = [
  {
    id: 1,
    isFallback: true,
    stage_name: 'Aarav Sharma',
    category_name: 'Singers',
    location: 'Mumbai, Maharashtra',
    starting_price: '25,000',
    rating: '4.9',
    image: 'https://images.unsplash.com/photo-1516450360452-9312f5e86fc7?auto=format&fit=crop&w=700&q=80',
  },
  {
    id: 2,
    isFallback: true,
    stage_name: 'DJ Rhythmix',
    category_name: 'DJs',
    location: 'Bengaluru, Karnataka',
    starting_price: '35,000',
    rating: '4.8',
    image: 'https://images.unsplash.com/photo-1571266028243-3716f02d2d2e?auto=format&fit=crop&w=700&q=80',
  },
  {
    id: 3,
    isFallback: true,
    stage_name: 'Elena & The Strings',
    category_name: 'Orchestras',
    location: 'New Delhi, Delhi',
    starting_price: '45,000',
    rating: '4.9',
    image: 'https://images.unsplash.com/photo-1465847899084-d164df4dedc6?auto=format&fit=crop&w=700&q=80',
  },
  {
    id: 4,
    isFallback: true,
    stage_name: 'The Acoustic Collective',
    category_name: 'Bands',
    location: 'Goa, India',
    starting_price: '40,000',
    rating: '4.8',
    image: 'https://images.unsplash.com/photo-1511671782779-c97d3d27a1d4?auto=format&fit=crop&w=700&q=80',
  },
];

const CATEGORIES = [
  {
    id: 'singers',
    title: 'Singers',
    targetCategory: 'Singers & Vocalists',
    icon: (
      <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
        <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
        <line x1="12" x2="12" y1="19" y2="22" />
      </svg>
    ),
  },
  {
    id: 'djs',
    title: 'DJs',
    targetCategory: 'Live DJs & Producers',
    icon: (
      <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M3 18v-6a9 9 0 0 1 18 0v6" />
        <path d="M21 19a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3zM3 19a2 2 0 0 0 2 2h1a2 2 0 0 0 2-2v-3a2 2 0 0 0-2-2H3z" />
      </svg>
    ),
  },
  {
    id: 'dance-groups',
    title: 'Dance Groups',
    targetCategory: 'Dance Groups',
    icon: (
      <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <circle cx="12" cy="5" r="2" />
        <path d="m9 20 3-6 3 6" />
        <path d="m6 8 6 2 6-2" />
        <path d="M12 10v4" />
      </svg>
    ),
  },
  {
    id: 'bands',
    title: 'Bands',
    targetCategory: 'Live Bands & Ensembles',
    icon: (
      <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M9 18V5l12-2v13" />
        <circle cx="6" cy="18" r="3" />
        <circle cx="18" cy="16" r="3" />
      </svg>
    ),
  },
  {
    id: 'orchestras',
    title: 'Orchestras',
    targetCategory: 'Orchestra & Instrumental',
    icon: (
      <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M11 2a2 2 0 0 0-2 2v5H6a2 2 0 0 0-2 2v7a4 4 0 0 0 4 4h8a4 4 0 0 0 4-4v-7a2 2 0 0 0-2-2h-3V4a2 2 0 0 0-2-2Z" />
        <line x1="12" x2="12" y1="9" y2="17" />
      </svg>
    ),
  },
  {
    id: 'anchors',
    title: 'Anchors',
    targetCategory: 'Anchors & Emcees',
    icon: (
      <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M12 2a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
        <path d="M19 10v1a7 7 0 0 1-14 0v-1" />
        <line x1="12" x2="12" y1="18" y2="22" />
        <line x1="8" x2="16" y1="22" y2="22" />
      </svg>
    ),
  },
  {
    id: 'musicians',
    title: 'Musicians',
    targetCategory: 'Orchestra & Instrumental',
    icon: (
      <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M9 18V5l12-2v13" />
        <circle cx="6" cy="18" r="3" />
        <circle cx="18" cy="16" r="3" />
      </svg>
    ),
  },
];

const HERO_SLIDES = [
  {
    src: '/images/hero-stage.jpg',
    alt: 'Live band and vocalist performing on stage',
    caption: 'Live Bands & Vocalists',
  },
  {
    src: '/images/hero-dj.jpg',
    alt: 'Live DJ performing at an evening celebration',
    caption: 'Live DJs & Producers',
  },
  {
    src: '/images/hero-dance.jpg',
    alt: 'Contemporary dance group performing on stage',
    caption: 'Dance Troupes & Choreographers',
  },
  {
    src: '/images/hero-orchestra.jpg',
    alt: 'Classical violinist and acoustic ensemble performing at an evening gala',
    caption: 'Acoustic & Classical Ensembles',
  },
];

function Home({ user, onLogout, navigate }) {
  const revealRoot = useRef(null);
  useScrollReveal(revealRoot);
  // Hero carousel state & GSAP refs
  const [activeSlide, setActiveSlide] = useState(0);
  const [carouselPaused, setCarouselPaused] = useState(false);
  const [eqActive, setEqActive] = useState(false);
  const captionClicksRef = useRef(0);
  const slideRefs = useRef([]);
  const captionRef = useRef(null);
  const prevSlideRef = useRef(0);
  const directionRef = useRef(1);

  function goToSlide(nextIndex, dir = 1) {
    directionRef.current = dir;
    setActiveSlide(nextIndex);
  }

  useEffect(() => {
    if (carouselPaused) return undefined;
    const timer = setInterval(() => {
      directionRef.current = 1;
      setActiveSlide((prev) => (prev + 1) % HERO_SLIDES.length);
    }, 4500);
    return () => clearInterval(timer);
  }, [carouselPaused]);

  useEffect(() => {
    const slides = slideRefs.current;
    const incoming = slides[activeSlide];
    const prevIdx = prevSlideRef.current;
    const outgoing = prevIdx !== activeSlide ? slides[prevIdx] : null;
    const dir = directionRef.current;
    const reducedMotion =
      typeof window !== 'undefined' &&
      window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    const ctx = gsap.context(() => {
      if (!incoming) return;

      const incomingImg = incoming.querySelector('img');

      if (!outgoing) {
        // Initial mount: show active slide cleanly and hide others
        slides.forEach((el, idx) => {
          if (!el) return;
          gsap.set(el, {
            opacity: idx === activeSlide ? 1 : 0,
            xPercent: 0,
            scale: 1,
            zIndex: idx === activeSlide ? 2 : 0,
            pointerEvents: idx === activeSlide ? 'auto' : 'none',
          });
        });
        if (incomingImg && !reducedMotion) {
          gsap.fromTo(
            incomingImg,
            { scale: 1 },
            { scale: 1.05, duration: 4.5, ease: 'none', overwrite: 'auto' }
          );
        }
        return;
      }

      gsap.killTweensOf([incoming, outgoing, incomingImg, captionRef.current]);

      if (reducedMotion) {
        gsap.set(outgoing, { zIndex: 1, pointerEvents: 'none' });
        gsap.set(incoming, { zIndex: 2, xPercent: 0, scale: 1, pointerEvents: 'auto' });
        gsap.to(outgoing, { opacity: 0, duration: 0.25, ease: 'power1.out' });
        gsap.fromTo(incoming, { opacity: 0 }, { opacity: 1, duration: 0.25, ease: 'power1.out' });
      } else {
        gsap.set(outgoing, { zIndex: 1, opacity: 1, scale: 1, pointerEvents: 'none' });
        gsap.set(incoming, { zIndex: 2, opacity: 1, scale: 1, pointerEvents: 'auto' });

        gsap.fromTo(
          outgoing,
          { xPercent: 0 },
          {
            xPercent: -100 * dir,
            duration: 0.75,
            ease: 'power3.inOut',
          }
        );

        gsap.fromTo(
          incoming,
          { xPercent: 100 * dir },
          {
            xPercent: 0,
            duration: 0.75,
            ease: 'power3.inOut',
          }
        );

        if (incomingImg) {
          gsap.fromTo(
            incomingImg,
            { scale: 1 },
            { scale: 1.04, duration: 4.5, ease: 'none', overwrite: 'auto' }
          );
        }

        if (captionRef.current) {
          gsap.fromTo(
            captionRef.current,
            { y: 8, opacity: 0 },
            { y: 0, opacity: 1, duration: 0.45, delay: 0.15, ease: 'power2.out' }
          );
        }
      }
    });

    prevSlideRef.current = activeSlide;
    return () => ctx.revert();
  }, [activeSlide]);
  // Search form fields
  const [eventType, setEventType] = useState('');
  const [city, setCity] = useState('');
  const [selectedLocation, setSelectedLocation] = useState(null);
  const [date, setDate] = useState('');
  const [todayIso] = useState(() => new Date().toISOString().split('T')[0]);

  // Featured artists from backend or fallback
  const [featuredArtists, setFeaturedArtists] = useState(DEFAULT_FEATURED_ARTISTS);
  const [upcomingPerformances, setUpcomingPerformances] = useState([]);
  const [upcomingLoading, setUpcomingLoading] = useState(true);
  const [favToast, setFavToast] = useState(null);
  const favToastTimerRef = useRef(null);

  // Check if current user is logged in strictly as a customer (not already registered as performing artist)
  const isCustomerOnly = Boolean(
    user &&
    !user.is_artist &&
    !user.artist_profile &&
    user.role !== 'artist' &&
    user.role !== 'admin'
  );

  useEffect(() => {
    let ignore = false;
    async function loadFeatured() {
      try {
        const res = await fetch('/api/auth/artists/?sort=experience', { credentials: 'include' });
        if (res.ok) {
          const data = await res.json();
          if (data.artists && data.artists.length > 0 && !ignore) {
            // Map backend artists, merge with fallback if fewer than 4
            const mapped = data.artists.slice(0, 4).map((a, idx) => ({
              id: a.id,
              isFallback: false,
              is_favorited: Boolean(a.is_favorited),
              stage_name: a.stage_name,
              category_name: a.category_name || 'Performer',
              location: a.location || 'India',
              starting_price: Number(a.starting_price || 25000).toLocaleString('en-IN'),
              active_offer: a.active_offer && a.active_offer.status === 'active' ? a.active_offer : null,
              rating: a.avg_rating ? Number(a.avg_rating).toFixed(1) : '4.9',
              image:
                a.featured_image ||
                a.profile_image ||
                DEFAULT_FEATURED_ARTISTS[idx % DEFAULT_FEATURED_ARTISTS.length].image,
            }));

            if (mapped.length < 4) {
              const padded = [...mapped, ...DEFAULT_FEATURED_ARTISTS.slice(mapped.length, 4)];
              setFeaturedArtists(padded);
            } else {
              setFeaturedArtists(mapped);
            }
          }
        }
      } catch (err) {
        console.warn('Could not load live featured artists, using curated set:', err);
      }
    }

    async function loadUpcoming() {
      try {
        const res = await fetch('/api/auth/upcoming-performances/', { credentials: 'include' });
        if (res.ok) {
          const data = await res.json();
          if (!ignore && Array.isArray(data.upcoming_performances)) {
            setUpcomingPerformances(data.upcoming_performances.slice(0, 3));
          }
        }
      } catch (err) {
        console.warn('Could not load upcoming booked performances:', err);
      } finally {
        if (!ignore) setUpcomingLoading(false);
      }
    }

    loadFeatured();
    loadUpcoming();
    return () => {
      ignore = true;
    };
  }, [user?.id]);

  function handleSearchSubmit(e) {
    if (e && e.preventDefault) e.preventDefault();
    const searchParams = new URLSearchParams();
    if (eventType && eventType !== 'all') {
      searchParams.set('category', eventType);
    }
    if (selectedLocation) {
      if (selectedLocation.state_id) {
        searchParams.set('state_id', String(selectedLocation.state_id));
      }
      if (selectedLocation.district_id) {
        searchParams.set('district_id', String(selectedLocation.district_id));
      }
    } else if (city.trim()) {
      searchParams.set('location', city.trim());
    }
    if (date) {
      searchParams.set('event_date', date);
    }

    const url = `/artists${searchParams.toString() ? `?${searchParams.toString()}` : ''}`;
    if (navigate) {
      navigate(url);
    } else {
      window.location.assign(url);
    }
  }

  function handleCategoryClick(cat) {
    const categoryTarget = typeof cat === 'string' ? cat : (cat.targetCategory || cat.title);
    const url = `/artists?category=${encodeURIComponent(categoryTarget)}`;
    if (navigate) {
      navigate(url);
    } else {
      window.location.assign(url);
    }
  }

  function handleArtistClick(artistId) {
    const url = `/artists/${artistId}`;
    if (navigate) {
      navigate(url);
    } else {
      window.location.assign(url);
    }
  }

  function handleFavoriteToggle(artistId, nextFav) {
    setFeaturedArtists((prev) =>
      prev.map((item) =>
        !item.isFallback && item.id === artistId
          ? { ...item, is_favorited: nextFav }
          : item
      )
    );
  }

  function handleFavoriteFeedback(message, isError = false, isFav = false) {
    if (favToastTimerRef.current) {
      clearTimeout(favToastTimerRef.current);
    }
    setFavToast({ message, isError, isFav });
    favToastTimerRef.current = setTimeout(() => {
      setFavToast(null);
    }, 3500);
  }

  return (
    <div className="home-layout-container">
      {/* 1. Header / Navbar */}
      <Navbar user={user} onLogout={onLogout} currentPath="/" navigate={navigate} />

      <main className="home-layout-main" ref={revealRoot}>
        {/* =================================================================
            PAGE 1: HERO SECTION
            ================================================================= */}
        <section className="layout-hero-section" id="home" data-reveal>
          <div className="layout-hero-container">
            {/* Left Content Column */}
            <div className="layout-hero-left">
              {/* Subtle top tags */}
              <div className="hero-eyebrow-tags">
                Weddings · Festivals · Corporate · Private
              </div>

              {/* Main Headline */}
              <h1 className="hero-main-heading">
                Find the Perfect<br />
                Artist for Your<br />
                Event.
              </h1>

              {/* Lead Paragraph */}
              <p className="hero-lead-text">
                TalentHire connects you with singers, DJs, dance groups, bands and more. Compare profiles, preview performances and send a booking request in minutes.
              </p>

              {/* Search Widget Box */}
              <form className="hero-search-bar" onSubmit={handleSearchSubmit}>
                <div className="hero-search-field">
                  <label htmlFor="search-event-type">Event type</label>
                  <select
                    id="search-event-type"
                    value={eventType}
                    onChange={(e) => setEventType(e.target.value)}
                  >
                    <option value="">Select type</option>
                    <option value="Wedding">Weddings</option>
                    <option value="Festival">Festivals</option>
                    <option value="Corporate">Corporate</option>
                    <option value="Private">Private Party</option>
                    <option value="Concert">Concert / Gig</option>
                  </select>
                </div>

                <div className="hero-search-divider" />

                <div className="hero-search-field hero-search-location-field">
                  <label htmlFor="search-city">City / District</label>
                  <HeroLocationAutocomplete
                    inputId="search-city"
                    placeholder="Search city or district"
                    value={city}
                    selectedLocation={selectedLocation}
                    onInputChange={(val) => {
                      setCity(val);
                      setSelectedLocation(null);
                    }}
                    onSelectLocation={(loc) => {
                      setSelectedLocation(loc);
                      setCity(loc.label);
                    }}
                  />
                </div>

                <div className="hero-search-divider" />

                {/* <div className="hero-search-field">
                  <label htmlFor="search-date">Date</label>
                  <input
                    id="search-date"
                    type="date"
                    min={todayIso}
                    value={date}
                    onChange={(e) => setDate(e.target.value)}
                  />
                </div> */}

                <button type="submit" className="hero-search-btn">
                  Search
                </button>
              </form>

              {/* Hero Action Buttons Below Search */}
              <div className="hero-sub-actions">
                <button
                  type="button"
                  className="btn-explore-artists"
                  onClick={() => (navigate ? navigate('/artists') : window.location.assign('/artists'))}
                >
                  Explore Artists
                </button>

                {/* <button
                  type="button"
                  className="btn-join-artist-link"
                  onClick={() => {
                    const target = user
                      ? (user.is_artist || user.role === 'artist' ? '/artist-dashboard' : '/customer-dashboard?tab=artist-register')
                      : '/register?role=artist';
                    if (navigate) {
                      navigate(target);
                    } else {
                      window.location.assign(target);
                    }
                  }}
                >
                  Join as an Artist
                </button> */}
              </div>
            </div>

            {/* Right Hero Image Carousel */}
            <div className="layout-hero-right">
              <div
                className={`hero-image-card hero-carousel${eqActive ? ' hero-carousel--eq' : ''}`}
                onMouseEnter={() => setCarouselPaused(true)}
                onMouseLeave={() => setCarouselPaused(false)}
                role="region"
                aria-roledescription="carousel"
                aria-label="Featured artist performance showcase"
              >
                {HERO_SLIDES.map((slide, idx) => (
                  <div
                    key={slide.src}
                    ref={(el) => {
                      slideRefs.current[idx] = el;
                    }}
                    className={`hero-carousel-slide${idx === activeSlide ? ' active' : ''}`}
                    aria-hidden={idx !== activeSlide}
                  >
                    <img
                      src={slide.src}
                      alt={slide.alt}
                      className="hero-image-img"
                    />
                  </div>
                ))}

                <div className="hero-carousel-scrim" aria-hidden="true" />

                <button
                  type="button"
                  className="hero-carousel-arrow prev"
                  aria-label="Previous slide"
                  onClick={() =>
                    goToSlide((activeSlide - 1 + HERO_SLIDES.length) % HERO_SLIDES.length, -1)
                  }
                >
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="m15 18-6-6 6-6" />
                  </svg>
                </button>

                <button
                  type="button"
                  className="hero-carousel-arrow next"
                  aria-label="Next slide"
                  onClick={() => goToSlide((activeSlide + 1) % HERO_SLIDES.length, 1)}
                >
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="m9 18 6-6-6-6" />
                  </svg>
                </button>

                <div className="hero-carousel-footer">
                  <span
                    ref={captionRef}
                    className="hero-carousel-caption"
                    onClick={() => {
                      captionClicksRef.current += 1;
                      if (captionClicksRef.current >= 3) {
                        captionClicksRef.current = 0;
                        setEqActive((prev) => !prev);
                      }
                    }}
                  >
                    {HERO_SLIDES[activeSlide].caption}
                  </span>
                  <div className="hero-carousel-dots" role="tablist" aria-label="Choose slide">
                    {HERO_SLIDES.map((slide, idx) => (
                      <button
                        key={slide.src}
                        type="button"
                        role="tab"
                        aria-selected={idx === activeSlide}
                        aria-label={`Show slide ${idx + 1}: ${slide.caption}`}
                        className={`hero-carousel-dot${idx === activeSlide ? ' active' : ''}`}
                        onClick={() => goToSlide(idx, idx >= activeSlide ? 1 : -1)}
                      />
                    ))}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* =================================================================
            PAGE 1: ARTIST CATEGORIES
            ================================================================= */}
        <section className="layout-section categories-section" id="categories" data-reveal>
          <div className="section-title-wrap">
            <h2 className="section-main-heading">Artist Categories</h2>
            <p className="section-sub-heading">Browse by the kind of performance your event needs.</p>
          </div>

          <div className="categories-tiles-grid" data-reveal-group>
            {CATEGORIES.map((cat) => (
              <div
                key={cat.id}
                className="category-tile-card"
                data-reveal
                onClick={() => handleCategoryClick(cat)}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => e.key === 'Enter' && handleCategoryClick(cat)}
              >
                <div className="category-tile-icon-box">
                  {cat.icon}
                </div>
                <span className="category-tile-name">{cat.title}</span>
              </div>
            ))}
          </div>
        </section>

        {/* =================================================================
            PAGE 1 & 2: FEATURED ARTISTS
            ================================================================= */}
        <section className="layout-section featured-artists-section" id="featured-artists" data-reveal>
          <div className="section-title-row">
            <div className="section-title-wrap">
              <h2 className="section-main-heading">Featured Artists</h2>
              <p className="section-sub-heading">Hand-picked performers, verified by our team.</p>
            </div>
            <button
              type="button"
              className="section-view-all-link"
              onClick={() => (navigate ? navigate('/artists') : window.location.assign('/artists'))}
            >
              View all
            </button>
          </div>

          <div className="featured-artists-grid" data-reveal-group>
            {featuredArtists.map((artist) => (
              <article key={artist.id} className="featured-artist-card" data-reveal>
                {/* Photo container */}
                <div
                  className="featured-artist-photo-box"
                  onClick={() => handleArtistClick(artist.id)}
                  role="button"
                  tabIndex={0}
                >
                  {artist.image ? (
                    <img src={artist.image} alt={artist.stage_name} className="featured-artist-photo" />
                  ) : (
                    <div className="featured-artist-placeholder-photo">
                      <span>[Artist photo]</span>
                    </div>
                  )}
                  {!artist.isFallback && (
                    <FavoriteHeartButton
                      artistId={artist.id}
                      artistName={artist.stage_name}
                      isFavorited={Boolean(artist.is_favorited)}
                      user={user}
                      navigate={navigate}
                      onToggle={handleFavoriteToggle}
                      onFeedback={handleFavoriteFeedback}
                    />
                  )}
                </div>

                {/* Card Information */}
                <div className="featured-artist-info">
                  <h3 className="featured-artist-name" onClick={() => handleArtistClick(artist.id)}>
                    {artist.stage_name}
                  </h3>
                  <p className="featured-artist-category">{artist.category_name}</p>
                  <p className="featured-artist-location">{artist.location}</p>

                  <div className="featured-artist-meta-row">
                    {artist.active_offer ? (
                      <span className="featured-artist-price" style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                        <span style={{ textDecoration: 'line-through', color: '#9E9E9E', fontSize: '0.82rem', fontWeight: 500 }}>
                          ₹{Number(artist.active_offer.original_price).toLocaleString('en-IN')}
                        </span>
                        <span style={{ color: '#FF5722', fontWeight: 700 }}>
                          ₹{Number(artist.active_offer.discounted_price).toLocaleString('en-IN')}
                        </span>
                        <span style={{ fontSize: '0.68rem', fontWeight: 700, color: '#FF5722', backgroundColor: 'rgba(255, 87, 34, 0.14)', border: '1px solid rgba(255, 87, 34, 0.35)', borderRadius: '4px', padding: '1px 5px' }}>
                          {Number(artist.active_offer.discount_percentage) % 1 === 0
                            ? Number(artist.active_offer.discount_percentage).toFixed(0)
                            : artist.active_offer.discount_percentage}% OFF
                        </span>
                      </span>
                    ) : (
                      <span className="featured-artist-price">From ₹{artist.starting_price}</span>
                    )}
                    <span className="featured-artist-rating">
                      <span className="rating-star">★</span> {artist.rating}
                    </span>
                  </div>

                  <button
                    type="button"
                    className="btn-view-profile-purple"
                    onClick={() => handleArtistClick(artist.id)}
                  >
                    View Profile
                  </button>
                </div>
              </article>
            ))}
          </div>
        </section>

        {/* =================================================================
            PAGE 2: HOW IT WORKS
            ================================================================= */}
        <section className="layout-section how-it-works-section" id="how-it-works" data-reveal>
          <div className="section-title-wrap">
            <h2 className="section-main-heading">How It Works</h2>
            <p className="section-sub-heading">Four simple steps from search to stage.</p>
          </div>

          <div className="how-it-works-grid" data-reveal-group>
            <div className="step-card" data-reveal>
              <div className="step-number-badge">1</div>
              <h3 className="step-title">Explore Artists</h3>
              <p className="step-desc">Browse by category, city and budget.</p>
            </div>

            <div className="step-card" data-reveal>
              <div className="step-number-badge">2</div>
              <h3 className="step-title">Choose Your Favourite</h3>
              <p className="step-desc">Watch previews and compare profiles.</p>
            </div>

            <div className="step-card" data-reveal>
              <div className="step-number-badge">3</div>
              <h3 className="step-title">Send a Booking Request</h3>
              <p className="step-desc">Share your date, venue and requirements.</p>
            </div>

            <div className="step-card" data-reveal>
              <div className="step-number-badge">4</div>
              <h3 className="step-title">Confirm and Enjoy</h3>
              <p className="step-desc">Lock in the booking and enjoy the show.</p>
            </div>
          </div>
        </section>

        {/* =================================================================
            PAGE 2: POPULAR ARTISTS & UPCOMING PERFORMANCES
            ================================================================= */}
        <section className="layout-section upcoming-performances-section" data-reveal>
          <div className="section-title-wrap">
            <h2 className="section-main-heading">Popular Artists & Upcoming Performances</h2>
            <p className="section-sub-heading">Most booked this month, and shows you can catch live.</p>
          </div>

          {upcomingLoading ? (
            <div className="upcoming-performances-empty">
              Loading upcoming booked performances...
            </div>
          ) : upcomingPerformances.length === 0 ? (
            <div className="upcoming-performances-empty">
              No upcoming booked performances scheduled yet.
            </div>
          ) : (
            <div className="upcoming-performances-grid" data-reveal-group>
              {upcomingPerformances.map((show) => (
                <article
                  key={show.id}
                  className="upcoming-performance-card"
                  data-reveal
                  onClick={() => handleArtistClick(show.artist.id)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      handleArtistClick(show.artist.id);
                    }
                  }}
                >
                  <div className="upcoming-performance-image-box">
                    {show.artist.image ? (
                      <img
                        src={show.artist.image}
                        alt={show.artist.stage_name}
                        className="upcoming-performance-image"
                      />
                    ) : (
                      <div className="upcoming-performance-fallback">
                        <span className="upcoming-performance-initial">
                          {(show.artist.stage_name || 'A').charAt(0).toUpperCase()}
                        </span>
                      </div>
                    )}
                  </div>
                  <div className="upcoming-performance-info">
                    <h3 className="upcoming-performance-title">{show.event_type}</h3>
                    <p className="upcoming-performance-datetime">
                      {show.date_display} · {show.time_display}
                    </p>
                    <p className="upcoming-performance-venue">{show.location}</p>
                    <div className="upcoming-performance-artist">
                      <span className="upcoming-artist-name">{show.artist.stage_name}</span>
                      {show.artist.category_name && (
                        <span className="upcoming-artist-category">
                          {' '}· {show.artist.category_name}
                        </span>
                      )}
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        {/* =================================================================
            ABOUT TALENTHIRE / WHY CHOOSE US
            ================================================================= */}
        <section className="layout-section why-choose-section" id="about" data-reveal>
          <div className="section-title-wrap">
            <h2 className="section-main-heading">Why Choose TalentHire?</h2>
            <p className="section-sub-heading">Connecting you directly with verified performers across India.</p>
          </div>

          <div className="why-choose-grid" data-reveal-group>
            <div className="why-choose-card" data-reveal>
              <div className="why-choose-icon-circle">✓</div>
              <h3 className="why-choose-title">Verified Artists</h3>
              <p className="why-choose-desc">Every profile is reviewed and verified to guarantee professional performance standards.</p>
            </div>

            <div className="why-choose-card" data-reveal>
              <div className="why-choose-icon-circle">₹</div>
              <h3 className="why-choose-title">Transparent Pricing</h3>
              <p className="why-choose-desc">Clear rates and transparent platform commission model with no hidden surcharges.</p>
            </div>

            <div className="why-choose-card" data-reveal>
              <div className="why-choose-icon-circle">🔒</div>
              <h3 className="why-choose-title">Secure Payments</h3>
              <p className="why-choose-desc">Safe escrow booking reservation with Razorpay and authoritative refund protection.</p>
            </div>

            <div className="why-choose-card" data-reveal>
              <div className="why-choose-icon-circle">📍</div>
              <h3 className="why-choose-title">Map & Location Ready</h3>
              <p className="why-choose-desc">Pinpoint venue locations across India with interactive maps and directions.</p>
            </div>
          </div>
        </section>

        {/* =================================================================
            ARE YOU A PERFORMING ARTIST? (CTA BANNER)
            Shown only for logged-in customers (not registered performing artists)
            ================================================================= */}
        {/* {isCustomerOnly && (
          <section className="layout-section artist-cta-banner-section" data-reveal>
            <div className="artist-purple-banner">
              <div className="artist-purple-banner-content">
                <h2 className="artist-purple-banner-title">Are you a performing artist?</h2>
                <p className="artist-purple-banner-subtitle">
                  Create your profile, get discovered and manage bookings in one place.
                </p>
              </div>
              <div className="artist-purple-banner-action">
                <button
                  type="button"
                  className="btn-banner-register-orange"
                  onClick={() => {
                    const target = '/customer-dashboard?tab=artist-register';
                    if (navigate) {
                      navigate(target);
                    } else {
                      window.location.assign(target);
                    }
                  }}
                >
                  Register as an Artist
                </button>
              </div>
            </div>
          </section>
        )} */}
      </main>

      {favToast && (
        <aside
          className={`fav-toast-banner ${favToast.isError ? 'is-error' : ''}`}
          role="status"
          aria-live="polite"
        >
          <span>{favToast.message}</span>
          {!favToast.isError && favToast.isFav && isCustomerOnly && (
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
        </aside>
      )}

      {/* 11. Footer (Page 3) */}
      <Footer navigate={navigate} />
    </div>
  );
}

export default Home;
