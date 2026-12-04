from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from app.models import (
    ArtistProfile,
    ArtistServiceDistrict,
    CollaborationTeam,
    CollaborationTeamMember,
)
from app.services.collaboration_service import (
    get_shared_service_districts,
    is_artist_eligible_for_collaboration,
)


DEMO_COLLABORATION_TEAMS = [
    {
        "name": "Kochi Beats & Vocals Collective",
        "description": (
            "High-energy Kerala & Karnataka fusion collective uniting live DJ sets, "
            "versatile Malayalam/Hindi/Tamil vocals, and synchronized stage choreography."
        ),
        "owner_username": "demo_v2_dj_arjun",
        "members": [
            {
                "username": "demo_v2_singer_meera",
                "status": CollaborationTeamMember.Status.ACTIVE,
                "message": "Let's team up for Kerala wedding receptions and corporate galas!",
            },
            {
                "username": "demo_v2_dance_pulse",
                "status": CollaborationTeamMember.Status.ACTIVE,
                "message": "Join our live DJ + vocal + dance stage package across Kerala.",
            },
        ],
    },
    {
        "name": "Malwa Symphony & Keys Ensemble",
        "description": (
            "Classic orchestral arrangements paired with concert grand piano across "
            "Indore, Bhopal, Gwalior, Jabalpur, and Ujjain."
        ),
        "owner_username": "demo_v2_orch_malwa",
        "members": [
            {
                "username": "demo_v2_piano_aditya",
                "status": CollaborationTeamMember.Status.ACTIVE,
                "message": "Would love to collaborate on grand orchestral + piano receptions in MP.",
            },
        ],
    },
    {
        "name": "Northeast Stage & Rhythm Collective",
        "description": (
            "Bilingual event hosting, contemporary piano melodies, and dynamic Northeast "
            "dance choreography across Arunachal Pradesh and Assam."
        ),
        "owner_username": "demo_v2_anchor_neha",
        "members": [
            {
                "username": "demo_v2_piano_tashi",
                "status": CollaborationTeamMember.Status.ACTIVE,
                "message": "Let's collaborate on cultural and corporate showcases in Itanagar and Guwahati.",
            },
            {
                "username": "demo_v2_dance_brahmaputra",
                "status": CollaborationTeamMember.Status.PENDING,
                "message": "Inviting your dance collective to join our Assam & Meghalaya stage team!",
            },
        ],
    },
]


def _format_artist_districts(artist):
    qs = (
        ArtistServiceDistrict.objects.filter(artist=artist)
        .select_related("district__state")
        .order_by("district__state__name", "district__name")
    )
    return [f"{sd.district.name} ({sd.district.state.name})" for sd in qs]


