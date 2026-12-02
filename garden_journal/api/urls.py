from django.urls import path

from garden_journal import api_views

urlpatterns = [
    path("journals/", api_views.GardenJournalListCreateAPIView.as_view(), name="api_journal_list_create"),
    path("journals/books/", api_views.garden_journal_plant_books_api, name="api_journal_books"),
    path("journals/<int:pk>/", api_views.GardenJournalDetailAPIView.as_view(), name="api_journal_detail"),
]
