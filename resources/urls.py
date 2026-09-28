from django.urls import path

from resources import views

urlpatterns = [
    path("clubs/register/", views.register_club_view, name="club_register"),
]
