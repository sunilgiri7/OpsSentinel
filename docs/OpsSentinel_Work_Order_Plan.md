# OpsSentinel Work Orders Research and Implementation Plan

**Recommendation:** Evolve **Breakdowns** into **Work orders** in the existing sidebar. Start with breakdowns and repairs under HVAC contracts. Give facilities teams one place to see what the vendor owes, what has been recorded, what still needs verification, and which issue or invoice is affected. Keep **Obligations** as the home for scheduled service requirements. Add links to planned visit records later when a pilot needs them.

## What is already in place

| Area | Current implementation | Work-order opportunity |
| --- | --- | --- |
| Workspace, Directory and Team | Workspaces, site-scoped roles, sites, vendors, contacts and equipment | Reuse those records and controls for selection, assignment and visibility. |
| Contracts and Obligations | Users review and approve terms, coverage and schedules. Contract amendments preserve history. | Use the approved version and coverage that applied to the ticket. Show the exact term behind each check. |
| Breakdowns and monitoring | The list displays vendor acknowledgement, arrival and restoration. Users can log a ticket or update times. Elapsed-hour checks can raise issues. | Add a searchable queue, shareable detail pages, a history of changes and consistent contract matching. |
| Service evidence | Uploaded reports can include a work-order reference. Existing evidence review links reports to scheduled visits. | Give a work order a direct, reviewed link to the relevant report, with its evidence status and source. |
| Issues and Activity | Contract exceptions have their own review workflow. Existing activity records track decisions and monitoring. | Link response-time issues to the work order and reuse the activity history for updates. |
| Invoices | Contract and charge checks, approved extras, finance review and credit evidence already exist. | Link a relevant invoice line or approved extra to a work order. Keep payment and credit decisions in Invoices. |
| Overview, Reports and Ask OpsSentinel | Existing views surface records and exceptions. Ask is read-only. | Add a scoped route from Overview into the work order queue. Extend reporting and Ask only once the work-order data is reliable. |

The repository documents a 91-test PostgreSQL run and browser checks at three widths for the December 2 flow audit. The current work-order regression verifies a late arrival and an unknown result when arrival was never recorded. This plan is a source review. See [implementation status](implementation-status.md), [roadmap](ROADMAP.md) and [product specification](OpsSentinel_MVP_Specification.md).

## What comparable platforms do

