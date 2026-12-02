from celery import shared_task

from foundation.models import Workspace
from . import monitor


@shared_task(acks_late=True, max_retries=3, default_retry_delay=30)
def monitor_workspace(workspace_id):
    """Idempotent: the sweep dedupes occurrences and cases, so a redelivered task is safe."""
    monitor.run(workspace_id)


@shared_task
def monitor_all():
    for workspace_id in Workspace.objects.values_list("pk", flat=True):
        monitor_workspace.delay(str(workspace_id))
