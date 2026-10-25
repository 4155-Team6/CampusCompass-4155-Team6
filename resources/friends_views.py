"""Friends page (Phase 14 Task 8, Group B).

Request/accept/decline/remove all go through ``resources.friends``; this
module only renders the page and turns a ``ValidationError`` into an
on-page message.
"""

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST, require_safe

from .events import friends_studying_now
from .friends import (
    accept_friendship,
    decline_friendship,
    remove_friendship,
    request_friendship,
)
from .list_search import clean_query, matches
from .models import Friendship

User = get_user_model()


def _error_message(error: ValidationError) -> str:
    return " ".join(error.messages)


@login_required
@require_safe
def friends_page(request):
    user = request.user
    query = request.GET.get("q", "").strip()
    results = []
    if query:
        results = list(
            User.objects.filter(username__icontains=query)
            .select_related("profile_details")
            .exclude(pk=user.pk)
            .order_by("username")[:20]
        )

    incoming = (
        Friendship.objects.filter(addressee=user, status=Friendship.Status.PENDING)
        .select_related("requester", "requester__profile_details")
        .order_by("-created_at")
    )
    outgoing = (
        Friendship.objects.filter(requester=user, status=Friendship.Status.PENDING)
        .select_related("addressee", "addressee__profile_details")
        .order_by("-created_at")
    )
    friend_rows = Friendship.objects.filter(
        Q(requester=user) | Q(addressee=user),
        status=Friendship.Status.ACCEPTED,
    ).select_related(
        "requester", "requester__profile_details", "addressee", "addressee__profile_details"
    )
    friends = []
    for row in friend_rows:
        other = row.addressee if row.requester_id == user.pk else row.requester
        friends.append(other)
    friends.sort(key=lambda person: person.username.lower())
    # ?f= narrows the friends list (Find students keeps its own ?q=): every word in a name or username.
    friend_query = clean_query(request.GET.get("f"))
    shown = [
        person
        for person in friends
        if matches(friend_query, person.username, person.first_name, person.last_name)
    ]
    # "Studying now" first (Phase 20a): each friend with a study session in progress, then the rest.
    studying = friends_studying_now(person.pk for person in friends)
    studying_now = [{"person": p, "event": studying[p.pk]} for p in shown if p.pk in studying]
    not_studying = [{"person": p} for p in shown if p.pk not in studying]

    return render(
        request,
        "resources/friends.html",
        {
            "query": query,
            "results": results,
            "incoming": incoming,
            "outgoing": outgoing,
            "friends": friends,
            "friend_query": friend_query,
            "friends_shown": len(shown),
            "studying_now": studying_now,
            "not_studying": not_studying,
        },
    )


@login_required
@require_POST
def friend_request(request):
    username = request.POST.get("username", "").strip()
    other = User.objects.filter(username=username).first()
    if other is None:
        messages.error(request, "No student with that username.")
        return redirect("friends")
    try:
        request_friendship(requester=request.user, addressee=other)
    except ValidationError as error:
        messages.error(request, _error_message(error))
    else:
        messages.success(request, f"Friend request sent to {other.username}.")
    return redirect("friends")


@login_required
@require_POST
def friend_accept(request, user_id):
    other = get_object_or_404(User, pk=user_id)
    try:
        accept_friendship(actor=request.user, other=other)
    except ValidationError as error:
        messages.error(request, _error_message(error))
    else:
        messages.success(request, f"You and {other.username} are now friends.")
    return redirect("friends")


@login_required
@require_POST
def friend_decline(request, user_id):
    other = get_object_or_404(User, pk=user_id)
    try:
        decline_friendship(actor=request.user, other=other)
    except ValidationError as error:
        messages.error(request, _error_message(error))
    else:
        messages.success(request, "Request declined.")
    return redirect("friends")


@login_required
@require_POST
def friend_remove(request, user_id):
    other = get_object_or_404(User, pk=user_id)
    try:
        remove_friendship(actor=request.user, other=other)
    except ValidationError as error:
        messages.error(request, _error_message(error))
    else:
        messages.success(request, f"{other.username} was removed from your friends.")
    return redirect("friends")
