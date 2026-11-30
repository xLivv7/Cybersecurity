from django.urls import path

from .views import alert_list, journal_export, journal_list, journal_verify

app_name = "audit"
urlpatterns = [
    path("", journal_list, name="list"),
    path("export/", journal_export, name="export"),
    path("verify/", journal_verify, name="verify"),
    path("alerts/", alert_list, name="alerts"),
]
