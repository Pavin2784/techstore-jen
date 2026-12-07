from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend

UserModel = get_user_model()


class EmailOrUsernameBackend(ModelBackend):
    """Let people log in with either their username or their email address."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            username = kwargs.get(UserModel.USERNAME_FIELD)
        if username is None or password is None:
            return None
        username = username.strip()
        lookup = {"email__iexact": username} if "@" in username else {"username__iexact": username}
        user = UserModel.objects.filter(**lookup).order_by("id").first()
        if user is None:
            UserModel().set_password(password)  # keeps timing similar for unknown users
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
