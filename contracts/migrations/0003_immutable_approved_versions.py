"""Database-enforced immutability of approved contract semantics (CTR-04).

Approved/superseded versions may only change status (approved -> superseded). Obligation definitions
and coverage rows of non-draft versions cannot be updated or deleted. PostgreSQL only; SQLite test runs
rely on the service layer. Reversing this migration weakens protection.
"""
from django.db import migrations

FORWARD = r"""
CREATE OR REPLACE FUNCTION contracts_version_guard() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    IF OLD.status <> 'draft' THEN RAISE EXCEPTION 'approved contract versions are immutable'; END IF;
    RETURN OLD;
  END IF;
  IF OLD.status <> 'draft' THEN
    IF NOT (OLD.status = 'approved' AND NEW.status = 'superseded')
       OR (to_jsonb(NEW) - 'status' - 'updated_at') <> (to_jsonb(OLD) - 'status' - 'updated_at') THEN
      RAISE EXCEPTION 'approved contract versions are immutable';
    END IF;
  END IF;
  RETURN NEW;
END $$ LANGUAGE plpgsql;
CREATE TRIGGER contracts_version_immutable BEFORE UPDATE OR DELETE ON contracts_contractversion
  FOR EACH ROW EXECUTE FUNCTION contracts_version_guard();

CREATE OR REPLACE FUNCTION contracts_child_guard() RETURNS trigger AS $$
DECLARE v_status text;
BEGIN
  SELECT status INTO v_status FROM contracts_contractversion
   WHERE id = (CASE WHEN TG_OP = 'DELETE' THEN OLD.version_id ELSE NEW.version_id END);
  IF v_status <> 'draft' AND TG_OP <> 'INSERT' THEN
    RAISE EXCEPTION 'terms of an approved contract version are immutable';
  END IF;
  IF TG_OP = 'UPDATE' AND OLD.version_id <> NEW.version_id THEN
    RAISE EXCEPTION 'terms cannot move between versions';
  END IF;
  RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END $$ LANGUAGE plpgsql;
CREATE TRIGGER contracts_obligation_immutable BEFORE UPDATE OR DELETE ON contracts_obligationdefinition
  FOR EACH ROW EXECUTE FUNCTION contracts_child_guard();
CREATE TRIGGER contracts_coverage_immutable BEFORE UPDATE OR DELETE ON contracts_contractcoverage
  FOR EACH ROW EXECUTE FUNCTION contracts_child_guard();
"""
REVERSE = r"""
DROP TRIGGER IF EXISTS contracts_version_immutable ON contracts_contractversion;
DROP TRIGGER IF EXISTS contracts_obligation_immutable ON contracts_obligationdefinition;
DROP TRIGGER IF EXISTS contracts_coverage_immutable ON contracts_contractcoverage;
DROP FUNCTION IF EXISTS contracts_version_guard();
DROP FUNCTION IF EXISTS contracts_child_guard();
"""


def run(sql):
    def apply(apps, schema_editor):
        if schema_editor.connection.vendor == "postgresql":
            schema_editor.execute(sql)
    return apply


class Migration(migrations.Migration):
    dependencies = [("contracts", "0002_initial")]
    operations = [migrations.RunPython(run(FORWARD), run(REVERSE))]
