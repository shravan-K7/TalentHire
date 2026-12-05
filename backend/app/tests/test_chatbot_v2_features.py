from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from app.models import (
    ArtistProfile,
    ArtistServiceDistrict,
    Category,
    CollaborationPackage,
    CollaborationTeam,
    CollaborationTeamMember,
    Country,
    District,
    State,
    TeamBooking,
    TeamBookingMemberConfirmation,
)
from app.services.chatbot_service import build_gemini_tools, build_system_instruction
from app.services.chatbot_tools import (
    execute_tool,
    get_artist_details,
    get_collaboration_team_details,
    get_platform_policies,
    search_artists,
    search_collaboration_teams,
)

User = get_user_model()


class ChatbotV2IntegrationTests(TestCase):
    def setUp(self):
        self.india, _ = Country.objects.get_or_create(name="India", code="IN")
        self.kerala, _ = State.objects.get_or_create(country=self.india, name="Kerala", code="KL")
        self.karnataka, _ = State.objects.get_or_create(country=self.india, name="Karnataka", code="KA")

        self.d_kannur, _ = District.objects.get_or_create(state=self.kerala, name="Kannur")
        self.d_ernakulam, _ = District.objects.get_or_create(state=self.kerala, name="Ernakulam")
        self.d_dk, _ = District.objects.get_or_create(state=self.karnataka, name="Dakshina Kannada")
        self.d_bengaluru, _ = District.objects.get_or_create(state=self.karnataka, name="Bengaluru Urban")

        self.cat_dj, _ = Category.objects.get_or_create(name="Live DJs & Producers")
        self.cat_singer, _ = Category.objects.get_or_create(name="Singers & Vocalists")

        # Customer
        self.u_cust = User.objects.create_user(username="cb_cust", password="Password123!")
        self.u_other_cust = User.objects.create_user(username="cb_other_cust", password="Password123!")

        # Artist A: covers Kannur (KL) + Dakshina Kannada (KA)
        self.u_a = User.objects.create_user(username="cb_art_a", password="Password123!")
        self.art_a = ArtistProfile.objects.create(
            user=self.u_a,
            stage_name="DJ Kannur Multi",
            category=self.cat_dj,
            country=self.india,
            state=self.kerala,
            district=self.d_kannur,
            location="Kannur, Kerala",
            phone="+919000000001",
            starting_price=Decimal("25000.00"),
            travel_availability="city",
            is_active=True,
            is_verified=True,
        )
        ArtistServiceDistrict.objects.create(artist=self.art_a, district=self.d_kannur)
        ArtistServiceDistrict.objects.create(artist=self.art_a, district=self.d_dk)

        # Artist B: covers Ernakulam (KL) + Dakshina Kannada (KA), travel="INDIA" (must NOT match Bengaluru!)
        self.u_b = User.objects.create_user(username="cb_art_b", password="Password123!")
        self.art_b = ArtistProfile.objects.create(
            user=self.u_b,
            stage_name="Singer Dakshina",
            category=self.cat_singer,
            country=self.india,
            state=self.kerala,
            district=self.d_ernakulam,
            location="Kochi, Kerala",
            phone="+919000000002",
            starting_price=Decimal("18000.00"),
            travel_availability="INDIA",
            is_active=True,
            is_verified=True,
        )
        ArtistServiceDistrict.objects.create(artist=self.art_b, district=self.d_ernakulam)
        ArtistServiceDistrict.objects.create(artist=self.art_b, district=self.d_dk)

        # Artist C: covers Bengaluru Urban (KA) only — same state (KA) as Artist A, zero shared districts
        self.u_c = User.objects.create_user(username="cb_art_c", password="Password123!")
        self.art_c = ArtistProfile.objects.create(
            user=self.u_c,
            stage_name="Bengaluru Only DJ",
            category=self.cat_dj,
            country=self.india,
            state=self.karnataka,
            district=self.d_bengaluru,
            location="Bengaluru, Karnataka",
            phone="+919000000003",
            starting_price=Decimal("30000.00"),
            travel_availability="INDIA",
            is_active=True,
            is_verified=True,
        )
        ArtistServiceDistrict.objects.create(artist=self.art_c, district=self.d_bengaluru)

        # Collaboration Team owned by Artist A with Artist B active, Artist C NOT a member
        self.team = CollaborationTeam.objects.create(
            name="Coastal Fusion Collective",
            description="DJ + Singer across Dakshina Kannada",
            owner=self.art_a,
            category=self.cat_dj,
            is_publicly_visible=True,
            is_active=True,
        )
        CollaborationTeamMember.objects.create(
            team=self.team, artist=self.art_a, role="owner", status="active"
        )
        CollaborationTeamMember.objects.create(
            team=self.team, artist=self.art_b, role="member", status="active"
        )
        self.pkg = CollaborationPackage.objects.create(
            team=self.team,
            name="Coastal Live Set",
            starting_price=Decimal("40000.00"),
            duration_minutes=180,
            is_active=True,
        )

    def test_multi_state_and_exact_district_artist_discovery(self):
        # Kannur search -> only DJ Kannur Multi
        res_kannur = search_artists(district="Kannur")
        self.assertEqual([a["stage_name"] for a in res_kannur["artists"]], ["DJ Kannur Multi"])

        # Dakshina Kannada search -> DJ Kannur Multi + Singer Dakshina (NOT Bengaluru Only DJ despite travel=INDIA)
        res_dk = search_artists(district="Dakshina Kannada")
        names_dk = {a["stage_name"] for a in res_dk["artists"]}
        self.assertEqual(names_dk, {"DJ Kannur Multi", "Singer Dakshina"})

        # Multi-state search (Kerala AND Karnataka) -> DJ Kannur Multi + Singer Dakshina (NOT Bengaluru Only DJ)
        res_multi = search_artists(states=["Kerala", "Karnataka"])
        names_multi = {a["stage_name"] for a in res_multi["artists"]}
        self.assertEqual(names_multi, {"DJ Kannur Multi", "Singer Dakshina"})

        # Bengaluru search -> Bengaluru Only DJ ONLY (travel_availability="INDIA" on Singer Dakshina does NOT match)
        res_blr = search_artists(district="Bengaluru Urban")
        self.assertEqual([a["stage_name"] for a in res_blr["artists"]], ["Bengaluru Only DJ"])

    def test_artist_details_and_my_profile_include_service_coverage(self):
        pub = get_artist_details(stage_name="DJ Kannur Multi")
        self.assertTrue(pub["found"])
        art = pub["artist"]
        self.assertEqual(art["service_coverage_label"], "2 States · 2 Districts")
        self.assertEqual(art["covered_states_count"], 2)
        self.assertEqual(art["covered_districts_count"], 2)
        self.assertNotIn("phone", art)

        priv = execute_tool("get_my_artist_profile", {}, user=self.u_a, role="artist")
        self.assertTrue(priv["found"])
        self.assertEqual(priv["profile"]["service_coverage_label"], "2 States · 2 Districts")
        self.assertEqual(priv["profile"]["covered_districts_count"], 2)

    def test_collaboration_partner_discovery_and_eligibility_explanation(self):
        # Artist A checks all eligible partners -> Singer Dakshina (shares Dakshina Kannada), NOT Bengaluru Only DJ
        res = execute_tool("find_eligible_collaboration_partners", {}, user=self.u_a, role="artist")
        partner_names = [p["stage_name"] for p in res["eligible_partners"]]
        self.assertEqual(partner_names, ["Singer Dakshina"])
        self.assertIn("Dakshina Kannada (Karnataka)", res["eligible_partners"][0]["shared_districts"])

        # Artist A checks why Bengaluru Only DJ cannot be invited
        chk_ineligible = execute_tool(
            "find_eligible_collaboration_partners",
            {"check_artist_name": "Bengaluru Only DJ"},
            user=self.u_a,
            role="artist",
        )
        self.assertFalse(chk_ineligible["eligible"])
        self.assertEqual(chk_ineligible["shared_districts"], [])

        # Artist A checks Singer Dakshina
        chk_eligible = execute_tool(
            "find_eligible_collaboration_partners",
            {"check_artist_name": "Singer Dakshina"},
            user=self.u_a,
            role="artist",
        )
        self.assertTrue(chk_eligible["eligible"])
        self.assertEqual(chk_eligible["shared_districts"], ["Dakshina Kannada (Karnataka)"])

    def test_public_collaboration_team_search_and_details(self):
        res = search_collaboration_teams(district="Dakshina Kannada")
        self.assertEqual(res["total_matches"], 1)
        self.assertEqual(res["teams"][0]["name"], "Coastal Fusion Collective")

        # Team does NOT cover Bengaluru Urban
        self.assertEqual(search_collaboration_teams(district="Bengaluru Urban")["total_matches"], 0)

        det = get_collaboration_team_details(team_id=self.team.id)
        self.assertTrue(det["found"])
        self.assertEqual(det["team"]["shared_districts"], ["Dakshina Kannada"])

    def test_team_booking_contact_visibility_and_role_isolation(self):
        tb = TeamBooking.objects.create(
            customer=self.u_cust,
            team=self.team,
            package=self.pkg,
            package_name=self.pkg.name,
            package_price=self.pkg.starting_price,
            event_type="Wedding",
            event_date=timezone.now() + timedelta(days=12),
            event_location="Mangaluru, Dakshina Kannada",
            district=self.d_dk,
            customer_phone="+919888877777",
            status=TeamBooking.Status.PENDING_MEMBER_CONFIRMATIONS,
        )
        tb.participating_members.add(self.art_a, self.art_b)
        conf_a = TeamBookingMemberConfirmation.objects.create(
            team_booking=tb, artist=self.art_a, status=TeamBookingMemberConfirmation.Status.ACCEPTED
        )
        conf_b = TeamBookingMemberConfirmation.objects.create(
            team_booking=tb, artist=self.art_b, status=TeamBookingMemberConfirmation.Status.PENDING
        )

        # Before Artist B accepts: customer must NOT see owner_phone
        cust_pending = execute_tool(
            "get_team_booking_details", {"team_booking_id": tb.id}, user=self.u_cust, role="customer"
        )
        self.assertTrue(cust_pending["found"])
        self.assertIsNone(cust_pending["team_booking"]["owner_phone"])

        # After Artist B accepts & status transitions to awaiting_payment:
        conf_b.status = TeamBookingMemberConfirmation.Status.ACCEPTED
        conf_b.save(update_fields=["status"])
        tb.status = TeamBooking.Status.AWAITING_PAYMENT
        tb.save(update_fields=["status"])

        cust_ready = execute_tool(
            "get_team_booking_details", {"team_booking_id": tb.id}, user=self.u_cust, role="customer"
        )
        # Customer sees ONLY owner_phone, never Artist B's phone
        self.assertEqual(cust_ready["team_booking"]["owner_phone"], "+919000000001")
        for p in cust_ready["team_booking"]["participating_artists"]:
            self.assertNotIn("phone", p)

        # Owner sees customer_phone and participating artists' phones
        owner_view = execute_tool(
            "get_artist_team_booking_details", {"team_booking_id": tb.id}, user=self.u_a, role="artist"
        )
        self.assertEqual(owner_view["team_booking"]["customer_phone"], "+919888877777")

        # Participating Artist B sees owner_phone, NOT customer_phone
        part_view = execute_tool(
            "get_artist_team_booking_details", {"team_booking_id": tb.id}, user=self.u_b, role="artist"
        )
        self.assertEqual(part_view["team_booking"]["owner_phone"], "+919000000001")
        self.assertIsNone(part_view["team_booking"]["customer_phone"])

        # Unrelated Artist C and unrelated customer cannot access
        self.assertFalse(
            execute_tool(
                "get_artist_team_booking_details", {"team_booking_id": tb.id}, user=self.u_c, role="artist"
            )["found"]
        )
        self.assertFalse(
            execute_tool(
                "get_team_booking_details", {"team_booking_id": tb.id}, user=self.u_other_cust, role="customer"
            )["found"]
        )

    def test_role_enforcement_and_system_instructions(self):
        # Customer blocked from artist collaboration tools
        res_cust_collab = execute_tool(
            "find_eligible_collaboration_partners", {}, user=self.u_cust, role="customer"
        )
        self.assertIn("error", res_cust_collab)

        # Artist blocked from customer team booking tool
        res_art_cust_tb = execute_tool(
            "get_my_team_bookings", {}, user=self.u_a, role="artist"
        )
        self.assertIn("error", res_art_cust_tb)

        # Policies & system instructions include new platform rules
        policies = get_platform_policies("all")
        self.assertIn("service_coverage", policies["policies"])
        self.assertIn("collaboration_and_team_bookings", policies["policies"])

        sys_artist = build_system_instruction("artist")
        self.assertIn("ArtistServiceDistrict", sys_artist)
        self.assertIn("48 hours", sys_artist)
        self.assertIn("24 hours", sys_artist)
        self.assertIn("Non-participating", sys_artist)

        # Tool declarations differ properly by role
        cust_names = {d.name for d in build_gemini_tools("customer")[0].function_declarations}
        art_names = {d.name for d in build_gemini_tools("artist")[0].function_declarations}
        self.assertIn("get_my_team_bookings", cust_names)
        self.assertNotIn("find_eligible_collaboration_partners", cust_names)
        self.assertIn("find_eligible_collaboration_partners", art_names)
        self.assertNotIn("get_my_team_bookings", art_names)

    def test_website_guide_faq_and_support_policies(self):
        nav = get_platform_policies("navigation")
        self.assertIn("navigation_guide", nav["policies"])
        self.assertIn("/artists", nav["policies"]["navigation_guide"]["explore_artists"])
        self.assertIn("/customer-dashboard", nav["policies"]["navigation_guide"]["customer_dashboard"])
        self.assertIn("/artist-dashboard", nav["policies"]["navigation_guide"]["artist_dashboard"])

        faq = get_platform_policies("faq")
        self.assertIn("faq", faq["policies"])
        self.assertIn("8.00%", faq["policies"]["faq"]["payments_and_refunds"])
        self.assertIn("Help & Support", faq["policies"]["faq"]["account_support"])

        sys_cust = build_system_instruction("customer")
        self.assertIn("WEBSITE GUIDE & SUPPORT ROUTES", sys_cust)
        self.assertIn("/customer-dashboard", sys_cust)
