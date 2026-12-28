from django.contrib import admin
from django.db.models import Model
from django.http import HttpRequest

from voishy.practice.models import DailyTotal, WeeklyWordTotal


class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Model | None = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Model | None = None) -> bool:
        return False


@admin.register(DailyTotal)
class DailyTotalAdmin(ReadOnly):
    list_display = ("day", "model", "phones", "new_phones", "practices", "average")
    ordering = ("-day", "model")


@admin.register(WeeklyWordTotal)
class WeeklyWordTotalAdmin(ReadOnly):
    list_display = ("week", "word", "times", "average", "model")
    search_fields = ("word",)
    ordering = ("-week", "average")
