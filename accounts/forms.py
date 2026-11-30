from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm


class SignUpForm(UserCreationForm):
    """Sign-up form: username, email, and password (entered twice)."""
    email = forms.EmailField(required=True)

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "email")

    def clean_email(self):
        # Emails must be unique (S9.1), ignoring capital letters.
        email = self.cleaned_data["email"].lower()
        if get_user_model().objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email


class EmailLoginForm(AuthenticationForm):
    """Login form where users type their email instead of a username."""
    username = forms.EmailField(label="Email")
    error_messages = {
        "invalid_login": "Wrong email or password.",  # never says which one (S9.2)
        "inactive": "This account is inactive.",
    }