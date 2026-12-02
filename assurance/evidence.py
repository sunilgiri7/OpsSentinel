"""Evidence intake, matching and attestation (EVD-01..03).

Matching order: workspace → vendor → exact asset external ID / alias at the report's site → covered
occurrence whose window contains the service date. Any ambiguity creates a suggestion for review and
never closes a case. A document is documentary proof only; site confirmation is a separate fact.
"""
from datetime import date

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.utils import timezone

from activity.service import record
from contracts.models import ContractVersion, ObligationDefinition, ObligationOccurrence
from documents.models import Document
from foundation.capabilities import filter_sites, require, site_scope
from foundation.models import Asset, Site, Vendor
from .models import EvidenceLink, ServiceRecord


def visible_records(user, workspace_id):
    scope = site_scope(user, workspace_id, "view")
    return filter_sites(ServiceRecord.objects.filter(workspace_id=workspace_id), scope)


def find_assets(workspace_id, site_id, label):
    label = label.strip()
    rows = Asset.objects.filter(workspace_id=workspace_id, archived_at__isnull=True)
    if site_id:
        rows = rows.filter(site_id=site_id)
    exact = list(rows.filter(external_id__iexact=label))
    if exact:
        return exact, "exact_id"
    alias = [a for a in rows.filter(aliases__icontains=label) if any(x.casefold() == label.casefold() for x in a.aliases)]
    return alias, "alias"


def candidate_occurrences(workspace_id, vendor_id, asset, service_date):
    return list(ObligationOccurrence.objects.filter(
        workspace_id=workspace_id, asset=asset,
        definition__kind=ObligationDefinition.Kind.PREVENTIVE,
        definition__version__status__in=(ContractVersion.Status.APPROVED, ContractVersion.Status.SUPERSEDED),
        definition__version__contract__vendor_id=vendor_id,
        window_start__lte=service_date, due_date__gte=service_date,
    ).exclude(state=ObligationOccurrence.State.CANCELLED))


@transaction.atomic
def create_record(user, workspace_id, data, *, synthetic=False, channel="upload"):
    vendor = Vendor.objects.filter(workspace_id=workspace_id, pk=data.get("vendor_id"), archived_at__isnull=True).first()
    if vendor is None:
        raise ValidationError("Select the vendor that submitted this evidence.")
    site = None
    if data.get("site_id"):
        site = Site.objects.filter(workspace_id=workspace_id, pk=data["site_id"], archived_at__isnull=True).first()
        if site is None:
            raise ValidationError("Select an active site.")
    require(user, workspace_id, "evidence.add", [site.pk if site else None]) if user else None
    document = None
    if data.get("document_id"):
        document = Document.objects.filter(workspace_id=workspace_id, pk=data["document_id"]).first()
        if document is None:
            raise ValidationError("The source document is unavailable.")
    service_date = None
    if data.get("service_date"):
        try:
            service_date = date.fromisoformat(data["service_date"])
        except ValueError as exc:
            raise ValidationError("Service date must be an ISO date.") from exc
    refs = data.get("asset_refs") or []
    if not isinstance(refs, list) or len(refs) > 500 or any(not isinstance(r, str) or not r.strip() for r in refs):
        raise ValidationError("List the asset identifiers exactly as written in the report.")
    rec = ServiceRecord.objects.create(
        workspace_id=workspace_id, document=document, vendor=vendor, site=site, service_date=service_date,
        asset_refs=[r.strip()[:160] for r in refs], work_order_ref=str(data.get("work_order_ref", ""))[:80],
        channel=channel, received_at=data.get("received_at") or timezone.now(), created_by=user,
        synthetic=synthetic)
    record(workspace_id, "evidence.received", rec,
           f"Service report from {vendor.name} covering {len(refs)} unit{'s' if len(refs) != 1 else ''}",
           actor=user, site=site, channel=channel)
    match(rec)
    return rec


def match(rec):
    """Deterministic matching. Returns the record with links and notes updated."""
    notes, accepted = [], 0
    if rec.service_date is None:
        notes.append({"level": "review", "text": "Service date missing — cannot place the report in a period."})
    for label in rec.asset_refs:
        assets, method = find_assets(rec.workspace_id, rec.site_id, label)
        if not assets:
            notes.append({"level": "review", "asset": label, "text": f"“{label}” doesn't match any equipment registered at this site. Choose the visit this report is for."})
            continue
        if len(assets) > 1:
            notes.append({"level": "review", "asset": label,
                          "text": f"“{label}” matches {len(assets)} different units{' at different sites' if not rec.site_id else ''}. Choose which one this report is for."})
            continue
        asset = assets[0]
        if rec.service_date is None:
            continue
        occurrences = candidate_occurrences(rec.workspace_id, rec.vendor_id, asset, rec.service_date)
        if len(occurrences) != 1:
            notes.append({"level": "review", "asset": label,
                          "text": "No scheduled visit covers the service date. Choose the visit this report is for." if not occurrences
                          else "More than one scheduled visit could match. Choose the one this report is for."})
            continue
        link, created = EvidenceLink.objects.get_or_create(
            service_record=rec, occurrence=occurrences[0],
            defaults={"workspace_id": rec.workspace_id, "asset_ref": label, "method": method,
                      "state": EvidenceLink.State.ACCEPTED if method == "exact_id" else EvidenceLink.State.CANDIDATE,
                      "reason": "Exact asset ID at the reported site, service date inside the window."
                      if method == "exact_id" else "Matched on a registered alias; confirm before acceptance."})
        if link.state == EvidenceLink.State.ACCEPTED:
            accepted += 1
        refresh_occurrence(link.occurrence)
    rec.match_notes = notes
    total = len(rec.asset_refs)
    rec.status = (ServiceRecord.Status.MATCHED if total and accepted == total and not notes
                  else ServiceRecord.Status.PARTIAL if accepted else ServiceRecord.Status.NEEDS_REVIEW)
    rec.save(update_fields=["match_notes", "status", "updated_at"])
    return rec


