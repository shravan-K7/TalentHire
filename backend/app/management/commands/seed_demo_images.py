import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction

from app.models import (
    ArtistProfile,
    CollaborationTeam,
    CollaborationTeamPortfolio,
    Portfolio,
)
from app.services.image_utils import convert_to_webp_content_file


MANIFEST_PATH = Path(__file__).resolve().parent / "demo_images_manifest.json"


def _download_webp(item: dict, filename_stem: str, max_size: tuple[int, int], timeout: int = 20) -> tuple[ContentFile, int, int]:
    """Download an image (preferring thumbnail size) with 429 backoff and convert to optimized WebP."""
    targets = [u for u in (item.get("thumb"), item.get("url")) if u]
    last_err = None
    for target in targets:
        for attempt in range(3):
            try:
                req = urllib.request.Request(
                    target,
                    method="GET",
                    headers={"User-Agent": "TalentHireDemoSeeder/1.0 (https://talenthire.in; support@talenthire.in)"},
                )
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    content_type = (resp.headers.get("Content-Type") or "").lower()
                    if resp.status != 200 or not content_type.startswith("image/"):
                        raise ValueError(f"Invalid image response ({resp.status}, {content_type}) for {target}")
                    data = resp.read()
                    if len(data) < 2048:
                        raise ValueError(f"Image payload too small ({len(data)} bytes) for {target}")
                    return convert_to_webp_content_file(data, filename_stem=filename_stem, max_size=max_size)
            except urllib.error.HTTPError as exc:
                last_err = exc
                if exc.code == 429 and attempt < 2:
                    time.sleep(2.5 * (attempt + 1))
                    continue
                break
            except Exception as exc:
                last_err = exc
                break
    raise last_err or ValueError("Failed to download image")


def _build_attribution(item: dict, category: str) -> str:
    creator = (item.get("creator") or "Openverse Contributor").strip()
    lic = (item.get("license") or "by").upper()
    source = (item.get("source") or "openverse").capitalize()
    url = item.get("url") or ""
    lic_label = lic if lic.startswith(("CC", "PUBLIC", "PD")) else f"CC {lic}"
    return (
        f"Representative {category} performance photography. "
        f"Photo by {creator} ({lic_label}, via {source}: {url})."
    )


