from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView

from comparisons.models import Comparison

from .forms import SubmissionForm
from .models import Submission


class OwnedSubmissionMixin(LoginRequiredMixin):
    """Restricts every queryset to the current user's submissions (others get 404)."""

    def get_queryset(self):
        return Submission.objects.owned_by(self.request.user).select_related("language")


class SubmissionListView(OwnedSubmissionMixin, ListView):
    template_name = "submissions/list.html"
    context_object_name = "submissions"
    paginate_by = 20


class SubmissionCreateView(LoginRequiredMixin, CreateView):
    form_class = SubmissionForm
    template_name = "submissions/form.html"

    def form_valid(self, form):
        form.instance.owner = self.request.user
        messages.success(self.request, "Submission saved.")
        return super().form_valid(form)


class SubmissionDetailView(OwnedSubmissionMixin, DetailView):
    template_name = "submissions/detail.html"
    context_object_name = "submission"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        submission = self.object
        context["comparisons"] = (
            Comparison.objects.owned_by(self.request.user)
            .filter(Q(submission_a=submission) | Q(submission_b=submission))
            .select_related("submission_a", "submission_b", "result")[:20]
        )
        return context


class SubmissionDeleteView(OwnedSubmissionMixin, DeleteView):
    template_name = "submissions/confirm_delete.html"
    context_object_name = "submission"
    success_url = reverse_lazy("submissions:list")

    def form_valid(self, form):
        messages.success(self.request, "Submission deleted.")
        return super().form_valid(form)
