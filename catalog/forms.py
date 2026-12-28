from django import forms

from .models import MAX_SETS_OWNED, Line


class QuantityForm(forms.Form):
    quantity = forms.IntegerField(min_value=0, max_value=MAX_SETS_OWNED)


class SetFilterForm(forms.Form):
    q = forms.CharField(required=False, max_length=80)
    line = forms.ChoiceField(required=False, choices=[("", "Todas"), *Line.choices])
    owned = forms.BooleanField(required=False)


class TrackFilterForm(forms.Form):
    SORTS = [("", "Ordem da planilha"), ("missing", "Faltam menos peças"), ("small", "Menores primeiro"), ("big", "Maiores primeiro")]
    LINES = [("", "Todas as linhas"), ("core", "Só Core"), ("pro", "Com PRO"), ("power", "Com POWER"), ("skytrax", "Com Skytrax")]

    q = forms.CharField(required=False, max_length=80)
    buildable = forms.BooleanField(required=False)
    line = forms.ChoiceField(required=False, choices=LINES)
    sort = forms.ChoiceField(required=False, choices=SORTS)


def filters_from(form):
    """Valid filters only. A bad value in the address is dropped, not shown as an error."""
    form.is_valid()
    return {name: form.cleaned_data.get(name) or "" for name in form.fields}
