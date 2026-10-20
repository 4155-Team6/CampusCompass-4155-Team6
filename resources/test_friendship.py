"""Phase 14 Task 1 (Group D): Friendship request, accept, decline, remove."""

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction

from resources.friends import (
    ALREADY_FRIENDS,
    CANNOT_FRIEND_SELF,
    NO_PENDING_REQUEST,
    NOT_FRIENDS,
    NOT_THE_ADDRESSEE,
    accept_friendship,
    are_friends,
    decline_friendship,
    friend_ids_of,
    remove_friendship,
    request_friendship,
)
from resources.models import Friendship, Notification


def _users(*names):
    user_model = get_user_model()
    return [user_model.objects.create_user(username=name) for name in names]


@pytest.mark.django_db
def test_a_request_is_pending_until_accepted():
    alex, blair = _users("alex", "blair")

    row = request_friendship(requester=alex, addressee=blair)

    assert row.status == Friendship.Status.PENDING
    assert row.requester_id == alex.id
    assert row.addressee_id == blair.id
    assert are_friends(alex, blair) is False
    assert are_friends(blair, alex) is False


@pytest.mark.django_db
def test_accepting_a_request_makes_the_friendship_mutual():
    alex, blair = _users("alex", "blair")
    request_friendship(requester=alex, addressee=blair)

    accepted = accept_friendship(actor=blair, other=alex)

    assert accepted.status == Friendship.Status.ACCEPTED
    assert are_friends(alex, blair) is True
    assert are_friends(blair, alex) is True
    assert set(friend_ids_of(alex)) == {blair.id}
    assert set(friend_ids_of(blair)) == {alex.id}


@pytest.mark.django_db
def test_only_the_addressee_can_accept():
    alex, blair = _users("alex", "blair")
    request_friendship(requester=alex, addressee=blair)

    with pytest.raises(ValidationError) as err:
        accept_friendship(actor=alex, other=blair)
    assert NOT_THE_ADDRESSEE in err.value.messages
    assert are_friends(alex, blair) is False


@pytest.mark.django_db
def test_decline_does_not_create_a_friendship():
    alex, blair = _users("alex", "blair")
    request_friendship(requester=alex, addressee=blair)

    declined = decline_friendship(actor=blair, other=alex)

    assert declined.status == Friendship.Status.DECLINED
    assert are_friends(alex, blair) is False


@pytest.mark.django_db
def test_only_the_addressee_can_decline():
    alex, blair = _users("alex", "blair")
    request_friendship(requester=alex, addressee=blair)

    with pytest.raises(ValidationError) as err:
        decline_friendship(actor=alex, other=blair)
    assert NOT_THE_ADDRESSEE in err.value.messages


@pytest.mark.django_db
def test_cannot_friend_yourself():
    alex = _users("alex")[0]
    with pytest.raises(ValidationError) as err:
        request_friendship(requester=alex, addressee=alex)
    assert CANNOT_FRIEND_SELF in err.value.messages


@pytest.mark.django_db
def test_second_request_while_already_friends_is_rejected():
    alex, blair = _users("alex", "blair")
    request_friendship(requester=alex, addressee=blair)
    accept_friendship(actor=blair, other=alex)

    with pytest.raises(ValidationError) as err:
        request_friendship(requester=blair, addressee=alex)
    assert ALREADY_FRIENDS in err.value.messages
    assert Friendship.objects.count() == 1


@pytest.mark.django_db
def test_pair_is_unique_in_either_direction_at_the_database():
    alex, blair = _users("alex", "blair")
    Friendship.objects.create(requester=alex, addressee=blair, status=Friendship.Status.PENDING)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Friendship.objects.create(
                requester=blair, addressee=alex, status=Friendship.Status.PENDING
            )
    assert Friendship.objects.count() == 1


@pytest.mark.django_db
def test_requesting_back_accepts_the_open_request():
    alex, blair = _users("alex", "blair")
    request_friendship(requester=alex, addressee=blair)

    row = request_friendship(requester=blair, addressee=alex)

    assert row.status == Friendship.Status.ACCEPTED
    assert are_friends(alex, blair) is True
    assert Friendship.objects.count() == 1


@pytest.mark.django_db
def test_a_declined_row_can_be_reused_for_a_new_request():
    alex, blair = _users("alex", "blair")
    request_friendship(requester=alex, addressee=blair)
    decline_friendship(actor=blair, other=alex)

    row = request_friendship(requester=alex, addressee=blair)

    assert row.status == Friendship.Status.PENDING
    assert Friendship.objects.count() == 1


@pytest.mark.django_db
def test_remove_ends_an_accepted_friendship():
    alex, blair = _users("alex", "blair")
    request_friendship(requester=alex, addressee=blair)
    accept_friendship(actor=blair, other=alex)

    remove_friendship(actor=alex, other=blair)

    assert are_friends(alex, blair) is False
    assert list(friend_ids_of(alex)) == []
    with pytest.raises(ValidationError) as err:
        remove_friendship(actor=alex, other=blair)
    assert NOT_FRIENDS in err.value.messages


@pytest.mark.django_db
def test_after_remove_either_person_can_request_again():
    alex, blair = _users("alex", "blair")
    request_friendship(requester=alex, addressee=blair)
    accept_friendship(actor=blair, other=alex)
    remove_friendship(actor=blair, other=alex)

    row = request_friendship(requester=blair, addressee=alex)

    assert row.status == Friendship.Status.PENDING
    assert row.requester_id == blair.id
    assert Friendship.objects.count() == 1


@pytest.mark.django_db
def test_accept_without_a_pending_request_is_rejected():
    alex, blair = _users("alex", "blair")
    with pytest.raises(ValidationError) as err:
        accept_friendship(actor=blair, other=alex)
    assert NO_PENDING_REQUEST in err.value.messages


@pytest.mark.django_db
def test_self_friendship_is_rejected_at_the_database():
    if connection.vendor == "sqlite":
        pytest.skip("SQLite does not enforce CHECK constraints on this path")
    alex = _users("alex")[0]
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Friendship.objects.create(
                requester=alex, addressee=alex, status=Friendship.Status.PENDING
            )


@pytest.mark.django_db
def test_request_notifies_the_addressee():
    alex, blair = _users("alex", "blair")
    request_friendship(requester=alex, addressee=blair)

    note = Notification.objects.get(user=blair)
    assert note.type == "friend"
    assert "alex" in note.message.lower()
    assert Notification.objects.filter(user=alex).count() == 0


@pytest.mark.django_db
def test_accept_notifies_the_requester():
    alex, blair = _users("alex", "blair")
    request_friendship(requester=alex, addressee=blair)
    Notification.objects.all().delete()

    accept_friendship(actor=blair, other=alex)

    note = Notification.objects.get(user=alex)
    assert note.type == "friend"
    assert "blair" in note.message.lower()
    assert Notification.objects.filter(user=blair).count() == 0


@pytest.mark.django_db
def test_are_friends_is_false_for_anonymous_or_missing_users():
    alex = _users("alex")[0]
    assert are_friends(alex, None) is False
    assert are_friends(None, alex) is False
    assert list(friend_ids_of(None)) == []