class Command(BaseCommand):
    help = "Idempotently seed verified profile, cover, and portfolio images for demo_v2_ artists and collaboration teams."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview planned assignments without writing files or modifying the database.",
        )
        parser.add_argument(
            "--replace-demo",
            action="store_true",
            help="Replace existing demo_v2_ artist and demo team images with the current manifest.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        replace_demo = options["replace_demo"]
        if not MANIFEST_PATH.exists():
            self.stderr.write(self.style.ERROR(f"Manifest not found: {MANIFEST_PATH}"))
            return

        with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
            manifest = json.load(f)

        stats = {
            "artists_processed": 0,
            "artist_profiles_assigned": 0,
            "artist_profiles_skipped": 0,
            "artist_portfolios_created": 0,
            "artist_portfolios_skipped": 0,
            "teams_processed": 0,
            "team_profiles_assigned": 0,
            "team_profiles_skipped": 0,
            "team_covers_assigned": 0,
            "team_covers_skipped": 0,
            "team_portfolios_created": 0,
            "team_portfolios_skipped": 0,
            "failures": [],
        }

        # 1. Seed individual demo_v2_ artists
        for entry in manifest.get("artists", []):
            username = entry["username"]
            artist = (
                ArtistProfile.objects.filter(user__username=username)
                .select_related("user", "category")
                .first()
            )
            if not artist:
                stats["failures"].append(f"Artist not found: {username}")
                continue

            stats["artists_processed"] += 1
            category_name = artist.category.name if artist.category else entry.get("category", "Performance")

            # Profile image (ImageField -> download and convert to WebP in MEDIA_ROOT)
            prof_item = entry.get("profile_image")
            if prof_item:
                if artist.profile_image and not replace_demo:
                    stats["artist_profiles_skipped"] += 1
                elif dry_run:
                    self.stdout.write(f"[DRY-RUN] Artist {username}: would download profile {prof_item['url']}")
                    stats["artist_profiles_assigned"] += 1
                else:
                    try:
                        webp_file, _, _ = _download_webp(prof_item, f"{username}_profile", max_size=(640, 640))
                        if artist.profile_image:
                            artist.profile_image.delete(save=False)
                        artist.profile_image.save(webp_file.name, webp_file, save=True)
                        stats["artist_profiles_assigned"] += 1
                        time.sleep(0.4)
                    except Exception as exc:
                        stats["failures"].append(f"Artist {username} profile: {exc}")

            # Portfolio items (local WebP media_file + original media_url & attribution)
            manifest_urls = [p["url"] for p in entry.get("portfolio_images", [])]
            if replace_demo and not dry_run:
                for old_item in Portfolio.objects.filter(artist=artist).exclude(media_url__in=manifest_urls):
                    if old_item.media_file:
                        old_item.media_file.delete(save=False)
                    old_item.delete()

            for idx, p_item in enumerate(entry.get("portfolio_images", [])):
                url = p_item["url"]
                existing = Portfolio.objects.filter(artist=artist, media_url=url).first()
                if existing and existing.media_file and existing.media_file.name.endswith(".webp"):
                    stats["artist_portfolios_skipped"] += 1
                    continue
                if dry_run:
                    self.stdout.write(f"[DRY-RUN] Artist {username}: would add portfolio {url}")
                    stats["artist_portfolios_created"] += 1
                else:
                    try:
                        webp_file, w, h = _download_webp(p_item, f"{username}_port_{idx + 1}", max_size=(1200, 1200))
                        title_raw = (p_item.get("title") or "").strip()
                        title = title_raw[:140] if title_raw else f"{artist.stage_name} — {category_name} Showcase {idx + 1}"
                        mb_opt = webp_file.size / (1024 * 1024)
                        fsize = f"{mb_opt:.1f} MB" if mb_opt >= 1 else f"{max(1, int(webp_file.size / 1024))} KB"
                        with transaction.atomic():
                            if existing:
                                if existing.media_file:
                                    existing.media_file.delete(save=False)
                                existing.media_file.save(webp_file.name, webp_file, save=False)
                                existing.thumbnail_url = ""
                                existing.dimensions = f"{w} × {h}"
                                existing.file_size = fsize
                                existing.format_ext = "WEBP"
                                existing.save()
                            else:
                                Portfolio.objects.create(
                                    artist=artist,
                                    title=title,
                                    description=_build_attribution(p_item, category_name),
                                    item_type=Portfolio.ItemType.PHOTO,
                                    media_url=url,
                                    media_file=webp_file,
                                    thumbnail_url="",
                                    dimensions=f"{w} × {h}",
                                    file_size=fsize,
                                    format_ext="WEBP",
                                    is_featured=(idx == 0),
                                    is_public=True,
                                    display_order=idx + 1,
                                )
                        stats["artist_portfolios_created"] += 1
                        time.sleep(0.35)
                    except Exception as exc:
                        stats["failures"].append(f"Artist {username} portfolio {idx + 1}: {exc}")

        # 2. Seed collaboration teams
        for t_entry in manifest.get("teams", []):
            team = (
                CollaborationTeam.objects.filter(id=t_entry["id"])
                .select_related("owner", "owner__user", "category")
                .first()
            )
            if not team:
                stats["failures"].append(f"Team not found: id={t_entry['id']} ({t_entry['name']})")
                continue

            # Only touch teams owned by demo_v2_ accounts
            if not team.owner.user.username.startswith("demo_v2_"):
                continue

            stats["teams_processed"] += 1
            t_cat = team.category.name if team.category else t_entry.get("category", "Collaboration")

            # Team profile/logo image
            t_prof = t_entry.get("profile_image")
            if t_prof:
                if team.profile_image and not replace_demo:
                    stats["team_profiles_skipped"] += 1
                elif dry_run:
                    self.stdout.write(f"[DRY-RUN] Team #{team.id} ({team.name}): would download profile {t_prof['url']}")
                    stats["team_profiles_assigned"] += 1
                else:
                    try:
                        webp_file, _, _ = _download_webp(t_prof, f"team_{team.id}_profile", max_size=(600, 600))
                        if team.profile_image:
                            team.profile_image.delete(save=False)
                        team.profile_image.save(webp_file.name, webp_file, save=True)
                        stats["team_profiles_assigned"] += 1
                        time.sleep(0.4)
                    except Exception as exc:
                        stats["failures"].append(f"Team #{team.id} profile: {exc}")

            # Team cover image
            t_cov = t_entry.get("cover_image")
            if t_cov:
                if team.cover_image and not replace_demo:
                    stats["team_covers_skipped"] += 1
                elif dry_run:
                    self.stdout.write(f"[DRY-RUN] Team #{team.id} ({team.name}): would download cover {t_cov['url']}")
                    stats["team_covers_assigned"] += 1
                else:
                    try:
                        webp_file, _, _ = _download_webp(t_cov, f"team_{team.id}_cover", max_size=(1400, 900))
                        if team.cover_image:
                            team.cover_image.delete(save=False)
                        team.cover_image.save(webp_file.name, webp_file, save=True)
                        stats["team_covers_assigned"] += 1
                        time.sleep(0.4)
                    except Exception as exc:
                        stats["failures"].append(f"Team #{team.id} cover: {exc}")

            # Team portfolio items
            t_manifest_urls = [p["url"] for p in t_entry.get("portfolio_images", [])]
            if replace_demo and not dry_run:
                for old_tp in CollaborationTeamPortfolio.objects.filter(team=team).exclude(media_url__in=t_manifest_urls):
                    if old_tp.media_file:
                        old_tp.media_file.delete(save=False)
                    old_tp.delete()

            for idx, tp_item in enumerate(t_entry.get("portfolio_images", [])):
                url = tp_item["url"]
                existing = CollaborationTeamPortfolio.objects.filter(team=team, media_url=url).first()
                if existing and existing.media_file and existing.media_file.name.endswith(".webp"):
                    stats["team_portfolios_skipped"] += 1
                    continue
                if dry_run:
                    self.stdout.write(f"[DRY-RUN] Team #{team.id} ({team.name}): would add portfolio {url}")
                    stats["team_portfolios_created"] += 1
                else:
                    try:
                        webp_file, w, h = _download_webp(tp_item, f"team_{team.id}_port_{idx + 1}", max_size=(1200, 1200))
                        title_raw = (tp_item.get("title") or "").strip()
                        title = title_raw[:140] if title_raw else f"{team.name} — Performance {idx + 1}"
                        mb_opt = webp_file.size / (1024 * 1024)
                        fsize = f"{mb_opt:.1f} MB" if mb_opt >= 1 else f"{max(1, int(webp_file.size / 1024))} KB"
                        with transaction.atomic():
                            if existing:
                                if existing.media_file:
                                    existing.media_file.delete(save=False)
                                existing.media_file.save(webp_file.name, webp_file, save=False)
                                existing.thumbnail_url = ""
                                existing.dimensions = f"{w} × {h}"
                                existing.file_size = fsize
                                existing.format_ext = "WEBP"
                                existing.save()
                            else:
                                CollaborationTeamPortfolio.objects.create(
                                    team=team,
                                    title=title,
                                    description=_build_attribution(tp_item, t_cat),
                                    item_type=CollaborationTeamPortfolio.ItemType.PHOTO,
                                    media_url=url,
                                    media_file=webp_file,
                                    thumbnail_url="",
                                    dimensions=f"{w} × {h}",
                                    file_size=fsize,
                                    format_ext="WEBP",
                                    is_featured=(idx == 0),
                                    is_public=True,
                                    display_order=idx + 1,
                                )
                        stats["team_portfolios_created"] += 1
                        time.sleep(0.35)
                    except Exception as exc:
                        stats["failures"].append(f"Team #{team.id} portfolio {idx + 1}: {exc}")

        self.stdout.write("\n=== SEED DEMO IMAGES SUMMARY ===")
        for k, v in stats.items():
            if k != "failures":
                self.stdout.write(f"  {k}: {v}")
        if stats["failures"]:
            self.stderr.write(self.style.ERROR(f"  failures ({len(stats['failures'])}): {stats['failures']}"))
        else:
            self.stdout.write(self.style.SUCCESS("  failures: 0"))
