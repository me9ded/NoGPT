from django.contrib import admin

from .models import Language, Submission


@admin.register(Language)
class LanguageAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "is_active"]
    list_editable = ["is_active"]


@admin.register(Submission)
class SubmissionAdmin(admin.ModelAdmin):
    list_display = ["title", "owner", "language", "kind", "created_at"]
    list_filter = ["language", "kind"]
    search_fields = ["title", "owner__email"]
    readonly_fields = ["sha256", "created_at", "updated_at"]
    raw_id_fields = ["owner"]
