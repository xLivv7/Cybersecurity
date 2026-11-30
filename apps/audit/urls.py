from django.urls import path

from .views import journal_export, journal_list

app_name = "audit"
urlpatterns = [
    path("", journal_list, name="list"),
    path("export/", journal_export, name="export"),
]