class Command(BaseCommand):
    help = "Seed 3 realistic demo collaboration teams using existing demo_v2_ artists and exact shared service districts."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview teams, service districts, and shared-district eligibility without writing to DB (default).",
        )
        parser.add_argument(
            "--confirm",
            action="store_true",
            help="Persist the collaboration teams and invitations to the database.",
        )

    def handle(self, *args, **options):
        confirm = bool(options.get("confirm"))
        dry_run = bool(options.get("dry_run")) or not confirm

        if confirm and options.get("dry_run"):
            raise CommandError("Specify either --dry-run or --confirm, not both.")

        mode_label = "DRY RUN (no database changes)" if dry_run else "CONFIRMED EXECUTION"
        self.stdout.write(self.style.NOTICE(f"=== TalentHire Collaboration Seeder: {mode_label} ==="))

        # Validate all artists and district overlaps first
        resolved_plans = []
        all_eligible = True

        for spec in DEMO_COLLABORATION_TEAMS:
            owner = (
                ArtistProfile.objects.filter(user__username=spec["owner_username"])
                .select_related("user", "category")
                .first()
            )
            if not owner:
                raise CommandError(f"Required demo owner '{spec['owner_username']}' not found.")

            owner_eligible = is_artist_eligible_for_collaboration(owner)
            owner_districts = _format_artist_districts(owner)

            self.stdout.write(f"\nTeam: {spec['name']}")
            self.stdout.write(
                f"  Owner: {owner.stage_name} (@{owner.user.username}, {owner.category.name if owner.category else 'N/A'})"
            )
            self.stdout.write(f"  Owner Service Districts ({len(owner_districts)}): {', '.join(owner_districts)}")

            member_plans = []
            for m_spec in spec["members"]:
                invitee = (
                    ArtistProfile.objects.filter(user__username=m_spec["username"])
                    .select_related("user", "category")
                    .first()
                )
                if not invitee:
                    raise CommandError(f"Required demo invitee '{m_spec['username']}' not found.")

                invitee_eligible = is_artist_eligible_for_collaboration(invitee)
                invitee_districts = _format_artist_districts(invitee)
                shared = get_shared_service_districts(owner, invitee)
                shared_labels = [f"{d.name} ({d.state.name})" for d in shared]

                eligible = (
                    owner.id != invitee.id
                    and owner_eligible
                    and invitee_eligible
                    and len(shared) > 0
                )
                if not eligible:
                    all_eligible = False

                status_text = "ELIGIBLE" if eligible else "INELIGIBLE"
                self.stdout.write(
                    f"  Invited: {invitee.stage_name} (@{invitee.user.username}, "
                    f"{invitee.category.name if invitee.category else 'N/A'}) -> target status: {m_spec['status']}"
                )
                self.stdout.write(
                    f"    Invitee Service Districts ({len(invitee_districts)}): {', '.join(invitee_districts)}"
                )
                self.stdout.write(
                    f"    Exact Shared Districts ({len(shared_labels)}): "
                    f"{', '.join(shared_labels) if shared_labels else 'NONE'}"
                )
                self.stdout.write(f"    Eligibility Result: {status_text}")

                member_plans.append(
                    {
                        "artist": invitee,
                        "status": m_spec["status"],
                        "message": m_spec["message"],
                        "eligible": eligible,
                        "shared_count": len(shared),
                    }
                )

            resolved_plans.append(
                {
                    "name": spec["name"],
                    "description": spec["description"],
                    "owner": owner,
                    "members": member_plans,
                }
            )

        if not all_eligible:
            raise CommandError("One or more team invitations failed district-overlap or eligibility validation.")

        if dry_run:
            self.stdout.write(
                self.style.SUCCESS(
                    f"\nDry-run complete: {len(resolved_plans)} collaboration teams verified eligible. "
                    "Re-run with --confirm to insert records."
                )
            )
            return

        created_teams = 0
        created_members = 0
        now = timezone.now()

        with transaction.atomic():
            for plan in resolved_plans:
                owner = plan["owner"]
                team, team_created = CollaborationTeam.objects.get_or_create(
                    name=plan["name"],
                    owner=owner,
                    defaults={
                        "description": plan["description"],
                        "category": owner.category,
                        "is_publicly_visible": True,
                        "is_active": True,
                    },
                )
                if team_created:
                    created_teams += 1

                # Ensure owner is active member
                _, owner_mem_created = CollaborationTeamMember.objects.get_or_create(
                    team=team,
                    artist=owner,
                    defaults={
                        "role": CollaborationTeamMember.Role.OWNER,
                        "status": CollaborationTeamMember.Status.ACTIVE,
                        "joined_at": now,
                    },
                )
                if owner_mem_created:
                    created_members += 1

                for m in plan["members"]:
                    defaults = {
                        "role": CollaborationTeamMember.Role.MEMBER,
                        "status": m["status"],
                        "invited_by": owner,
                        "message": m["message"],
                    }
                    if m["status"] == CollaborationTeamMember.Status.ACTIVE:
                        defaults["responded_at"] = now
                        defaults["joined_at"] = now

                    _, mem_created = CollaborationTeamMember.objects.get_or_create(
                        team=team,
                        artist=m["artist"],
                        defaults=defaults,
                    )
                    if mem_created:
                        created_members += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"\nSeeded {created_teams} new collaboration teams and {created_members} new memberships/invitations."
            )
        )
