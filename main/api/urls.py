from django.urls import path

from . import views

# Dipasang di /api/auth/ lewat ecopatch_project/api_urls.py
urlpatterns = [
    path('register/', views.RegisterView.as_view(), name='api_register'),  # POST: username, email, password -> token
    path('login/', views.LoginView.as_view(), name='api_login'),  # POST: username, password -> token
    path('google/', views.GoogleLoginView.as_view(), name='api_google'),  # POST: id_token Google -> token
    path('logout/', views.LogoutView.as_view(), name='api_logout'),  # POST (token): hapus token
    path('me/', views.MeView.as_view(), name='api_me'),  # GET / PATCH (token): user + profil
]
