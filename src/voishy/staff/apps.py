from django.apps import AppConfig
from django.contrib.admin.apps import AdminConfig


class StaffConfig(AppConfig):
    name = "voishy.staff"


class DashboardConfig(AdminConfig):
    default_site = "voishy.staff.dashboard.Dashboard"
    default = False
