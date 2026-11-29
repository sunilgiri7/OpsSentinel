from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import close_old_connections, connection, connections
from django.test import TransactionTestCase

from foundation import team
from foundation.models import Membership, Role, VerifiedEmail


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row locking")
class TeamConcurrencyTests(TransactionTestCase):
    def setUp(self):
        users = get_user_model().objects
        self.owner = users.create_user("first")
        self.second = users.create_user("second", email="second@example.invalid")
        VerifiedEmail.objects.create(user=self.second, email=self.second.email)
        self.workspace = team.create_workspace(self.owner, "Synthetic", "INR", "UTC")
        _, self.token = team.invite(
            self.owner, self.workspace.pk, self.second.email, Role.OWNER, True, []
        )

    def race(self, commands):
        ready = Barrier(2, timeout=10)

        def execute(command):
            close_old_connections()
            try:
                ready.wait()
                command()
                return True
            except ValidationError:
                return False
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as workers:
            return list(workers.map(execute, commands))

    def test_two_acceptances_create_one_membership(self):
        def accept():
            team.accept(self.second, self.token)

        self.assertCountEqual(self.race([accept, accept]), [True, False])
        self.assertEqual(Membership.objects.filter(user=self.second, active=True).count(), 1)

    def test_concurrent_self_removal_preserves_an_owner(self):
        team.accept(self.second, self.token)
        first = Membership.objects.get(user=self.owner)
        second = Membership.objects.get(user=self.second)
        results = self.race([
            lambda: team.disable_member(self.owner, self.workspace.pk, first.pk),
            lambda: team.disable_member(self.second, self.workspace.pk, second.pk),
        ])
        self.assertCountEqual(results, [True, False])
        self.assertEqual(Membership.objects.filter(role=Role.OWNER, active=True).count(), 1)
