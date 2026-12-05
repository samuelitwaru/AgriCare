import re

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse


class DashboardLogoutTests(TestCase):
    def setUp(self):
        get_user_model().objects.create_user("staff", password="pw-for-tests", is_staff=True)
        # Enforce CSRF like a real browser so the rendered form's token is exercised.
        self.client = Client(enforce_csrf_checks=True)
        self.client.login(username="staff", password="pw-for-tests")

    def test_nav_logout_is_a_post_form_that_logs_out(self):
        page = self.client.get(reverse("dashboard:home")).content.decode()
        logout_url = reverse("dashboard:logout")

        # No plain GET link to logout (Django's LogoutView answers GET with 405).
        self.assertNotIn(f'href="{logout_url}"', page)
        form = re.search(r'<form method="post" action="%s".*?</form>' % re.escape(logout_url), page, re.S)
        self.assertIsNotNone(form, "logout form missing from nav")
        token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', form.group(0)).group(1)

        response = self.client.post(logout_url, {"csrfmiddlewaretoken": token})
        self.assertRedirects(response, reverse("dashboard:login"), fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse("dashboard:home")).status_code, 302)  # back to login


class RootRedirectTests(TestCase):
    def test_root_redirects_to_login(self):
        response = self.client.get("/")
        self.assertRedirects(response, reverse("dashboard:login"), status_code=302)

    def test_logged_in_staff_skip_login_page(self):
        get_user_model().objects.create_user("staff", password="pw-for-tests", is_staff=True)
        self.client.login(username="staff", password="pw-for-tests")
        response = self.client.get("/", follow=True)
        self.assertEqual(response.redirect_chain[-1][0], reverse("dashboard:home"))
        self.assertEqual(response.status_code, 200)


class FarmerDashboardTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.User = User
        User.objects.create_user("staff", password="pw-for-tests", is_staff=True)
        self.client.login(username="staff", password="pw-for-tests")

    def post_farmer(self, **overrides):
        data = {
            "first_name": "Akello",
            "last_name": "Grace",
            "phone_number": "0772 123-456",
            "preferred_language": "ach",
            "organization": "Gulu Women Farmers",
            "email": "",
            "password": "",
        }
        data.update(overrides)
        return self.client.post(reverse("dashboard:farmer-add"), data)

    def test_add_farmer_without_password(self):
        response = self.post_farmer()
        self.assertRedirects(response, reverse("dashboard:farmers"), fetch_redirect_response=False)
        farmer = self.User.objects.get(phone_number="+256772123456")
        self.assertEqual(farmer.username, "+256772123456")
        self.assertEqual(farmer.role, "farmer")
        self.assertEqual(farmer.preferred_language, "ach")
        self.assertFalse(farmer.is_staff)
        self.assertFalse(farmer.has_usable_password())

        page = self.client.get(reverse("dashboard:farmers")).content.decode()
        self.assertIn("Registered Akello Grace (+256772123456)", page)
        self.assertIn("SMS only", page)

    def test_add_farmer_with_password_can_log_in_to_api(self):
        self.post_farmer(phone_number="+256 701 000 111", password="Maize-harvest-2026")
        response = self.client_class().post(
            "/api/v1/auth/login/", {"username": "+256701000111", "password": "Maize-harvest-2026"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("token", response.json())

    def test_invalid_and_duplicate_phone_rejected(self):
        response = self.post_farmer(phone_number="12345")
        self.assertContains(response, "Enter a valid Ugandan mobile number")
        self.assertContains(response, 'aria-invalid="true"')

        self.post_farmer()
        response = self.post_farmer(phone_number="+256772123456", first_name="Other")
        self.assertContains(response, "already registered")
        self.assertEqual(self.User.objects.filter(phone_number="+256772123456").count(), 1)

    def test_weak_password_rejected(self):
        response = self.post_farmer(password="123")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.User.objects.filter(phone_number="+256772123456").exists())

    def test_list_shows_only_farmers_and_searches(self):
        self.post_farmer()
        self.post_farmer(first_name="Okello", last_name="John", phone_number="0700111222", organization="")
        page = self.client.get(reverse("dashboard:farmers")).content.decode()
        self.assertIn("Akello Grace", page)
        self.assertIn("Okello John", page)
        self.assertNotIn("<td>staff</td>", page)  # staff accounts also default to role=farmer

        page = self.client.get(reverse("dashboard:farmers"), {"q": "gulu"}).content.decode()
        self.assertIn("Akello Grace", page)
        self.assertNotIn("Okello John", page)
        page = self.client.get(reverse("dashboard:farmers"), {"q": "0700"}).content.decode()
        self.assertNotIn("Okello John", page)  # stored as +256700..., partial local format won't match
        page = self.client.get(reverse("dashboard:farmers"), {"q": "700111"}).content.decode()
        self.assertIn("Okello John", page)

    def test_non_staff_cannot_add_farmers(self):
        self.client.logout()
        self.User.objects.create_user("farmer1", password="pw-for-tests")
        self.client.login(username="farmer1", password="pw-for-tests")
        self.assertEqual(self.client.get(reverse("dashboard:farmer-add")).status_code, 403)
        self.assertEqual(self.post_farmer().status_code, 403)
