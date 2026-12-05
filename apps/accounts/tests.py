from django.urls import reverse
from rest_framework.test import APITestCase

from .models import User

PASSWORD = "Harvest-Season-42"


class RegisterTests(APITestCase):
    url = reverse("auth-register")

    def payload(self, **overrides):
        data = {"first_name": "Jane", "last_name": "Akello", "email": "Jane.Akello@Example.com", "password": PASSWORD}
        data.update(overrides)
        return data

    def test_register_uses_lowercased_email_as_username(self):
        res = self.client.post(self.url, self.payload(), format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertIn("token", res.data)
        user = User.objects.get()
        self.assertEqual(user.username, "jane.akello@example.com")
        self.assertEqual(user.email, "jane.akello@example.com")
        self.assertEqual((user.first_name, user.last_name), ("Jane", "Akello"))
        self.assertEqual(user.role, User.Role.FARMER)
        self.assertEqual(res.data["user"]["first_name"], "Jane")

    def test_names_and_email_required(self):
        res = self.client.post(self.url, {"password": PASSWORD}, format="json")
        self.assertEqual(res.status_code, 400)
        for field in ("first_name", "last_name", "email"):
            self.assertIn(field, res.data)

    def test_invalid_email_rejected(self):
        res = self.client.post(self.url, self.payload(email="not-an-email"), format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("email", res.data)

    def test_duplicate_email_rejected_case_insensitively(self):
        self.client.post(self.url, self.payload(), format="json")
        res = self.client.post(self.url, self.payload(email="JANE.AKELLO@example.com"), format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("email", res.data)
        self.assertEqual(User.objects.count(), 1)

    def test_weak_password_rejected(self):
        res = self.client.post(self.url, self.payload(password="123"), format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("password", res.data)

    def test_role_cannot_be_chosen(self):
        self.client.post(self.url, self.payload(role="admin"), format="json")
        self.assertEqual(User.objects.get().role, User.Role.FARMER)


class LoginTests(APITestCase):
    url = reverse("auth-login")

    def setUp(self):
        self.client.post(
            reverse("auth-register"),
            {"first_name": "Jane", "last_name": "Akello", "email": "jane@example.com", "password": PASSWORD},
            format="json",
        )

    def test_login_with_email_any_case(self):
        res = self.client.post(self.url, {"email": "  Jane@Example.com ", "password": PASSWORD}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertIn("token", res.data)

    def test_wrong_password(self):
        res = self.client.post(self.url, {"email": "jane@example.com", "password": "nope"}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_legacy_username_login_still_works(self):
        User.objects.create_user(username="admin", password=PASSWORD)
        res = self.client.post(self.url, {"username": "admin", "password": PASSWORD}, format="json")
        self.assertEqual(res.status_code, 200, res.data)


class MeTests(APITestCase):
    def setUp(self):
        res = self.client.post(
            reverse("auth-register"),
            {"first_name": "Jane", "last_name": "Akello", "email": "jane@example.com", "password": PASSWORD},
            format="json",
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {res.data['token']}")

    def test_changing_email_moves_username(self):
        res = self.client.patch(reverse("users-me"), {"email": "New@Example.com"}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        user = User.objects.get()
        self.assertEqual((user.username, user.email), ("new@example.com", "new@example.com"))

    def test_username_not_directly_editable(self):
        self.client.patch(reverse("users-me"), {"username": "hacker"}, format="json")
        self.assertEqual(User.objects.get().username, "jane@example.com")

    def test_cannot_take_another_users_email(self):
        User.objects.create_user(username="other@example.com", email="other@example.com", password=PASSWORD)
        res = self.client.patch(reverse("users-me"), {"email": "Other@example.com"}, format="json")
        self.assertEqual(res.status_code, 400)
