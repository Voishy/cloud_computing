from django.contrib import admin
from django.db.models import QuerySet
from django.http import HttpRequest
from django.template.loader import render_to_string

from voishy.devices.models import Phone
from voishy.practice.report import report

USE = ("nickname", "first_seen", "last_seen", "used_on", "used")


@admin.register(Phone)
class PhoneAdmin(admin.ModelAdmin):
    list_display = ("id", "nickname", "blocked", "daily_limit", "first_seen", "last_seen")
    list_filter = ("blocked", "last_seen")
    search_fields = ("nickname", "=id")
    ordering = ("-last_seen", "-id")
    readonly_fields = (*USE, "report")
    fields = (*USE, "daily_limit", "blocked", "report")
    actions = ("block", "unblock")

    @admin.display(description="Report")
    def report(self, phone: Phone) -> str:
        return render_to_string("practice/report.html", report(phone))

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def save_model(self, request: HttpRequest, obj: Phone, form, change: bool) -> None:
        # Only these: the app may use the phone at the same moment.
        obj.save(update_fields=form.changed_data)

    @admin.action(description="Block the selected phones")
    def block(self, request: HttpRequest, phones: QuerySet[Phone]) -> None:
        self._set_blocked(request, phones, True)

    @admin.action(description="Unblock the selected phones")
    def unblock(self, request: HttpRequest, phones: QuerySet[Phone]) -> None:
        self._set_blocked(request, phones, False)

    def _set_blocked(self, request: HttpRequest, phones: QuerySet[Phone], blocked: bool) -> None:
        for phone in phones.exclude(blocked=blocked):
            phone.blocked = blocked
            phone.save(update_fields=["blocked"])
            self.log_change(request, phone, "Blocked." if blocked else "Unblocked.")
