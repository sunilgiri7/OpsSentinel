from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from foundation.models import VerifiedEmail


class Command(BaseCommand):
    help = "Attest the current email of a synthetic local account for invitation testing."

    def add_arguments(self, parser):
        parser.add_argument("username")

    def handle(self, username, **options):
        if not settings.LOCAL_INVITES:
            raise CommandError("Requires local development mode.")
        user = get_user_model().objects.filter(username=username, is_active=True).first()
        if user is None:
            raise CommandError("Active account required.")
        email = user.email.strip().casefold()
        try:
            validate_email(email)
            with transaction.atomic():
                VerifiedEmail.objects.update_or_create(user=user, defaults={"email": email})
        except (IntegrityError, ValidationError) as exc:
            raise CommandError("A unique valid email is required.") from exc
        self.stdout.write("Local account email verified.")
