from django.contrib import admin
from django.db.models import Model
from django.http import HttpRequest

from voishy.practice.models import DailyTotal, WeeklyWordTotal


class ReadOnly(admin.ModelAdmin):
    @admin.display(description="average score", ordering="average")
    def average_score(self, total: DailyTotal | WeeklyWordTotal) -> str | None:
        return None if total.average is None else f"{total.average:.1f}"

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Model | None = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Model | None = None) -> bool:
        return False


@admin.register(DailyTotal)
class DailyTotalAdmin(ReadOnly):
    list_display = ("day", "of", "phones", "new_phones", "practices", "average_score")
    ordering = ("-day", "model")

    @admin.display(description="model")
    def of(self, total: DailyTotal) -> str:
        return total.model or "all models"


@admin.register(WeeklyWordTotal)
class WeeklyWordTotalAdmin(ReadOnly):
    list_display = ("week", "word", "phones", "times", "average_score", "model")
    search_fields = ("word",)
    ordering = ("-week", "average")
