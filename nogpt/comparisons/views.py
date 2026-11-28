from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import DeleteView, DetailView, ListView

from submissions.models import Submission

from . import services
from .engine.diff import MIN_MATCH_TOKENS
from .forms import ExistingComparisonForm, PasteComparisonForm
from .models import Comparison


class OwnedComparisonMixin(LoginRequiredMixin):
    """Restricts every queryset to the current user's comparisons (others get 404)."""

    def get_queryset(self):
        return Comparison.objects.owned_by(self.request.user).select_related(
            "submission_a__language", "submission_b", "result"
        )


class ComparisonListView(OwnedComparisonMixin, ListView):
    template_name = "comparisons/list.html"
    context_object_name = "comparisons"
    paginate_by = 20


class ComparisonCreateView(LoginRequiredMixin, View):
    """Two forms on one page: paste two snippets, or pick two saved submissions."""

    template_name = "comparisons/new.html"

    def _initial_existing(self):
        initial = {}
        for field in ("submission_a", "submission_b"):
            value = self.request.GET.get(field, "")
            if value.isdigit():
                initial[field] = int(value)
        return initial

    def get(self, request):
        existing = ExistingComparisonForm(user=request.user, initial=self._initial_existing())
        mode = "existing" if existing.initial else "paste"
        return self._render(PasteComparisonForm(), existing, mode)

    def post(self, request):
        mode = request.POST.get("mode")
        paste = PasteComparisonForm(request.POST if mode == "paste" else None)
        existing = ExistingComparisonForm(request.POST if mode == "existing" else None, user=request.user)
        form = paste if mode == "paste" else existing if mode == "existing" else None
        if form is None:
            messages.error(request, "Unknown comparison type.")
            return self._render(paste, existing, "paste", status=400)
        if not form.is_valid():
            return self._render(paste, existing, mode, status=400)

        try:
            comparison = self._run(form, mode)
        except ValidationError as exc:
            for message in exc.messages:
                form.add_error(None, message)
            return self._render(paste, existing, mode, status=400)

        if comparison.status == Comparison.Status.FAILED:
            messages.error(request, "The comparison failed. See the details below.")
        else:
            messages.success(request, "Comparison complete.")
        return redirect(comparison)

    def _run(self, form, mode) -> Comparison:
        data = form.cleaned_data
        if mode == "paste":
            return services.compare_snippets(
                owner=self.request.user,
                language=data["language"],
                reference=services.SnippetInput(data["reference_title"], data["reference_code"]),
                candidate=services.SnippetInput(data["candidate_title"], data["candidate_code"]),
            )
        return services.run_comparison(
            owner=self.request.user, submission_a=data["submission_a"], submission_b=data["submission_b"]
        )

    def _render(self, paste, existing, mode, status=200):
        context = {
            "paste_form": paste,
            "existing_form": existing,
            "mode": mode,
            "has_submissions": Submission.objects.owned_by(self.request.user).exists(),
        }
        return render(self.request, self.template_name, context, status=status)


class ComparisonDetailView(OwnedComparisonMixin, DetailView):
    template_name = "comparisons/detail.html"
    context_object_name = "comparison"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        result = getattr(self.object, "result", None)
        context["result"] = result
        context["metrics"] = result.metrics.all() if result else []
        context["min_match_tokens"] = MIN_MATCH_TOKENS
        return context


class ComparisonDeleteView(OwnedComparisonMixin, DeleteView):
    template_name = "comparisons/confirm_delete.html"
    context_object_name = "comparison"
    success_url = reverse_lazy("comparisons:list")

    def form_valid(self, form):
        messages.success(self.request, "Comparison deleted.")
        return super().form_valid(form)
