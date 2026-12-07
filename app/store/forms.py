from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.password_validation import validate_password
from django.core.validators import RegexValidator

User = get_user_model()

username_validator = RegexValidator(
    r"^[A-Za-z0-9_.-]+$", "Use only letters, numbers, dots, hyphens and underscores."
)


class RegisterForm(forms.Form):
    full_name = forms.CharField(max_length=150, min_length=2, widget=forms.TextInput(attrs={"autocomplete": "name", "placeholder": "Asha Raman"}))
    email = forms.EmailField(widget=forms.EmailInput(attrs={"autocomplete": "email", "placeholder": "you@example.com"}))
    username = forms.CharField(max_length=30, min_length=3, validators=[username_validator], widget=forms.TextInput(attrs={"autocomplete": "username", "placeholder": "asha_r"}))
    password1 = forms.CharField(label="Password", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    password2 = forms.CharField(label="Confirm password", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    def clean_full_name(self):
        return " ".join(self.cleaned_data["full_name"].split())

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("That username is already taken.")
        return username

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def clean(self):
        cleaned = super().clean()
        p1, p2 = cleaned.get("password1"), cleaned.get("password2")
        if p1 and p2:
            if p1 != p2:
                self.add_error("password2", "The two passwords do not match.")
            else:
                try:
                    validate_password(p1, User(username=cleaned.get("username", ""), email=cleaned.get("email", "")))
                except forms.ValidationError as exc:
                    self.add_error("password1", exc)
        return cleaned

    def save(self):
        first, _, last = self.cleaned_data["full_name"].partition(" ")
        return User.objects.create_user(
            username=self.cleaned_data["username"],
            email=self.cleaned_data["email"],
            password=self.cleaned_data["password1"],
            first_name=first,
            last_name=last,
        )


class LoginForm(AuthenticationForm):
    username = forms.CharField(label="Username or email", widget=forms.TextInput(attrs={"autofocus": True, "autocomplete": "username"}))


class CheckoutForm(forms.Form):
    full_name = forms.CharField(max_length=150)
    phone = forms.CharField(max_length=20, validators=[RegexValidator(r"^[0-9+\-\s()]{7,20}$", "Enter a valid phone number.")])
    address = forms.CharField(max_length=255, label="Delivery address")
    city = forms.CharField(max_length=80)
    postal_code = forms.CharField(max_length=12, label="Postal code")
