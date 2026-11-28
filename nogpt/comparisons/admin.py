from django.contrib import admin

from .models import Comparison, ComparisonResult, SimilarityMetric


class SimilarityMetricInline(admin.TabularInline):
    model = SimilarityMetric
    extra = 0
    fields = ["name", "score", "weight", "available"]
    readonly_fields = fields
    can_delete = False


@admin.register(Comparison)
class ComparisonAdmin(admin.ModelAdmin):
    list_display = ["id", "owner", "submission_a", "submission_b", "status", "created_at"]
    list_filter = ["status"]
    search_fields = ["owner__email", "submission_a__title", "submission_b__title"]
    raw_id_fields = ["owner", "submission_a", "submission_b"]
    readonly_fields = ["engine_version", "created_at", "completed_at"]


@admin.register(ComparisonResult)
class ComparisonResultAdmin(admin.ModelAdmin):
    list_display = ["comparison", "classification", "overall_score", "created_at"]
    list_filter = ["classification"]
    readonly_fields = ["comparison", "overall_score", "classification", "created_at"]
    exclude = ["diff", "matches"]
    inlines = [SimilarityMetricInline]
