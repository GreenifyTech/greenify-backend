"""Two uploads in the same second must not name the same file.

The public id used to be the current second, so two uploads that landed together
collided, and Cloudinary overwrites on a repeated public id: a customer's photo
could replace a product photo. The id is random now.
"""
import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"

import time

from app.services import cloudinary_service


def test_two_uploads_in_the_same_second_get_different_names(monkeypatch):
    # Freeze the clock: this is exactly the case the old naming could not survive.
    monkeypatch.setattr(time, "time", lambda: 1_800_000_000.0)

    first = cloudinary_service.new_public_id()
    second = cloudinary_service.new_public_id()

    assert first != second
    assert first.startswith("greenify-") and second.startswith("greenify-")
