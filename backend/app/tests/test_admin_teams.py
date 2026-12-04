import json
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from app.models import (
    ArtistProfile,
    ArtistServiceDistrict,
    Category,
    CollaborationTeam,
    CollaborationTeamMember,
    Country,
    District,
    State,
)

User = get_user_model()


class AdminTeamsTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_user(
            username="admin_teams_mod",
            password="Password123!",
            is_staff=True,
        )
        self.normal_user = User.objects.create_user(
            username="normal_teams_user",
            password="Password123!",
        )

        self.india, _ = Country.objects.get_or_create(name="India", code="IN")
        self.kerala, _ = State.objects.get_or_create(country=self.india, name="Kerala", code="KL")
        self.d_ernakulam, _ = District.objects.get_or_create(state=self.kerala, name="Ernakulam")
        self.cat, _ = Category.objects.get_or_create(name="Live DJs & Producers")

        u_owner = User.objects.create_user(username="adm_team_owner", password="Password123!")
        self.owner = ArtistProfile.objects.create(
            user=u_owner,
            stage_name="Admin Test DJ",
            category=self.cat,
            country=self.india,
            state=self.kerala,
            district=self.d_ernakulam,
            location="Ernakulam, Kerala",
            starting_price=Decimal("25000.00"),
            is_active=True,
            is_verified=True,
        )
        ArtistServiceDistrict.objects.create(artist=self.owner, district=self.d_ernakulam)

        u_mem = User.objects.create_user(username="adm_team_mem", password="Password123!")
        self.member = ArtistProfile.objects.create(
            user=u_mem,
            stage_name="Admin Test Singer",
            category=self.cat,
            country=self.india,
            state=self.kerala,
            district=self.d_ernakulam,
            location="Ernakulam, Kerala",
            starting_price=Decimal("18000.00"),
            is_active=True,
            is_verified=True,
        )
        ArtistServiceDistrict.objects.create(artist=self.member, district=self.d_ernakulam)

        self.team = CollaborationTeam.objects.create(
            name="Admin Managed Collective",
            description="Test collaboration team",
            owner=self.owner,
            category=self.cat,
        )
        CollaborationTeamMember.objects.create(
            team=self.team, artist=self.owner, role="owner", status="active"
        )
        CollaborationTeamMember.objects.create(
            team=self.team,
            artist=self.member,
            role="member",
            status="pending",
            invited_by=self.owner,
        )

    def test_requires_admin_privileges(self):
        self.assertEqual(self.client.get("/api/admin/teams/").status_code, 401)

        self.client.force_login(self.normal_user)
        self.assertEqual(self.client.get("/api/admin/teams/").status_code, 403)
        self.assertEqual(self.client.get(f"/api/admin/teams/{self.team.id}/").status_code, 403)
        self.assertEqual(
            self.client.post(
                f"/api/admin/teams/{self.team.id}/toggle-status/",
                data=json.dumps({"action": "toggle_active"}),
                content_type="application/json",
            ).status_code,
            403,
        )

    def test_admin_list_detail_and_toggle(self):
        self.client.force_login(self.admin_user)

        list_res = self.client.get("/api/admin/teams/?search=Managed")
        self.assertEqual(list_res.status_code, 200)
        list_data = list_res.json()
        self.assertEqual(list_data["total_count"], 1)
        item = list_data["teams"][0]
        self.assertEqual(item["name"], "Admin Managed Collective")
        self.assertEqual(item["active_members_count"], 1)
        self.assertEqual(item["pending_invites_count"], 1)
        self.assertEqual(item["shared_coverage"]["count"], 1)

        detail_res = self.client.get(f"/api/admin/teams/{self.team.id}/")
        self.assertEqual(detail_res.status_code, 200)
        detail = detail_res.json()["team"]
        self.assertEqual(len(detail["members"]), 2)
        self.assertEqual(detail["shared_coverage"]["districts"][0]["name"], "Ernakulam")

        vis_res = self.client.post(
            f"/api/admin/teams/{self.team.id}/toggle-status/",
            data=json.dumps({"action": "toggle_visibility"}),
            content_type="application/json",
        )
        self.assertEqual(vis_res.status_code, 200)
        self.assertFalse(vis_res.json()["is_publicly_visible"])

        act_res = self.client.post(
            f"/api/admin/teams/{self.team.id}/toggle-status/",
            data=json.dumps({"action": "toggle_active"}),
            content_type="application/json",
        )
        self.assertEqual(act_res.status_code, 200)
        self.assertFalse(act_res.json()["is_active"])
