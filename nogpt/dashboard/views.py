from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.shortcuts import redirect, render

from comparisons.models import Comparison
from submissions.models import Submission


def landing(request):
    if request.user.is_authenticated:
        return redirect("dashboard:home")
    return render(request, "dashboard/landing.html")


@login_required
def home(request):
    submissions = Submission.objects.owned_by(request.user)
    comparisons = Comparison.objects.owned_by(request.user)
    by_status = dict(comparisons.order_by().values_list("status").annotate(n=Count("id")))
    context = {
        "submission_count": submissions.count(),
        "comparison_count": sum(by_status.values()),
        "failed_count": by_status.get(Comparison.Status.FAILED, 0),
        "recent_submissions": submissions.select_related("language")[:5],
        "recent_comparisons": comparisons.select_related("submission_a", "submission_b", "result")[:5],
    }
    return render(request, "dashboard/home.html", context)
