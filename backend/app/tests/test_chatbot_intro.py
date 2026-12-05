import json

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from app.models import ChatSession

User = get_user_model()


class ChatbotIntroFlowTests(TestCase):
    def setUp(self):
        self.client = Client()

    def _post(self, url, payload):
        return self.client.post(
            url,
            data=json.dumps(payload),
            content_type="application/json",
        )

    def test_first_time_customer_registration_sets_intro_and_survives_refresh_until_dismissed(self):
        reg = self._post(
            "/api/auth/register/",
            {
                "username": "intro_cust_1",
                "email": "intro_cust_1@example.com",
                "password": "StrongPass!2026",
                "role": "customer",
            },
        )
        self.assertEqual(reg.status_code, 201)
        user_data = reg.json()["user"]
        self.assertTrue(user_data.get("pending_chatbot_intro"))
        self.assertEqual(user_data.get("intro_role"), "customer")

        # Refresh (/api/me/) before dismissal still shows pending intro
        me_before = self.client.get("/api/auth/me/")
        self.assertEqual(me_before.status_code, 200)
        self.assertTrue(me_before.json().get("pending_chatbot_intro"))

        # Dismiss intro
        dismiss = self._post("/api/auth/chatbot/intro-dismiss/", {})
        self.assertEqual(dismiss.status_code, 200)
        self.assertTrue(dismiss.json().get("dismissed"))

        # Refresh (/api/auth/me/) after dismissal does NOT show intro
        me_after = self.client.get("/api/auth/me/")
        self.assertEqual(me_after.status_code, 200)
        self.assertNotIn("pending_chatbot_intro", me_after.json())

    def test_first_time_artist_registration_sets_artist_intro_and_logout_login_does_not_repeat(self):
        reg = self._post(
            "/api/auth/register/",
            {
                "username": "intro_art_1",
                "email": "intro_art_1@example.com",
                "password": "StrongPass!2026",
                "role": "artist",
            },
        )
        self.assertEqual(reg.status_code, 201)
        user_data = reg.json()["user"]
        self.assertTrue(user_data.get("pending_chatbot_intro"))
        self.assertEqual(user_data.get("intro_role"), "artist")

        # Logout and login again -> must NOT show intro
        csrf_res = self.client.get("/api/auth/csrf/")
        self.csrf_token = csrf_res.cookies["csrftoken"].value
        self.assertEqual(self._post("/api/auth/logout/", {}).status_code, 200)

        login_res = self._post(
            "/api/auth/login/",
            {"username_or_email": "intro_art_1", "password": "StrongPass!2026"},
        )
        self.assertEqual(login_res.status_code, 200)
        self.assertNotIn("pending_chatbot_intro", login_res.json()["user"])

        me_res = self.client.get("/api/auth/me/")
        self.assertEqual(me_res.status_code, 200)
        self.assertNotIn("pending_chatbot_intro", me_res.json())

    def test_existing_user_login_and_existing_chat_session_never_show_intro(self):
        u = User.objects.create_user(
            username="existing_intro_user",
            email="existing_intro@example.com",
            password="StrongPass!2026",
        )
        login_res = self._post(
            "/api/auth/login/",
            {"username_or_email": "existing_intro_user", "password": "StrongPass!2026"},
        )
        self.assertEqual(login_res.status_code, 200)
        self.assertNotIn("pending_chatbot_intro", login_res.json()["user"])
        self.assertNotIn("pending_chatbot_intro", self.client.get("/api/auth/me/").json())

        # If a ChatSession already exists, /api/auth/me/ suppresses pending_chatbot_intro
        session = self.client.session
        session["pending_chatbot_intro"] = {"user_id": u.id, "role": "customer"}
        session.save()
        ChatSession.objects.create(user=u, role_context=ChatSession.RoleContext.CUSTOMER)
        self.assertNotIn("pending_chatbot_intro", self.client.get("/api/auth/me/").json())