def refresh_occurrence(occurrence):
    """Recompute the evidence level from accepted links only (documentary vs site-confirmed)."""
    links = occurrence.links.filter(state=EvidenceLink.State.ACCEPTED)
    if links.filter(level=EvidenceLink.Level.SITE_CONFIRMED).exists():
        level = "confirmed"
    elif links.exists():
        level = "matched"
    else:
        level = "missing"
    if occurrence.evidence_state != level:
        occurrence.evidence_state = level
        occurrence.save(update_fields=["evidence_state", "updated_at"])
    return occurrence


@transaction.atomic
def decide_link(user, workspace_id, link_id, decision, reason=""):
    link = EvidenceLink.objects.select_for_update().filter(workspace_id=workspace_id, pk=link_id).first()
    if link is None or not visible_records(user, workspace_id).filter(pk=link.service_record_id).exists():
        raise Http404
    site = [link.occurrence.site_id]
    if decision == "accept":
        require(user, workspace_id, "evidence.add", site)
        link.state, link.decided_by = EvidenceLink.State.ACCEPTED, user
    elif decision == "reject":
        require(user, workspace_id, "evidence.add", site)
        if not reason:
            raise ValidationError("Record why this evidence is rejected.")
        link.state, link.decided_by, link.reason = EvidenceLink.State.REJECTED, user, reason[:300]
    elif decision == "confirm":
        require(user, workspace_id, "evidence.confirm", site)
        if link.state != EvidenceLink.State.ACCEPTED:
            raise ValidationError("Accept the documentary match before recording site confirmation.")
        link.level, link.confirmed_by, link.confirmed_at = EvidenceLink.Level.SITE_CONFIRMED, user, timezone.now()
        link.reason = (reason or "Site attestation recorded.")[:300]
    else:
        raise ValidationError("Choose accept, reject or confirm.")
    link.save()
    refresh_occurrence(link.occurrence)
    settle(link.service_record)
    record(workspace_id, f"evidence.{decision}", link.service_record,
           f"Service report for {link.asset_ref or 'a unit'} " + {"accept": "accepted", "reject": "rejected", "confirm": "confirmed on site"}[decision], actor=user, site=link.occurrence.site_id,
           occurrence=str(link.occurrence_id), reason=reason)
    return link


@transaction.atomic
def manual_link(user, workspace_id, record_id, occurrence_id, asset_ref):
    rec = visible_records(user, workspace_id).filter(pk=record_id).first()
    occ = ObligationOccurrence.objects.filter(workspace_id=workspace_id, pk=occurrence_id).first()
    if rec is None or occ is None:
        raise Http404
    require(user, workspace_id, "evidence.add", [occ.site_id])
    if occ.definition.version.contract.vendor_id != rec.vendor_id:
        raise ValidationError("Evidence from one vendor cannot satisfy another vendor's obligation.")
    link, _ = EvidenceLink.objects.update_or_create(
        service_record=rec, occurrence=occ,
        defaults={"workspace_id": workspace_id, "asset_ref": str(asset_ref or "")[:160], "method": "manual",
                  "state": EvidenceLink.State.ACCEPTED, "decided_by": user, "reason": "Linked manually by reviewer."})
    refresh_occurrence(occ)
    settle(rec)
    record(workspace_id, "evidence.linked", rec,
           f"Service report linked to {occ.asset.external_id if occ.asset_id else 'a visit'} ({occ.definition.title})",
           actor=user, site=occ.site_id)
    return link


def settle(rec):
    """Recompute a report's status and open questions after a person links or decides matches."""
    linked = {l.asset_ref for l in rec.links.filter(state=EvidenceLink.State.ACCEPTED)}
    rec.match_notes = [n for n in rec.match_notes if n.get("asset") not in linked]
    total = len(rec.asset_refs)
    done = len(linked & set(rec.asset_refs))
    rec.status = (ServiceRecord.Status.MATCHED if total and done == total and not rec.match_notes
                  else ServiceRecord.Status.PARTIAL if done else ServiceRecord.Status.NEEDS_REVIEW)
    rec.save(update_fields=["match_notes", "status", "updated_at"])


def choices(user, workspace_id, rec):
    """Visits a person can link this report to: same vendor, windows containing the service date."""
    scope = site_scope(user, workspace_id, "view")
    rows = ObligationOccurrence.objects.filter(
        workspace_id=workspace_id, definition__kind=ObligationDefinition.Kind.PREVENTIVE,
        definition__version__contract__vendor_id=rec.vendor_id,
        definition__version__status__in=(ContractVersion.Status.APPROVED, ContractVersion.Status.SUPERSEDED),
    ).exclude(state=ObligationOccurrence.State.CANCELLED).exclude(pk__in=rec.links.values_list("occurrence_id", flat=True))
    rows = filter_sites(rows, scope)
    if rec.site_id:
        rows = rows.filter(site_id=rec.site_id)
    narrowed = rows.filter(window_start__lte=rec.service_date, due_date__gte=rec.service_date) if rec.service_date else rows
    pool = narrowed if narrowed.exists() else rows.filter(evidence_state="missing")
    return list(pool.select_related("asset", "site", "definition").order_by("asset__external_id", "due_date")[:300])


def links_for(rec):
    return rec.links.select_related("occurrence__asset", "occurrence__definition").order_by("asset_ref")


def search_records(rows, query):
    return rows.filter(Q(work_order_ref__icontains=query) | Q(vendor__name__icontains=query)) if query else rows
