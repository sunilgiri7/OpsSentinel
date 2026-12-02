from django.urls import path

from . import api

w = "workspaces/<uuid:workspace_id>/"
c = api.contract_command
urlpatterns = [
    path(w + "capabilities", api.capabilities),
    path(w + "overview", api.overview),
    path(w + "search", api.search),
    path(w + "activity", api.activity),
    path(w + "agent", api.agent),
    path(w + "agent/run", api.run_monitor),
    path(w + "ai", api.ai_status),
    path(w + "ask", api.ask),
    path(w + "documents", api.document_list),
    path(w + "documents/<uuid:pk>", api.document_detail),
    path(w + "documents/<uuid:pk>/download", api.document_download),
    path(w + "documents/<uuid:pk>/interpret", api.document_interpret),
    path(w + "contracts", api.contract_list),
    path(w + "contracts/<uuid:pk>", api.contract_detail),
    *[path(w + f"contracts/<uuid:pk>/{name.replace('_', '-')}", c(name)) for name in
      ("documents", "extract", "terms", "field", "obligation", "obligation_delete", "coverage", "approve", "amend")],
    path(w + "obligations", api.obligation_list),
    path(w + "obligations/<uuid:pk>", api.obligation_detail),
    path(w + "evidence", api.evidence_list),
    path(w + "evidence/<uuid:pk>", api.evidence_detail),
    path(w + "evidence/<uuid:pk>/link", api.evidence_link),
    path(w + "evidence-links/<uuid:pk>/decision", api.link_decision),
    path(w + "work-orders", api.work_orders),
    path(w + "work-orders/<uuid:pk>", api.work_order_detail),
    path(w + "work-orders/<uuid:pk>/<str:action>", api.work_order_action),
    path(w + "invoices", api.invoice_list),
    path(w + "invoices/<uuid:pk>", api.invoice_detail),
    path(w + "invoices/<uuid:pk>/lines/<uuid:line_id>/decision", api.invoice_line_decision),
    path(w + "invoices/<uuid:pk>/contract", api.invoice_contract),
    path(w + "authorizations", api.authorizations),
    path(w + "cases", api.case_list),
    path(w + "cases/<uuid:pk>", api.case_detail),
    path(w + "cases/<uuid:pk>/transitions", api.case_transition),
    path(w + "cases/<uuid:pk>/exposure", api.case_exposure),
    path(w + "cases/<uuid:pk>/drafts", api.case_draft),
    path(w + "cases/<uuid:pk>/explain", api.case_explain),
    path(w + "drafts/<uuid:pk>", api.draft_edit),
    path(w + "drafts/<uuid:pk>/approve", api.draft_approve),
    path(w + "drafts/<uuid:pk>/send", api.draft_send),
]
