from django.contrib.auth import views as auth_views
from django.urls import path

from resources import club_pages, student_views, views

urlpatterns = [
    path("clubs/register/", views.register_club_view, name="club_register"),
    path("api/near-me/", views.near_me, name="near_me"),
    # Phase 5A (Group B): accounts, nav tabs, place pages, reports, clubs.
    # Sign-in lives at Django's default LOGIN_URL, so @login_required needs
    # no settings change. LoginView keeps Django's own check that ignores an
    # off-site ?next=. LogoutView is POST-only in Django 5.
    path(
        "accounts/login/",
        auth_views.LoginView.as_view(
            template_name="registration/login.html",
            next_page="map",
            redirect_authenticated_user=True,
        ),
        name="login",
    ),
    path("accounts/logout/", auth_views.LogoutView.as_view(next_page="map"), name="logout"),
    path("events/", student_views.events_placeholder, name="events"),
    path("saved/", student_views.saved_placeholder, name="saved"),
    path("profile/", student_views.profile, name="profile"),
    path("buildings/<int:pk>/", student_views.building_detail, name="building_detail"),
    path("resources/<int:pk>/", student_views.resource_detail, name="resource_detail"),
    path(
        "report/<str:target_type>/<int:target_id>/",
        student_views.report_problem,
        name="report_problem",
    ),
    path("clubs/", club_pages.club_list, name="club_list"),
    path("clubs/<int:pk>/", club_pages.club_detail, name="club_detail"),
    # Phase 6-UI shells (Group B): read-only pages with every membership
    # action disabled until Group D's functions exist. GET/HEAD only.
    path("clubs/<int:pk>/members/", club_pages.club_members, name="club_members"),
    path("clubs/<int:pk>/transfer/", club_pages.club_transfer, name="club_transfer"),
    path("clubs/<int:pk>/leave/", club_pages.club_leave, name="club_leave"),
]
