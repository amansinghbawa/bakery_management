from rest_framework.generics import CreateAPIView, RetrieveUpdateAPIView
from rest_framework.permissions import AllowAny
from rest_framework_simplejwt.views import TokenObtainPairView

from accounts.permissions import Code, HasCodes
from accounts.serializers import LoginSerializer, RegisterSerializer, UserSerializer


class RegisterView(CreateAPIView):
    """Creates a CUSTOMER account. The customer can log in straight away."""

    serializer_class = RegisterSerializer
    authentication_classes = []
    permission_classes = [AllowAny]


class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer
    authentication_classes = []


class MeView(RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [HasCodes]
    http_method_names = ["get", "patch", "head", "options"]
    required_codes = {
        "get": [Code.USERS_VIEW_SELF],
        "patch": [Code.USERS_VIEW_SELF],
    }

    def get_object(self):
        return self.request.user
