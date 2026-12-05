import re

from django import forms
from django.contrib.auth.password_validation import validate_password

from apps.accounts.models import User

# Shown in the form only; User.preferred_language is a free-text code, so
# languages can be added here without a migration.
LANGUAGE_CHOICES = [
    ("en", "English"),
    ("lg", "Luganda"),
    ("nyn", "Runyankole"),
    ("ach", "Acholi"),
    ("lgg", "Lugbara"),
    ("teo", "Ateso"),
    ("sw", "Swahili"),
]

UG_MOBILE = re.compile(r"^(?:\+?256|0)(7\d{8})$")


def normalize_ug_phone(raw):
    """Return a Ugandan mobile number in E.164 form (+2567XXXXXXXX), the
    format SMS gateways such as Africa's Talking expect, or None if invalid.
    Accepts 07XXXXXXXX, 2567XXXXXXXX and +2567XXXXXXXX, ignoring spaces/dashes.
    """
    match = UG_MOBILE.match(re.sub(r"[\s\-()]", "", raw or ""))
    return f"+256{match.group(1)}" if match else None


class FarmerCreateForm(forms.ModelForm):
    """Register a farmer on their behalf (e.g. by an extension agent).

    The phone number doubles as the login username. The password is
    optional: farmers reached only by SMS don't need one, and get an
    unusable password until one is set.
    """

    preferred_language = forms.ChoiceField(choices=LANGUAGE_CHOICES, initial="en")
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        required=False,
        help_text="Optional. Only needed if the farmer will log in to the mobile app.",
    )

    class Meta:
        model = User
        fields = ["first_name", "last_name", "phone_number", "preferred_language", "email", "organization"]
        labels = {"organization": "Farmer group / cooperative"}
        help_texts = {"phone_number": "Ugandan mobile number, e.g. 0772 123456. Used for SMS advisories and as the login name."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("first_name", "last_name", "phone_number"):
            self.fields[name].required = True

    def full_clean(self):
        super().full_clean()
        # Pico CSS highlights inputs marked aria-invalid.
        for name in self.errors:
            if name in self.fields:
                self.fields[name].widget.attrs["aria-invalid"] = "true"

    def clean_phone_number(self):
        phone = normalize_ug_phone(self.cleaned_data["phone_number"])
        if phone is None:
            raise forms.ValidationError("Enter a valid Ugandan mobile number, e.g. 0772 123456 or +256772123456.")
        if User.objects.filter(phone_number=phone).exists() or User.objects.filter(username=phone).exists():
            raise forms.ValidationError("A user with this phone number is already registered.")
        return phone

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get("password")
        if password:
            # Validate against a throwaway user so similarity checks see the farmer's details.
            candidate = User(
                username=cleaned.get("phone_number") or "",
                first_name=cleaned.get("first_name") or "",
                last_name=cleaned.get("last_name") or "",
                email=cleaned.get("email") or "",
            )
            try:
                validate_password(password, candidate)
            except forms.ValidationError as exc:
                self.add_error("password", exc)
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = user.phone_number
        user.role = User.Role.FARMER
        password = self.cleaned_data.get("password")
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        if commit:
            user.save()
        return user
