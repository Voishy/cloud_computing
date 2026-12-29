from django.contrib import admin
from django.contrib.auth.models import Group

admin.site.unregister(Group)  # there is one admin, so nothing to group
