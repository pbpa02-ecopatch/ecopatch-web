from django.urls import path

from . import views
from . import api_views

app_name = "garden_journal"

urlpatterns = [
    # Web views (HTML)
    path("", views.journal_list, name="list"),
    path("plant/<path:plant_name>/", views.plant_journal_history, name="plant_history"),
    path("create/", views.journal_create, name="create"),
    path("<int:pk>/", views.journal_detail, name="detail"),
    path("<int:pk>/edit/", views.journal_edit, name="edit"),
    path("<int:pk>/delete/", views.journal_delete, name="delete"),
    path("<int:pk>/upload-photo/", views.journal_quick_upload_photo, name="upload_photo"),
    path("filter/", views.journal_filter_ajax, name="filter_ajax"),

    # REST API endpoints untuk Mobile Flutter (Django REST Framework)
    path("api/", api_views.GardenJournalListCreateAPIView.as_view(), name="api_list_create"),
    path("api/books/", api_views.garden_journal_plant_books_api, name="api_plant_books"),
    path("api/<int:pk>/", api_views.GardenJournalDetailAPIView.as_view(), name="api_detail"),
]
