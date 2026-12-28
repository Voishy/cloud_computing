from django.contrib.admin import AdminSite
from django.contrib.admin.forms import AdminAuthenticationForm


class SignIn(AdminAuthenticationForm):
    def clean_username(self) -> str:
        """The lock counts for each email as typed, so other capitals must not be a new one."""
        return self.cleaned_data["username"].strip().lower()


class Dashboard(AdminSite):
    site_title = site_header = "Voishy"
    index_title = "Dashboard"
    login_form = SignIn
