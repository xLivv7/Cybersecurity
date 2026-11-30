"""Typed audit filters; identities also include immutable historical snapshots."""

from datetime import date

from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Min

from .catalog import Action, Result
from .models import AuditEvent


def identity_choices(field):
    users = dict(get_user_model().objects.values_list("pk", "username"))
    for row in (
        AuditEvent.objects.filter(**{f"{field}_id__isnull": False})
        .values(f"{field}_id")
        .annotate(label=Min(f"{field}_label"))
        .order_by(f"{field}_id")
    ):
        users.setdefault(row[f"{field}_id"], row["label"])
    return [
        ("", "Wszyscy"),
        *[(pk, f"{label} (ID {pk})") for pk, label in sorted(users.items())],
    ]


class AuditFilterForm(forms.Form):
    event_id = forms.IntegerField(
        label="ID wpisu",
        required=False,
        min_value=1,
        max_value=2**63 - 1,
        help_text="Opcjonalnie: jeden konkretny wpis dziennika.",
    )
    actor = forms.TypedChoiceField(
        label="Wykonawca",
        required=False,
        coerce=int,
        empty_value=None,
        help_text="Osoba, która wykonała operację.",
    )
    target = forms.TypedChoiceField(
        label="Konto docelowe",
        required=False,
        coerce=int,
        empty_value=None,
        help_text="Konto, którego dotyczy operacja.",
    )
    from_date = forms.DateField(
        label="Od dnia (UTC)",
        required=False,
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )
    through_date = forms.DateField(
        label="Do dnia włącznie (UTC)",
        required=False,
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(
            format="%Y-%m-%d", attrs={"type": "date", "max": "9999-12-30"}
        ),
    )
    action = forms.ChoiceField(
        label="Typ zdarzenia",
        required=False,
        choices=[("", "Wszystkie typy"), *Action.choices],
    )
    result = forms.ChoiceField(
        label="Wynik",
        required=False,
        choices=[("", "Wszystkie wyniki"), *Result.choices],
    )
    snapshot = forms.CharField(
        required=False, max_length=2048, widget=forms.HiddenInput
    )
    page = forms.IntegerField(
        required=False, min_value=1, max_value=2**31 - 1, widget=forms.HiddenInput
    )

    def __init__(self, data=None, *args, **kwargs):
        super().__init__(data, *args, **kwargs)
        self.fields["actor"].choices = identity_choices("actor")
        self.fields["target"].choices = identity_choices("target")
        self.duplicate_fields = bool(
            hasattr(data, "getlist")
            and any(len(data.getlist(name)) > 1 for name in self.fields)
        )

    def clean(self):
        values = super().clean()
        if self.duplicate_fields:
            raise forms.ValidationError(
                "Każdy parametr filtra może wystąpić tylko raz."
            )
        start, end = values.get("from_date"), values.get("through_date")
        if start and end and start > end:
            self.add_error(
                "through_date", "Koniec zakresu nie może poprzedzać początku."
            )
        if end and end >= date.max:
            self.add_error("through_date", "Ostatni obsługiwany dzień to 9999-12-30.")
        return values


class AlertPageForm(forms.Form):
    snapshot = forms.CharField(
        required=False, max_length=2048, widget=forms.HiddenInput
    )
    page = forms.IntegerField(
        required=False, min_value=1, max_value=2**31 - 1, widget=forms.HiddenInput
    )

    def clean(self):
        values = super().clean()
        if hasattr(self.data, "getlist") and any(
            len(self.data.getlist(name)) > 1 for name in self.fields
        ):
            raise forms.ValidationError("Każdy parametr listy może wystąpić tylko raz.")
        return values
