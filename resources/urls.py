from django.urls import path

from resources import views

urlpatterns = [
    path("clubs/register/", views.register_club_view, name="club_register"),
    path("clubs/<int:club_id>/", views.club_detail, name="club_detail"),
    path("clubs/<int:club_id>/join/", views.club_join, name="club_join"),
    path("clubs/<int:club_id>/leave/", views.club_leave, name="club_leave"),
    path("clubs/<int:club_id>/members/add/", views.club_add_member, name="club_add_member"),
    path(
        "clubs/<int:club_id>/members/<int:user_id>/approve/",
        views.club_approve_member,
        name="club_approve_member",
    ),
    path(
        "clubs/<int:club_id>/members/<int:user_id>/remove/",
        views.club_remove_member,
        name="club_remove_member",
    ),
    path("reports/new/", views.submit_report, name="report_new"),
]
