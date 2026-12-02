"""Append-only activity/audit log: rows can be inserted and marked published, never edited or deleted.
PostgreSQL only. Maintenance exceptions require a DBA session that disables the trigger and is logged."""
from django.db import migrations

FORWARD = r"""
CREATE OR REPLACE FUNCTION activity_event_guard() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'activity events are append-only'; END IF;
  IF (to_jsonb(NEW) - 'published_at' - 'updated_at') <> (to_jsonb(OLD) - 'published_at' - 'updated_at') THEN
    RAISE EXCEPTION 'activity events are append-only';
  END IF;
  RETURN NEW;
END $$ LANGUAGE plpgsql;
CREATE TRIGGER activity_event_append_only BEFORE UPDATE OR DELETE ON activity_domainevent
  FOR EACH ROW EXECUTE FUNCTION activity_event_guard();
"""
REVERSE = r"""
DROP TRIGGER IF EXISTS activity_event_append_only ON activity_domainevent;
DROP FUNCTION IF EXISTS activity_event_guard();
"""


def run(sql):
    def apply(apps, schema_editor):
        if schema_editor.connection.vendor == "postgresql":
            schema_editor.execute(sql)
    return apply


class Migration(migrations.Migration):
    dependencies = [("activity", "0001_initial")]
    operations = [migrations.RunPython(run(FORWARD), run(REVERSE))]
