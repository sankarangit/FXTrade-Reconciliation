"""Streamlit operations console for the FX reconciliation demonstration."""

from __future__ import annotations

import json
import uuid

import pandas as pd
import streamlit as st

from config import BASE_DIR, get_settings
from scripts.seed_demo import seed
from src.data_service import load_demo_trades
from src.db import Repository
from src.models import CaseStatus, DecisionType
from src.resolution import ResolutionService
from src.workflow import InvestigationWorkflow

st.set_page_config(page_title="FX Trade Reconciliation", page_icon="↔", layout="wide", initial_sidebar_state="expanded")
settings = get_settings()
repo = Repository(settings.database_path)
repo.initialize()
if not (BASE_DIR / "data" / "front_office_trades.csv").exists() or not repo.list_exceptions():
    seed(reset=True)


CSS = """
<style>
    .stApp { background: #f5f7fb; }
    [data-testid="stSidebar"] { background: linear-gradient(180deg,#071a33 0%,#0d3157 100%); }
    [data-testid="stSidebar"] * { color: #f8fafc; }
    .hero { padding: 1.2rem 1.5rem; border-radius: 18px; color: white;
            background: linear-gradient(105deg,#09203f 0%,#164e75 55%,#0f766e 100%);
            box-shadow:0 8px 24px rgba(15,23,42,.16); margin-bottom:1.2rem; }
    .hero h1 { margin:0; font-size:2rem; } .hero p { margin:.35rem 0 0; color:#dbeafe; }
    .control-strip { background:#e6fffb; border:1px solid #99f6e4; border-left:5px solid #0f766e;
                     padding:.75rem 1rem; border-radius:10px; margin:.5rem 0 1rem; color:#134e4a; }
    .case-card { background:white; border:1px solid #e2e8f0; border-radius:14px; padding:1rem;
                 box-shadow:0 3px 12px rgba(15,23,42,.06); margin-bottom:.7rem; }
    .badge { display:inline-block; padding:.2rem .58rem; border-radius:999px; font-size:.78rem; font-weight:700; }
    .CRITICAL { background:#fee2e2;color:#991b1b } .HIGH { background:#ffedd5;color:#9a3412 }
    .MEDIUM { background:#fef3c7;color:#92400e } .LOW { background:#dcfce7;color:#166534 }
    .trace { border-left:3px solid #38bdf8; padding:.15rem 0 .8rem 1rem; margin-left:.45rem; }
    .small-muted { color:#64748b;font-size:.85rem; }
    div[data-testid="stMetric"] { background:white;border:1px solid #e2e8f0;border-radius:12px;padding:12px; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


def hero(title: str, subtitle: str) -> None:
    st.markdown(f'<div class="hero"><h1>{title}</h1><p>{subtitle}</p></div>', unsafe_allow_html=True)


def control_strip() -> None:
    mode = "Live AutoGen + OpenAI" if settings.use_live_agents else "Deterministic mock agents"
    st.markdown(
        f'<div class="control-strip"><b>Control boundary:</b> Python calculates and enforces state. AI investigates and recommends. Every correction requires human approval. &nbsp; <b>Mode:</b> {mode}</div>',
        unsafe_allow_html=True,
    )


def parse_json(value: str, default=None):
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return default if default is not None else {}


def dashboard() -> None:
    hero("FX Trade Reconciliation", "Exception Resolution · Multi-Agent Investigation · Human Approval")
    control_strip()
    fo, _bo, errors = load_demo_trades(repo)
    cases = repo.list_exceptions()
    resolved = sum(case["status"] == "RESOLVED" for case in cases)
    open_cases = [case for case in cases if case["status"] != "RESOLVED"]
    matched = len(fo) - len({case["trade_id"] for case in open_cases})
    cols = st.columns(5)
    cols[0].metric("FO trades", len(fo))
    cols[1].metric("Matched", matched)
    cols[2].metric("Open exceptions", len(open_cases))
    cols[3].metric("Resolved", resolved)
    cols[4].metric("STP rate", f"{matched / max(len(fo), 1):.1%}")
    if errors:
        st.warning("Data-quality warnings: " + "; ".join(errors))
    left, right = st.columns([1.25, 1])
    with left:
        st.subheader("Exception profile")
        if cases:
            frame = pd.DataFrame(cases)
            chart = pd.crosstab(frame["primary_type"], frame["severity"])
            st.bar_chart(chart, color=["#dc2626", "#ea580c", "#d97706", "#16a34a"])
    with right:
        st.subheader("Operations status")
        status_frame = pd.DataFrame([{"status": key, "cases": value} for key, value in repo.counts().items() if key != "total"])
        st.dataframe(status_frame, hide_index=True, use_container_width=True)
        st.caption("Synthetic demonstration data only. No real client, bank or trading-system records are used.")


def exception_queue() -> None:
    hero("Exception Queue", "Prioritized breaks with deterministic risk classification")
    filters = st.columns(5)
    all_cases = repo.list_exceptions()
    status = filters[0].selectbox("Status", ["All", *sorted({item["status"] for item in all_cases})])
    severity = filters[1].selectbox("Severity", ["All", "CRITICAL", "HIGH", "MEDIUM", "LOW"])
    ex_type = filters[2].selectbox("Exception type", ["All", *sorted({item["primary_type"] for item in all_cases})])
    pair = filters[3].selectbox("Currency pair", ["All", *sorted({item["currency_pair"] for item in all_cases})])
    trade_id = filters[4].text_input("Trade ID")
    cases = repo.list_exceptions(status=status, severity=severity, primary_type=ex_type, currency_pair=pair, trade_id=trade_id.strip())
    if not cases:
        st.info("No exceptions match the selected filters.")
        return
    frame = pd.DataFrame(cases)
    frame["age"] = pd.to_datetime("now", utc=True) - pd.to_datetime(frame["created_at"], utc=True)
    frame["age"] = frame["age"].map(lambda value: f"{int(value.total_seconds() // 60)} min")
    display = frame.rename(
        columns={
            "exception_id": "Exception ID",
            "trade_id": "Trade ID",
            "currency_pair": "Pair",
            "notional": "Notional",
            "primary_type": "Exception type",
            "severity": "Severity",
            "confidence_score": "Confidence",
            "status": "Status",
            "age": "Age",
        }
    )
    st.dataframe(
        display[["Exception ID", "Trade ID", "Pair", "Notional", "Exception type", "Severity", "Confidence", "Status", "Age"]],
        hide_index=True,
        use_container_width=True,
    )
    options = {f"{row['exception_id']} · {row['trade_id']} · {row['primary_type']}": row["exception_id"] for row in cases}
    selected_label = st.selectbox("Open a case", options)
    st.session_state.selected_exception = options[selected_label]
    if st.button("Open in Approval Console", type="primary", use_container_width=True):
        st.session_state.page = "Approval Console"
        st.rerun()


def approval_console() -> None:
    hero("Approval Console", "Review deterministic evidence, agent reasoning and controlled recommendations")
    control_strip()
    cases = repo.list_exceptions()
    if not cases:
        st.info("No exceptions are available.")
        return
    labels = {f"{item['exception_id']} · {item['trade_id']} · {item['primary_type']}": item["exception_id"] for item in cases}
    current = st.session_state.get("selected_exception")
    index = list(labels.values()).index(current) if current in labels.values() else 0
    selected = st.selectbox("Case", labels, index=index)
    exception_id = labels[selected]
    st.session_state.selected_exception = exception_id
    case = repo.get_exception(exception_id)
    if not case:
        return
    detail = parse_json(case["break_details_json"])
    detail.get("fo_trade") or detail.get("bo_trade") or {}
    header = st.columns(6)
    header[0].metric("Exception", case["exception_id"])
    header[1].metric("Trade", case["trade_id"])
    header[2].metric("Pair", case["currency_pair"])
    header[3].metric("Notional", f"{case['notional']:,.0f}")
    header[4].markdown(
        f"**Risk**<br><span class='badge {case['severity']}'>{case['severity']} · {case['risk_score']}</span>", unsafe_allow_html=True
    )
    header[5].metric("Confidence", f"{case['confidence_score']:.0%}")
    st.caption(f"Status: **{case['status']}** · Investigation version: **{case['investigation_version']}**")

    st.subheader("Deterministic FO ↔ BO comparison")
    fo_data, bo_data = detail.get("fo_trade") or {}, detail.get("bo_trade") or {}
    mismatch_fields = {item["field"] for item in detail.get("breaks", [])}
    comparison_rows = []
    for field in (
        "trade_id",
        "product_type",
        "currency_pair",
        "buy_sell",
        "notional_currency",
        "notional",
        "rate",
        "trade_date",
        "value_date",
        "counterparty",
        "settlement_account",
    ):
        comparison_rows.append(
            {
                "Field": field,
                "FO": fo_data.get(field, "—"),
                "BO": bo_data.get(field, "—"),
                "Result": "BREAK"
                if field in mismatch_fields or (field == "trade_id" and case["primary_type"] in {"MISSING_TRADE", "DUPLICATE_TRADE"})
                else "MATCH",
            }
        )
    st.dataframe(
        pd.DataFrame(comparison_rows), hide_index=True, use_container_width=True, column_config={"Result": st.column_config.TextColumn()}
    )
    if detail.get("financial_impact") is not None:
        st.info(
            f"Illustrative quote-currency difference: {detail['impact_currency']} {detail['financial_impact']:,.2f}. This is not realized P&L."
        )

    if case["status"] in {CaseStatus.NEW, CaseStatus.NEEDS_INVESTIGATION, CaseStatus.REJECTED, CaseStatus.ESCALATED}:
        if st.button("Investigate with AI", type="primary", use_container_width=True):
            with st.spinner("Running bounded specialist investigation…"):
                try:
                    InvestigationWorkflow(repo).investigate(exception_id)
                    st.success("Investigation completed and is pending human approval.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
        return

    findings = repo.findings(exception_id, case["investigation_version"])
    if findings:
        st.subheader("Agent findings")
        for row in findings:
            payload = parse_json(row["structured_output_json"])
            with st.expander(
                row["agent_name"].replace("_", " ").title(), expanded=row["agent_name"] in {"root_cause_agent", "resolution_agent"}
            ):
                st.write(payload.get("summary", row["summary"]))
                st.caption("Evidence: " + ", ".join(payload.get("evidence_ids", [])))
                if payload.get("missing_information"):
                    st.warning("Missing: " + ", ".join(payload["missing_information"]))

    evidence = repo.evidence(exception_id, case["investigation_version"])
    if evidence:
        st.subheader("Grounded policy and historical evidence")
        for item in evidence:
            with st.expander(f"{item['chunk_id']} · {item['document_name']} · {item['section']}"):
                st.write(item["text"])
                st.caption(f"Retrieval score: {item.get('score', 0):.3f} · Synthetic/demo content · Untrusted evidence")

    recommendation = repo.latest_recommendation(exception_id)
    if recommendation:
        st.subheader("Controlled recommendation")
        st.markdown(
            f"<div class='case-card'><b>{recommendation['action_type']}</b><br>{recommendation['rationale']}<br><span class='small-muted'>Expected: {recommendation['expected_result']} · Human approval required</span></div>",
            unsafe_allow_html=True,
        )

    if case["status"] == CaseStatus.PENDING_APPROVAL:
        st.subheader("Human decision")
        comment = st.text_area("Decision comment", placeholder="Required for Reject and Investigate More")
        approve, reject, more = st.columns(3)
        service = ResolutionService(repo)
        if approve.button("APPROVE", type="primary", use_container_width=True):
            _handle_decision(service, exception_id, DecisionType.APPROVE, comment)
        if reject.button("REJECT", use_container_width=True):
            _handle_decision(service, exception_id, DecisionType.REJECT, comment)
        if more.button("INVESTIGATE MORE", use_container_width=True):
            if not comment.strip():
                st.error("A comment is required for Investigate More.")
            else:
                try:
                    result = service.decide(exception_id, DecisionType.INVESTIGATE_MORE, settings.demo_username, comment, str(uuid.uuid4()))
                    with st.spinner("Running the next bounded investigation version…"):
                        InvestigationWorkflow(repo).investigate(exception_id, feedback=comment)
                    st.success(result["message"])
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
    elif case["status"] == CaseStatus.RESOLVED:
        st.success("Resolved: simulated correction was followed by successful deterministic re-reconciliation.")
    else:
        st.info(f"Current case state: {case['status']}")


def _handle_decision(service: ResolutionService, exception_id: str, decision: DecisionType, comment: str) -> None:
    try:
        result = service.decide(exception_id, decision, settings.demo_username, comment, str(uuid.uuid4()))
        st.success(result["message"])
        st.rerun()
    except Exception as exc:
        st.error(str(exc))


def audit_trace() -> None:
    hero("Agent Trace & Audit", "Immutable timeline of system, agent and human actions")
    cases = repo.list_exceptions()
    labels = {"All events": None, **{f"{item['exception_id']} · {item['trade_id']}": item["exception_id"] for item in cases}}
    selected = st.selectbox("Filter by exception", labels)
    events = repo.audit_events(labels[selected])
    if not events:
        st.info("No audit events found.")
        return
    for event in events:
        timestamp = pd.to_datetime(event["created_at"]).strftime("%Y-%m-%d %H:%M:%S UTC")
        details = parse_json(event["details_json"])
        st.markdown(
            f"<div class='trace'><b>{event['event_type'].replace('_', ' ').title()}</b> · {event['actor_name']}<br><span class='small-muted'>{timestamp} · {event.get('exception_id') or 'SYSTEM'}</span><br><span class='small-muted'>{json.dumps(details, default=str)}</span></div>",
            unsafe_allow_html=True,
        )


with st.sidebar:
    st.markdown("## ↔ FX Recon AI")
    st.caption("Local operations demonstration")
    pages = ["Dashboard", "Exception Queue", "Approval Console", "Agent Trace / Audit"]
    default_page = st.session_state.get("page", "Dashboard")
    page = st.radio("Navigation", pages, index=pages.index(default_page) if default_page in pages else 0, label_visibility="collapsed")
    st.session_state.page = page
    st.divider()
    st.caption(f"User: {settings.demo_username}")
    st.caption(f"Mode: {'LIVE' if settings.use_live_agents else 'MOCK'}")
    with st.expander("Demo administration"):
        confirm_reset = st.checkbox("Confirm reset")
        if st.button("Reset and reseed", disabled=not confirm_reset, use_container_width=True):
            seed(reset=True)
            st.session_state.clear()
            st.success("Demo reset complete.")
            st.rerun()

{"Dashboard": dashboard, "Exception Queue": exception_queue, "Approval Console": approval_console, "Agent Trace / Audit": audit_trace}[
    page
]()
