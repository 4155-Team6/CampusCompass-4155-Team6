"""Pillow is what Django's ImageField uses to accept or refuse an upload (``Resource.photo`` and
``Building.photo``) and to read an image's size back. Nothing else in the app uploads files, so these
tests are the guard for a Pillow upgrade (the PWA icon generator has its own byte-for-byte test)."""

import io
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from resources.models import Building, Resource

MODELS = [Resource, Building]


def png_bytes(size=(6, 4)):
    buffer = io.BytesIO()
    Image.new("RGB", size, "green").save(buffer, "PNG")
    return buffer.getvalue()


def upload(name, data, content_type="image/png"):
    return SimpleUploadedFile(name, data, content_type=content_type)


@pytest.mark.parametrize("model", MODELS)
def test_a_real_image_is_accepted_and_its_format_and_size_are_read(model):
    field = model._meta.get_field("photo").formfield()
    cleaned = field.clean(upload("place.png", png_bytes((6, 4))))
    assert cleaned.image.format == "PNG" and cleaned.image.size == (6, 4)


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize(
    "name,data",
    [
        ("notes.png", b"this is plain text, not a picture"),
        ("cut-off.png", png_bytes()[:40]),
        ("empty.png", b""),
    ],
)
def test_a_file_that_is_not_an_image_is_refused(model, name, data):
    field = model._meta.get_field("photo").formfield()
    with pytest.raises(ValidationError):
        field.clean(upload(name, data))


@pytest.mark.django_db
def test_a_saved_photo_reads_its_size_back_from_disk(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    resource = Resource.objects.create(
        name="Photo Room",
        latitude=Decimal("35.3"),
        longitude=Decimal("-80.7"),
        photo=upload("room.png", png_bytes((10, 7))),
    )
    resource.refresh_from_db()
    assert (resource.photo.width, resource.photo.height) == (10, 7)
    assert resource.photo.name.startswith("resource_photos/")
