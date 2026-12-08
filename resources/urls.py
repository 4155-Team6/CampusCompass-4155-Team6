from django.urls import path

from resources import (
    about_page,
    activity_views,
    attendee_pages,
    calendar_views,
    club_announcement_views,
    club_pages,
    email_settings,
    event_views,
    feed_views,
    friends_views,
    notification_api,
    pwa,
    report_views,
    room_views,
    student_views,
    views,
)

urlpatterns = [
    path("about/", about_page.about, name="about"),
    path("clubs/register/", views.register_club_view, name="club_register"),
    path("api/near-me/", views.near_me, name="near_me"),
    path("api/tips/feed/", feed_views.tips_feed_view, name="tips_feed"),
    path(
        "api/notifications/summary/",
        notification_api.notifications_summary,
        name="notifications_summary",
    ),
    # Phase 5A (Group B): nav tabs, place pages, clubs browse. Sign-in and
    # sign-out are Group D's StudentLoginView / LogoutView, wired in
    # campus_compass/urls.py; Group B supplies registration/login.html.
    path("events/", event_views.events_list, name="events"),
    path("events/mine/", event_views.my_events, name="my_events"),
    path("study/", event_views.study_list, name="study"),
    path("study/suggest/", event_views.study_suggest, name="study_suggest"),
    path("study/new/", event_views.session_create, name="session_create"),
    path("friends/", friends_views.friends_page, name="friends"),
    path("friends/request/", friends_views.friend_request, name="friend_request"),
    path("friends/<int:user_id>/accept/", friends_views.friend_accept, name="friend_accept"),
    path("friends/<int:user_id>/decline/", friends_views.friend_decline, name="friend_decline"),
    path("friends/<int:user_id>/remove/", friends_views.friend_remove, name="friend_remove"),
    path("events/<int:pk>/", event_views.event_detail, name="event_detail"),
    path("events/<int:pk>/calendar.ics", calendar_views.event_ics_download, name="event_ics"),
    path("cal/<str:token>.ics", calendar_views.calendar_feed_download, name="calendar_feed"),
    path("events/<int:pk>/register/", event_views.event_register, name="event_register"),
    path("events/<int:pk>/unregister/", event_views.event_unregister, name="event_unregister"),
    path("events/<int:pk>/invite/", event_views.event_invite, name="event_invite"),
    path(
        "events/<int:pk>/invite/accept/",
        event_views.event_invite_accept,
        name="event_invite_accept",
    ),
    path(
        "events/<int:pk>/invite/decline/",
        event_views.event_invite_decline,
        name="event_invite_decline",
    ),
    path("events/<int:pk>/edit/", event_views.event_edit, name="event_edit"),
    path("events/<int:pk>/cancel/", event_views.event_cancel, name="event_cancel"),
    path("events/<int:pk>/reactivate/", event_views.event_reactivate, name="event_reactivate"),
    path(
        "events/<int:pk>/attendees/<int:user_id>/remove/",
        event_views.event_attendee_remove,
        name="event_attendee_remove",
    ),
    path(
        "events/<int:pk>/attendees/<int:user_id>/admit/",
        event_views.event_attendee_admit,
        name="event_attendee_admit",
    ),
    path("events/<int:pk>/attendees/", attendee_pages.event_attendees, name="event_attendees"),
    path(
        "events/<int:pk>/attendees/<int:user_id>/<str:action>/confirm/",
        attendee_pages.event_attendee_confirm,
        name="event_attendee_confirm",
    ),
    path("events/new/", event_views.event_create_pick, name="event_create_pick"),
    path("clubs/<int:club_id>/events/new/", event_views.event_create, name="event_create"),
    path("saved/", student_views.saved_view, name="saved"),
    path("reports/suggest/", report_views.report_suggest, name="report_suggest"),
    path("reports/<int:pk>/voice/", report_views.report_voice, name="report_voice"),
    path("profile/", student_views.profile, name="profile"),
    path("profile/edit/", student_views.profile_edit, name="profile_edit"),
    path("profile/clubs/", student_views.my_clubs_page, name="my_clubs"),
    path("profile/reports/", report_views.my_reports, name="my_reports"),
    path("reports/mine/updates/", report_views.my_report_updates, name="my_report_updates"),
    path("reports/<int:pk>/reopen/", report_views.report_reopen, name="report_reopen"),
    path("profile/email/", email_settings.email_settings, name="email_settings"),
    path(
        "profile/email/calendar-link/create/",
        email_settings.calendar_link_create,
        name="calendar_link_create",
    ),
    path(
        "profile/email/calendar-link/new/",
        email_settings.calendar_link_regenerate,
        name="calendar_link_regenerate",
    ),
    path("buildings/<int:pk>/", student_views.building_detail, name="building_detail"),
    # Phase 16: booking a study room. Rooms are made in the admin only; there is no create or
    # edit page for students.
    path("rooms/<int:pk>/book/", room_views.room_book, name="room_book"),
    path("rooms/bookings/<int:pk>/move/", room_views.room_booking_move, name="room_booking_move"),
    path(
        "rooms/bookings/<int:pk>/cancel/",
        room_views.room_booking_cancel,
        name="room_booking_cancel",
    ),
    path("profile/rooms/", room_views.my_room_bookings, name="my_room_bookings"),
    path("resources/<int:pk>/", student_views.resource_detail, name="resource_detail"),
    path("resources/<int:pk>/tip/", student_views.submit_tip, name="submit_tip"),
    # Phase 10 task 7 (Group B): buildings take tips too, and every tip
    # takes Confirm/Resolved votes through Group A's cast_vote.
    path("buildings/<int:pk>/tip/", student_views.submit_building_tip, name="submit_building_tip"),
    path("tips/<int:pk>/vote/", student_views.tip_vote, name="tip_vote"),
    # Phase 5B task 4 (Group A/B): the favourite star on building/resource
    # pages, one POST route for both target kinds (parking stays 404 — Q12).
    path("favorites/toggle/", student_views.favorite_toggle, name="favorite_toggle"),
    path("clubs/", club_pages.club_list, name="club_list"),
    # Group D's club page and membership actions. Group B's club_detail.html
    # renders the page, with a Manage section that posts to these routes.
    path("clubs/<int:club_id>/", views.club_detail, name="club_detail"),
    # Announcements: the officers' Manage page (also where a new one is posted), the actions on one
    # post, and a member's report of one (club_announcement_views.py).
    path(
        "clubs/<int:club_id>/announcements/",
        club_announcement_views.club_announcements_manage,
        name="club_announcements_manage",
    ),
    path(
        "clubs/<int:club_id>/announcements/<int:pk>/report/",
        club_announcement_views.club_announcement_report,
        name="club_announcement_report",
    ),
    path(
        "clubs/<int:club_id>/announcements/<int:pk>/<str:action>/",
        club_announcement_views.club_announcement_action,
        name="club_announcement_action",
    ),
    path("clubs/<int:club_id>/info/", views.club_edit_info, name="club_edit_info"),
    path("clubs/<int:club_id>/join/", views.club_join, name="club_join"),
    path("clubs/<int:club_id>/leave/", views.club_leave, name="club_leave"),
    path(
        "clubs/<int:club_id>/members/invite/", views.club_invite_member, name="club_invite_member"
    ),
    path(
        "clubs/<int:club_id>/invites/<int:invite_id>/accept/",
        views.club_invite_accept,
        name="club_invite_accept",
    ),
    path(
        "clubs/<int:club_id>/invites/<int:invite_id>/decline/",
        views.club_invite_decline,
        name="club_invite_decline",
    ),
    path(
        "clubs/<int:club_id>/invites/<int:invite_id>/cancel/",
        views.club_invite_cancel,
        name="club_invite_cancel",
    ),
    path(
        "clubs/<int:club_id>/members/<int:user_id>/approve/",
        views.club_approve_member,
        name="club_approve_member",
    ),
    path(
        "clubs/<int:club_id>/members/<int:user_id>/decline/",
        views.club_decline_member,
        name="club_decline_member",
    ),
    path(
        "clubs/<int:club_id>/members/<int:user_id>/remove/",
        views.club_remove_member,
        name="club_remove_member",
    ),
    # Group D's report form, rendered with Group B's report_form.html.
    path("reports/new/", views.submit_report, name="report_new"),
    # Phase 6 (Group B) helper pages around Group D's club views. GET/HEAD
    # only: the members page redirects to the club page's Manage section,
    # transfer is a disabled shell until Group D adds transfer_presidency,
    # and the leave confirm page posts to Group D's club_leave.
    path("clubs/<int:club_id>/members/", club_pages.club_members, name="club_members"),
    path("clubs/<int:club_id>/transfer/", club_pages.club_transfer, name="club_transfer"),
    path(
        "clubs/<int:club_id>/transfer/submit/",
        views.club_transfer_submit,
        name="club_transfer_submit",
    ),
    path(
        "clubs/<int:club_id>/nomination/accept/",
        views.club_accept_nomination,
        name="club_accept_nomination",
    ),
    path(
        "clubs/<int:club_id>/nomination/pass/",
        views.club_pass_nomination,
        name="club_pass_nomination",
    ),
    path(
        "clubs/<int:club_id>/leave/confirm/",
        club_pages.club_leave_confirm,
        name="club_leave_confirm",
    ),
    # Phase 5 shell (Group B): the bell's page, a placeholder until Group A's
    # Notification model exists.
    path("notifications/", student_views.notifications_view, name="notifications"),
    path(
        "notifications/activity/<int:event_id>/",
        activity_views.activity_group,
        name="activity_group",
    ),
    path(
        "notifications/read/",
        student_views.notifications_mark_read,
        name="notifications_mark_read",
    ),
    # Phase 3 task 9 (Group B): installable PWA. Served from the site root so
    # the service worker's scope is the whole site.
    path("manifest.webmanifest", pwa.manifest, name="pwa_manifest"),
    path("sw.js", pwa.service_worker, name="service_worker"),
]
