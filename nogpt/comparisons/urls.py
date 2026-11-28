from django.urls import path

from . import views

app_name = "comparisons"

urlpatterns = [
    path("", views.ComparisonListView.as_view(), name="list"),
    path("new/", views.ComparisonCreateView.as_view(), name="create"),
    path("<int:pk>/", views.ComparisonDetailView.as_view(), name="detail"),
    path("<int:pk>/delete/", views.ComparisonDeleteView.as_view(), name="delete"),
]
