from django import forms
from django.core.exceptions import ValidationError

from submissions.forms import CODE_WIDGET_ATTRS
from submissions.models import Language, Submission, validate_code


class PasteComparisonForm(forms.Form):
    """Paste reference code and the code to check; both are saved as submissions."""

    language = forms.ModelChoiceField(queryset=Language.objects.none(), empty_label=None)
    reference_title = forms.CharField(max_length=200, initial="Reference code")
    reference_code = forms.CharField(
        label="Reference code",
        help_text="For example, code you generated with an AI assistant.",
        widget=forms.Textarea(attrs=CODE_WIDGET_ATTRS),
        strip=False,
        validators=[validate_code],
    )
    candidate_title = forms.CharField(max_length=200, initial="Code to check")
    candidate_code = forms.CharField(
        label="Code to check",
        widget=forms.Textarea(attrs=CODE_WIDGET_ATTRS),
        strip=False,
        validators=[validate_code],
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["language"].queryset = Language.objects.filter(is_active=True)


class ExistingComparisonForm(forms.Form):
    """Pick two of the user's saved submissions."""

    submission_a = forms.ModelChoiceField(
        label="Reference submission", queryset=Submission.objects.none()
    )
    submission_b = forms.ModelChoiceField(
        label="Submission to check", queryset=Submission.objects.none()
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        # Only the user's own submissions are valid choices; anything else is
        # rejected by ModelChoiceField as an invalid choice.
        owned = Submission.objects.owned_by(user).select_related("language")
        for name in ("submission_a", "submission_b"):
            self.fields[name].queryset = owned
            self.fields[name].label_from_instance = lambda s: f"{s.title} ({s.language.name}, #{s.pk})"

    def clean(self):
        cleaned = super().clean()
        a, b = cleaned.get("submission_a"), cleaned.get("submission_b")
        if a and b:
            if a.pk == b.pk:
                raise ValidationError("Choose two different submissions.")
            if a.language_id != b.language_id:
                raise ValidationError("Both submissions must use the same language.")
        return cleaned
