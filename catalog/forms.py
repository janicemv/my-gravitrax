from django import forms
from django.utils.translation import gettext_lazy as _

from .models import MAX_SETS_OWNED, Line


class QuantityForm(forms.Form):
    quantity = forms.IntegerField(min_value=0, max_value=MAX_SETS_OWNED)


class FavoriteForm(forms.Form):
    favorite = forms.TypedChoiceField(choices=[("1", ""), ("0", "")], coerce=lambda value: value == "1")


class SetFilterForm(forms.Form):
    q = forms.CharField(required=False, max_length=80)
    line = forms.ChoiceField(required=False, choices=[("", _("All lines")), *Line.choices])
    owned = forms.BooleanField(required=False)


class TrackFilterForm(forms.Form):
    SORTS = [
        ("", _("Spreadsheet order")),
        ("missing", _("Fewest pieces missing")),
        ("small", _("Smallest first")),
        ("big", _("Largest first")),
    ]
    LINES = [
        ("", _("All lines")),
        ("core", _("Core only")),
        ("pro", _("With PRO")),
        ("power", _("With POWER")),
        ("skytrax", _("With Skytrax")),
    ]

    q = forms.CharField(required=False, max_length=80)
    buildable = forms.BooleanField(required=False)
    favorites = forms.BooleanField(required=False)
    line = forms.ChoiceField(required=False, choices=LINES)
    sort = forms.ChoiceField(required=False, choices=SORTS)


def filters_from(form):
    """Valid filters only. A bad value in the address is dropped, not shown as an error."""
    form.is_valid()
    return {name: form.cleaned_data.get(name) or "" for name in form.fields}
