from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class EmailBackend(ModelBackend):
    """Lets users log in with their email instead of a username."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None or password is None:
            return None
        User = get_user_model()
        try:
            # Django's login form calls the field username, but it holds the email here.
            user = User.objects.get(email__iexact=username)
        except (User.DoesNotExist, User.MultipleObjectsReturned):
            # No account, or two accounts whose emails only differ in capitals
            # (possible if one was made in the admin). Either way, don't guess.
            User().set_password(password)  # same timing whether or not the email exists
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None