| Platform | Documented pattern | What OpsSentinel should adopt |
| --- | --- | --- |
| ServiceChannel | Tracks vendor acceptance, on-site check-in, completion and buyer confirmation. Invoice submission sits downstream of the vendor workflow. | Separate reported milestones from buyer verification. Carry that context into finance review. [Trade partner guide](https://servicechannel.com/services-providers/trade-partner-guide/) |
| MaintainX | Offers filtered queues and a list/detail view. A request can become a work order after review. Imports accept external work-order data. | Start with a focused list and detail view. Keep a reviewed import for teams that already have tickets elsewhere. [Work-order views](https://help.getmaintainx.com/view-and-filter-work-orders) · [Requests](https://help.getmaintainx.com/create-a-work-request) · [Imports](https://help.getmaintainx.com/import-work-order-data) |
| UpKeep | Supports a quick-view panel and a full detail page. Work-order activity shows who changed fields or status and when. | Use a stable detail URL and a readable timeline. Add a quick-view panel only if user testing shows it helps triage. [Work-order detail and activity](https://help.onupkeep.com/en/articles/15545270-how-to-view-and-process-work-orders-on-web-new) |
| Facilio | Brings site, asset, priority, vendor, approvals and attachments together. It covers breakdowns and planned maintenance. | Keep site, equipment, vendor, contract and evidence visible together. Use the existing contract schedule for planned work. [Managing work orders](https://facilio.com/help/docs/user-guide/facilio-modules/maintenance-management/handling-maintenance/managing-work-orders/) |

These are documented workflows. The UI recommendations are design choices for OpsSentinel's buyer-side contract assurance workflow.

## Proposed workflow and interface

| Screen or action | Design |
| --- | --- |
| Sidebar and list | Put **Work orders** near **Obligations** and **Service evidence**, replacing the Breakdowns entry. Use `/work-orders` with a redirect from `/breakdowns`. Start with **Needs attention**, **Open** and **All**. Filter on site, vendor, status and date. Search by title, external reference or equipment. Paginate server-side and retain filters when returning from a record. |
| List row | Show reference and problem, site/equipment, vendor, status, and the next relevant deadline or action. Prioritize expired deadlines or missing records that need review. Keep priority separate from the contract result. On mobile, use stacked rows with the same order and labels. |
| Log a breakdown | Require a short description, site, vendor and an explicit report time or **Time unknown**. Offer equipment, priority and external reference when available. Generate a local reference for new local tickets. Keep the selected site's time zone visible. A **Log** action records the ticket internally. |
| Detail page | Show the latest status, contract requirement and next action first. Below it, show the timeline for reported, acknowledged, arrived and restored times, then the supporting evidence, issues and linked invoice records. Show the actual time, deadline and applicable contract term together. Use labels such as **Arrival time missing**, **Response met** and **Contract needs review**. |
| Completion and verification | Start with **Open**, **In progress**, **Awaiting verification**, **Verified**, and **Cancelled**. Provide **On hold** only with a reason and a next step. A hold has no effect on the contract clock by default. Recording restoration moves the ticket to **Awaiting verification** when applicable. An authorized person confirms or requests more evidence under the approved policy. A previously evaluated late response remains visible after verification. |
| Connections to other screens | Open a work order from an Issue, matching contract or equipment record. On a work order, upload or link a service report, view the related issue, or open an already linked invoice. Use the existing human-approved follow-up workflow when a vendor needs to respond. |

A work order describes the job. An issue describes an exception that the buyer needs to review. A service report documents what was submitted. The interface should show each of those states separately so that a completed job can still show a missed response deadline or an unresolved charge.

## Correctness work before adding more UI

| Finding in the current code | Required change |
| --- | --- |
| The save endpoint updates by workspace, vendor and reference, and authorizes the submitted site. An existing order's site is outside that authorization check. | Separate creation from update. Authorize the existing record and any permitted destination, reject mismatched site/asset combinations, and return a conflict on duplicate creation. Add revision checks and a regression for same-reference submissions from another site. |
| The list takes the first matching approved breakdown term, while monitoring evaluates terms per contract with its own eligibility checks. | Use one resolver and one rules service for the detail, list and monitoring job. Match workspace, vendor, site, applicable equipment coverage and the report date in the site time zone against approved version dates. Require review if multiple contracts or versions qualify. Evaluate multiple applicable milestones separately within the chosen version. Keep the matched term and reasoning with the evaluation. |
| The milestone editor rewrites timestamps together. The endpoint checks for a time-zone offset but has no explicit chronology validation. | Accept partial changes, preserve unknown values, validate date format and supported chronology, and distinguish corrections from new milestones. Audit who changed which value, when, why and from which source. Imported conflicts should go to review. A missing required milestone stays unknown even after the deadline. |
| Every ticket save calls the full workspace monitor in the request. | Commit the change, audit event and a durable recheck request together. Run an idempotent recheck for the affected work order, with the periodic sweep as reconciliation. Show **Checking response time** while pending and preserve the last dated result until a newer one is ready. Keep one logical issue per order and applicable requirement across retries and reconcile stale issues after relinking. |

Code references: [work-order API](../assurance/api.py), [model](../assurance/models.py), [monitor](../assurance/monitor.py), [rules](../assurance/rules.py), [access capabilities](../foundation/capabilities.py) and [flow tests](../assurance/tests/test_flows.py).

## Build sequence and acceptance

| Slice | Deliverable | Acceptance |
| --- | --- | --- |
| 1. Reliable work orders | Add targeted migrations and work-order services in `assurance`, scoped create/detail/update APIs, shared contract resolution, and the Work orders list and detail pages. Reuse existing app shell, forms and audit records. | Existing tickets open with their original reference and times. Scoped users can find and update permitted records only. The deadline shown matches the issue; overlapping contracts prompt review. A corrected timestamp rechecks the order and retries create no duplicate issue. Test keyboard use and 390, 768 and 1440 px widths. |
| 2. Verify work and connect records | Add reviewed evidence links, buyer verification, cross-links to Issues, and line-level links to invoices or approved extras when supported by source records. | Vendor-reported completion and verified completion appear separately. An ambiguous report or invoice reference waits for review. Closing the work order leaves prior timing decisions, finance permissions and open charge reviews intact. |
| 3. Import existing orders | Add a CSV preview with source, external ID, site/vendor mapping and validation. Commit only after confirmation and show what was added, updated or skipped. | Replaying the same file creates no duplicate. Older source records cannot replace newer facts. Conflicting site or asset mappings are visible and require correction. |
| 4. First read-only connector | Select the system used by the pilot. ServiceChannel is a candidate if the buyer has access. Check scope, sandbox, fields, quotas and consent before committing to a provider. Display the source, last sync and stale status. | Replay, out-of-order changes and revoked access are safe. Stale feeds degrade coverage. No writes to the source system. [ServiceChannel work-order retrieval](https://developer.servicechannel.com/guides/wo/find-and-filter-wo/) |

### Permissions, migration and release checks

- Keep access scoped to the workspace and site on every query and action. Proposed grants give Owner, Admin and Facilities the ability to manage orders within their scope. Site Verifiers can record milestones and verify evidence within their existing grants. Finance users keep their existing invoice decision rights. Use the grant that authorizes each action to determine site scope, including attachments, exports, search and background processing.
- Add fields and relationships without changing existing ticket IDs, references or source timestamps. Backfill existing records as **Open** or **Awaiting verification** when a restoration time is already recorded. Treat historical candidates as needing review when the matching term is uncertain. Review existing collisions and related issues before changing any uniqueness constraint. Keep the legacy URL during rollout and document how to disable the new UI while preserving recorded history.
- Cover **MON-03 / T09**, **EVD-02**, **EVD-03 / T01**, and the associated issue and invoice behavior. For the connector, cover **T18/T19**. Run PostgreSQL authorization and replay tests, check migrations and the API schema, type-check and build the frontend, and exercise the browser flow. Capture desktop and mobile screenshots when the UI is implemented.
- Keep technician dispatch, workforce scheduling, inventory and vendor portals outside these slices. Live vendor communication, paid provider access, and expanded scope require founder approval.

**First delivery target:** A facilities manager can log or reopen a breakdown record, see which approved contract deadline applies, record the vendor's actual response, and follow the resulting issue from the same work order.
