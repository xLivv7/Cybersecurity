from django.urls import path

from .views import journal_list

app_name = "audit"
urlpatterns = [path("", journal_list, name="list")]
