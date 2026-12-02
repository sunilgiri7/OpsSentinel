from datetime import datetime

from django.core.management.base import BaseCommand

from assurance import monitor
from foundation.models import Workspace


class Command(BaseCommand):
    help = "Run the deterministic monitoring sweep once (all workspaces, or one). Safe to replay."

    def add_arguments(self, parser):
        parser.add_argument("--workspace")
        parser.add_argument("--at", help="ISO timestamp with offset, for time-travel demos/tests")

    def handle(self, *args, workspace=None, at=None, **options):
        now = datetime.fromisoformat(at) if at else None
        ids = [workspace] if workspace else list(Workspace.objects.values_list("pk", flat=True))
        for workspace_id in ids:
            job = monitor.run(workspace_id, now)
            self.stdout.write(f"{workspace_id}: {job.status if job else 'skipped'} {job.result if job else ''}")
