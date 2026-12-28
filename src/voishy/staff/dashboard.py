from django.contrib.admin import AdminSite
from django.contrib.admin.forms import AdminAuthenticationForm
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import path

from voishy.practice.overview import overview


class SignIn(AdminAuthenticationForm):
    def clean_username(self) -> str:
        """The lock counts for each email as typed, so other capitals must not be a new one."""
        return self.cleaned_data["username"].strip().lower()


class Dashboard(AdminSite):
    site_title = site_header = "Voishy"
    index_title = "Dashboard"
    login_form = SignIn
    index_template = "staff/index.html"

    def get_urls(self) -> list:
        return [
            path("overview/", self.admin_view(self.overview), name="overview"),
            *super().get_urls(),
        ]

    def overview(self, request: HttpRequest) -> HttpResponse:
        context = self.each_context(request) | {"title": "Overview"} | overview()
        return render(request, "staff/overview.html", context)
