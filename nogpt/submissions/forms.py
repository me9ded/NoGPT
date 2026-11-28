from django import forms

from .models import Language, Submission

CODE_WIDGET_ATTRS = {
    "rows": 16,
    "spellcheck": "false",
    "autocapitalize": "off",
    "autocomplete": "off",
    "class": "code-input",
}


class SubmissionForm(forms.ModelForm):
    class Meta:
        model = Submission
        fields = ["title", "language", "kind", "code"]
        widgets = {"code": forms.Textarea(attrs=CODE_WIDGET_ATTRS)}
        help_texts = {
            "kind": "Reference code is what you compare against, for example ChatGPT output.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Leading/trailing whitespace is significant in source code (indentation).
        self.fields["code"].strip = False
        self.fields["language"].queryset = Language.objects.filter(is_active=True)
        self.fields["language"].empty_label = None
