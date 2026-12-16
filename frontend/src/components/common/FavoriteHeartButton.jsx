import { useState } from 'react';
import { Heart, Loader2 } from 'lucide-react';
import { toggleFavoriteArtist } from '../../services/authService';
import './FavoriteHeartButton.css';

function FavoriteHeartButton({
  artistId,
  artistName = 'artist',
  isFavorited = false,
  user = null,
  navigate = null,
  onToggle = null,
  onFeedback = null,
  variant = 'overlay',
  className = '',
  showLabel = false,
}) {
  const [busy, setBusy] = useState(false);

  const isOwner = Boolean(
    user?.artist_profile?.id && Number(user.artist_profile.id) === Number(artistId)
  );
  const isArtistAccount = Boolean(
    user?.is_artist || user?.artist_profile || user?.role === 'artist'
  );
  const isAdminAccount = Boolean(
    user?.is_staff || user?.is_superuser || user?.role === 'admin'
  );
  if (!artistId || isOwner || isArtistAccount || isAdminAccount) {
    return null;
  }

  async function handleClick(e) {
    e.stopPropagation();
    e.preventDefault();
    if (busy) return;

    if (!user) {
      const currentTarget = window.location.pathname + window.location.search;
      const dest = `/login?redirect=${encodeURIComponent(currentTarget)}`;
      if (navigate) {
        navigate(dest);
      } else {
        window.location.assign(dest);
      }
      return;
    }

    setBusy(true);
    try {
      const res = await toggleFavoriteArtist(artistId);
      const nextFav = Boolean(res.is_favorite ?? res.is_favorited);
      if (onToggle) {
        onToggle(artistId, nextFav, res);
      }
      if (onFeedback) {
        onFeedback(
          res.message ||
            (nextFav
              ? `Saved ${artistName} to your favourites.`
              : `Removed ${artistName} from your favourites.`),
          false,
          nextFav
        );
      }
    } catch (err) {
      if (onFeedback) {
        onFeedback(err.message || 'Unable to update favourites.', true, isFavorited);
      }
    } finally {
      setBusy(false);
    }
  }

  function handleKeyDown(e) {
    if (e.key === 'Enter' || e.key === ' ') {
      e.stopPropagation();
    }
  }

  const labelText = isFavorited ? 'Saved' : 'Save';

  return (
    <button
      type="button"
      className={`fav-heart-btn fav-heart-btn--${variant} ${isFavorited ? 'is-favorited' : ''} ${className}`.trim()}
      onClick={handleClick}
      onKeyDown={handleKeyDown}
      disabled={busy}
      aria-pressed={Boolean(isFavorited)}
      aria-label={
        isFavorited
          ? `Remove ${artistName} from favourites`
          : `Save ${artistName} to favourites`
      }
      title={
        isFavorited
          ? 'Saved in your favourites — click to remove'
          : 'Save to your favourites'
      }
    >
      {busy ? (
        <Loader2 size={16} className="fav-heart-spinner" aria-hidden="true" />
      ) : (
        <Heart
          size={17}
          className="fav-heart-icon"
          fill={isFavorited ? '#FF5722' : 'none'}
          stroke={isFavorited ? '#FF5722' : 'currentColor'}
          strokeWidth={2.2}
          aria-hidden="true"
        />
      )}
      {showLabel && <span className="fav-heart-label">{labelText}</span>}
    </button>
  );
}

export default FavoriteHeartButton;
