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


class CollaborationLocationMatchingTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.india, _ = Country.objects.get_or_create(name="India", code="IN")
        self.kerala, _ = State.objects.get_or_create(country=self.india, name="Kerala", code="KL")
        self.karnataka, _ = State.objects.get_or_create(country=self.india, name="Karnataka", code="KA")
        self.tamil_nadu, _ = State.objects.get_or_create(country=self.india, name="Tamil Nadu", code="TN")

        self.d_ernakulam, _ = District.objects.get_or_create(state=self.kerala, name="Ernakulam")
        self.d_kannur, _ = District.objects.get_or_create(state=self.kerala, name="Kannur")
        self.d_mysuru, _ = District.objects.get_or_create(state=self.karnataka, name="Mysuru")
        self.d_bengaluru, _ = District.objects.get_or_create(state=self.karnataka, name="Bengaluru Urban")
        self.d_chennai, _ = District.objects.get_or_create(state=self.tamil_nadu, name="Chennai")

        self.cat_band, _ = Category.objects.get_or_create(name="Live Bands & Ensembles")
        self.cat_dj, _ = Category.objects.get_or_create(name="Live DJs & Producers")

        # Artist A: Ernakulam, Kannur (Kerala) + Mysuru (Karnataka)
        self.u_a = User.objects.create_user(username="loc_a", password="Password123!")
        self.a_owner = self._make_artist(self.u_a, "Artist A Band", self.cat_band, self.kerala, self.d_ernakulam)
        for d in (self.d_ernakulam, self.d_kannur, self.d_mysuru):
            ArtistServiceDistrict.objects.create(artist=self.a_owner, district=d)

        # Create team owned by Artist A
        self.team = CollaborationTeam.objects.create(name="District Match Team", owner=self.a_owner)
        CollaborationTeamMember.objects.create(
            team=self.team, artist=self.a_owner, role="owner", status="active"
        )

    def _make_artist(self, user, stage_name, category, state, district, travel="INDIA"):
        return ArtistProfile.objects.create(
            user=user,
            stage_name=stage_name,
            category=category,
            country=self.india,
            state=state,
            district=district,
            location=f"{district.name}, {state.name}",
            starting_price=Decimal("20000.00"),
            travel_availability=travel,
            is_active=True,
            is_verified=True,
        )

    def test_1_same_district_eligible(self):
        u_b = User.objects.create_user(username="loc_same", password="Password123!")
        a_b = self._make_artist(u_b, "Same District DJ", self.cat_dj, self.kerala, self.d_ernakulam)
        ArtistServiceDistrict.objects.create(artist=a_b, district=self.d_ernakulam)

        self.client.force_login(self.u_a)
        cand_res = self.client.get(f"/api/artist/teams/{self.team.id}/candidates/?q=Same")
        self.assertEqual(cand_res.status_code, 200)
        cands = {c["id"]: c for c in cand_res.json()["candidates"]}
        self.assertIn(a_b.id, cands)
        self.assertEqual(cands[a_b.id]["shared_district_names"], ["Ernakulam"])

        inv_res = self.client.post(
            f"/api/artist/teams/{self.team.id}/invite/",
            data=json.dumps({"artist_id": a_b.id}),
            content_type="application/json",
        )
        self.assertEqual(inv_res.status_code, 201)

    def test_2_different_districts_same_state_ineligible(self):
        # Both cover Karnataka (Artist A has Mysuru, Artist B has Bengaluru Urban only)
        u_b = User.objects.create_user(username="loc_same_state_diff_dist", password="Password123!")
        a_b = self._make_artist(u_b, "Bengaluru Only DJ", self.cat_dj, self.karnataka, self.d_bengaluru)
        ArtistServiceDistrict.objects.create(artist=a_b, district=self.d_bengaluru)

        self.client.force_login(self.u_a)
        cand_res = self.client.get(f"/api/artist/teams/{self.team.id}/candidates/?q=Bengaluru")
        self.assertEqual(cand_res.status_code, 200)
        self.assertEqual(cand_res.json()["candidates"], [])

        inv_res = self.client.post(
            f"/api/artist/teams/{self.team.id}/invite/",
            data=json.dumps({"artist_id": a_b.id}),
            content_type="application/json",
        )
        self.assertEqual(inv_res.status_code, 400)
        self.assertIn("does not share any service districts", inv_res.json()["error"])

    def test_3_different_states_with_shared_district_eligible(self):
        # Artist B base state is Tamil Nadu (Chennai), but also covers Mysuru (Karnataka)
        u_b = User.objects.create_user(username="loc_cross_state", password="Password123!")
        a_b = self._make_artist(u_b, "Cross State DJ", self.cat_dj, self.tamil_nadu, self.d_chennai)
        ArtistServiceDistrict.objects.create(artist=a_b, district=self.d_chennai)
        ArtistServiceDistrict.objects.create(artist=a_b, district=self.d_mysuru)

        self.client.force_login(self.u_a)
        cand_res = self.client.get(f"/api/artist/teams/{self.team.id}/candidates/?q=Cross")
        self.assertEqual(cand_res.status_code, 200)
        cands = {c["id"]: c for c in cand_res.json()["candidates"]}
        self.assertIn(a_b.id, cands)
        self.assertEqual(cands[a_b.id]["shared_district_names"], ["Mysuru"])

        inv_res = self.client.post(
            f"/api/artist/teams/{self.team.id}/invite/",
            data=json.dumps({"artist_id": a_b.id}),
            content_type="application/json",
        )
        self.assertEqual(inv_res.status_code, 201)

    def test_4_no_shared_districts_ineligible(self):
        # Artist B covers Chennai only, even with travel_availability="INDIA"
        u_b = User.objects.create_user(username="loc_no_overlap", password="Password123!")
        a_b = self._make_artist(u_b, "Chennai Only DJ", self.cat_dj, self.tamil_nadu, self.d_chennai, travel="INDIA")
        ArtistServiceDistrict.objects.create(artist=a_b, district=self.d_chennai)

        self.client.force_login(self.u_a)
        cand_res = self.client.get(f"/api/artist/teams/{self.team.id}/candidates/?q=Chennai")
        self.assertEqual(cand_res.status_code, 200)
        self.assertEqual(cand_res.json()["candidates"], [])

        inv_res = self.client.post(
            f"/api/artist/teams/{self.team.id}/invite/",
            data=json.dumps({"artist_id": a_b.id}),
            content_type="application/json",
        )
        self.assertEqual(inv_res.status_code, 400)

    def test_5_empty_service_coverage_ineligible(self):
        u_empty = User.objects.create_user(username="loc_empty", password="Password123!")
        a_empty = self._make_artist(u_empty, "Empty Coverage DJ", self.cat_dj, self.kerala, self.d_ernakulam)

        # Target has empty coverage -> rejected
        self.client.force_login(self.u_a)
        cand_res = self.client.get(f"/api/artist/teams/{self.team.id}/candidates/?q=Empty")
        self.assertEqual(cand_res.status_code, 200)
        self.assertEqual(cand_res.json()["candidates"], [])

        inv_res = self.client.post(
            f"/api/artist/teams/{self.team.id}/invite/",
            data=json.dumps({"artist_id": a_empty.id}),
            content_type="application/json",
        )
        self.assertEqual(inv_res.status_code, 400)

        # Caller has empty coverage -> 0 candidates and invite rejected
        empty_team = CollaborationTeam.objects.create(name="Empty Owner Team", owner=a_empty)
        CollaborationTeamMember.objects.create(
            team=empty_team, artist=a_empty, role="owner", status="active"
        )
        self.client.force_login(u_empty)
        self.assertEqual(self.client.get(f"/api/artist/teams/{empty_team.id}/candidates/").json()["candidates"], [])
        inv_res_2 = self.client.post(
            f"/api/artist/teams/{empty_team.id}/invite/",
            data=json.dumps({"artist_id": self.a_owner.id}),
            content_type="application/json",
        )
        self.assertEqual(inv_res_2.status_code, 400)

    def test_6_cannot_invite_self(self):
        self.client.force_login(self.u_a)
        res = self.client.post(
            f"/api/artist/teams/{self.team.id}/invite/",
            data=json.dumps({"artist_id": self.a_owner.id}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("cannot invite yourself", res.json()["error"])

    def test_7_duplicate_invitations_prevented(self):
        u_b = User.objects.create_user(username="loc_dup", password="Password123!")
        a_b = self._make_artist(u_b, "Dup Check DJ", self.cat_dj, self.kerala, self.d_kannur)
        ArtistServiceDistrict.objects.create(artist=a_b, district=self.d_kannur)

        self.client.force_login(self.u_a)
        res1 = self.client.post(
            f"/api/artist/teams/{self.team.id}/invite/",
            data=json.dumps({"artist_id": a_b.id}),
            content_type="application/json",
        )
        self.assertEqual(res1.status_code, 201)

        res2 = self.client.post(
            f"/api/artist/teams/{self.team.id}/invite/",
            data=json.dumps({"artist_id": a_b.id}),
            content_type="application/json",
        )
        self.assertEqual(res2.status_code, 400)
        self.assertIn("pending invitation already exists", res2.json()["error"])

    def test_8_backend_rejects_direct_invite_without_district_overlap(self):
        # Even when sharing base state/location string, without ArtistServiceDistrict overlap backend rejects
        u_b = User.objects.create_user(username="loc_direct_bypass", password="Password123!")
        a_b = self._make_artist(u_b, "Bypass Attempt DJ", self.cat_dj, self.kerala, self.d_ernakulam)
        ArtistServiceDistrict.objects.create(artist=a_b, district=self.d_bengaluru)

        self.client.force_login(self.u_a)
        res = self.client.post(
            f"/api/artist/teams/{self.team.id}/invite/",
            data=json.dumps({"artist_id": a_b.id}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertFalse(
            CollaborationTeamMember.objects.filter(team=self.team, artist=a_b).exists()
        )

    def test_9_membership_acceptance_and_shared_coverage_workflow(self):
        u_b = User.objects.create_user(username="loc_accept", password="Password123!")
        a_b = self._make_artist(u_b, "Accept Workflow DJ", self.cat_dj, self.kerala, self.d_ernakulam)
        ArtistServiceDistrict.objects.create(artist=a_b, district=self.d_ernakulam)
        ArtistServiceDistrict.objects.create(artist=a_b, district=self.d_mysuru)

        self.client.force_login(self.u_a)
        inv_res = self.client.post(
            f"/api/artist/teams/{self.team.id}/invite/",
            data=json.dumps({"artist_id": a_b.id}),
            content_type="application/json",
        )
        self.assertEqual(inv_res.status_code, 201)
        inv_id = inv_res.json()["invitation_id"]

        self.client.force_login(u_b)
        acc_res = self.client.post(
            f"/api/artist/teams/invitations/{inv_id}/respond/",
            data=json.dumps({"action": "accept"}),
            content_type="application/json",
        )
        self.assertEqual(acc_res.status_code, 200)
        self.assertEqual(acc_res.json()["status"], "active")

        detail = self.client.get(f"/api/artist/teams/{self.team.id}/").json()["team"]
        shared_names = sorted(d["name"] for d in detail["shared_coverage"]["districts"])
        self.assertEqual(shared_names, ["Ernakulam", "Mysuru"])
