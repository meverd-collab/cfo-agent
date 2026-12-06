"""Mission-scoped, evidence-preserving specialist analysis for MEVERD pilot reports."""
from __future__ import annotations
import argparse, json
from datetime import datetime, timezone
from pathlib import Path

UNIT_ECONOMICS_FIELDS = {
    "procurement": {"buy_sku_id", "purchase_price"},
    "sales": {"sell_sku_id", "selling_price", "demand_evidence_status", "demand_source_ids"},
    "data_analyst": {"sku_match_confirmed", "sell_unit"},
    "warehouse_logistics": {"costs"},
    "cfo": {"fixed_cost_per_period"},
}

def extract_unit_economics_inputs(manager: str, source: dict) -> list[dict]:
    """Pass through explicit manager-owned structured inputs; never infer values."""
    raw = source.get("unit_economics_inputs", [])
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        raise ValueError("unit_economics_inputs must be a list")
    allowed = UNIT_ECONOMICS_FIELDS.get(manager)
    if allowed is None:
        raise ValueError("manager has no unit-economics input ownership")
    cleaned = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("each unit-economics input must be an object")
        candidate_id = item.get("candidate_id")
        if not isinstance(candidate_id, str) or not candidate_id.strip():
            raise ValueError("unit-economics input requires candidate_id")
        foreign = set(item) - (allowed | {"candidate_id"})
        if foreign:
            raise ValueError("unit-economics input contains fields outside manager ownership: " + ", ".join(sorted(foreign)))
        cleaned.append(dict(item))
    return cleaned

KPI_OWNER_BY_ID = {
    "qualified_opportunities": "strategy",
    "verified_supplier_quotes": "procurement",
    "confirmed_buyer_demand": "sales",
    "orders_confirmed": "sales",
    "revenue_realized": "cfo",
    "gross_margin_realized": "cfo",
    "cash_balance": "cfo",
    "inventory_turnover": "warehouse_logistics",
    "return_rate": "operations",
    "on_time_delivery_rate": "warehouse_logistics",
    "evidence_completeness": "quality_risk",
    "manager_report_acceptance": "operations",
}


def extract_manager_kpi_records(manager: str, source: dict) -> list[dict]:
    """Pass through only explicit, manager-owned KPI records; never derive metrics."""
    raw = source.get("kpi_records")
    if raw is None:
        payload = source.get("payload", {})
        raw = payload.get("kpi_records", []) if isinstance(payload, dict) else []
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        raise ValueError("kpi_records must be an array")
    if raw and source.get("demo_mode") is True:
        raise ValueError("demo/synthetic source reports cannot submit KPI actuals")
    mission_id = source.get("mission_id")
    if not isinstance(mission_id, str) or not mission_id.strip():
        raise ValueError("mission_id is required for KPI records")
    accepted = []
    required_text = (
        "record_id", "mission_id", "kpi_id", "kind", "unit",
        "period_start", "period_end", "observed_at",
    )
    for index, record in enumerate(raw):
        if not isinstance(record, dict):
            raise ValueError(f"kpi_records[{index}] must be an object")
        if any(not isinstance(record.get(field), str) or not record[field].strip()
               for field in required_text):
            raise ValueError(f"kpi_records[{index}] has missing/invalid required text fields")
        if record["mission_id"] != mission_id:
            raise ValueError(f"kpi_records[{index}] mission_id mismatch")
        if KPI_OWNER_BY_ID.get(record["kpi_id"]) != manager:
            raise ValueError(f"kpi_records[{index}] KPI is not owned by manager {manager}")
        if "value" not in record:
            raise ValueError(f"kpi_records[{index}].value is required")
        source_ids = record.get("source_ids")
        if not isinstance(source_ids, list) or not source_ids or any(
            not isinstance(item, str) or not item.strip() for item in source_ids
        ):
            raise ValueError(f"kpi_records[{index}].source_ids must be a non-empty string array")
        source_record_ids = record.get("source_record_ids", [])
        if not isinstance(source_record_ids, list) or any(
            not isinstance(item, str) or not item.strip() for item in source_record_ids
        ):
            raise ValueError(f"kpi_records[{index}].source_record_ids must be a string array")
        if record.get("currency") is not None and not isinstance(record["currency"], str):
            raise ValueError(f"kpi_records[{index}].currency must be text")
        accepted.append(dict(record))
    return accepted


def extract_sales_funnel_events(manager: str, source: dict) -> list[dict]:
    """Pass through only finance-owned payment confirmation records."""
    if manager != "cfo" or not isinstance(source, dict) or source.get("manager_id") != manager:
        raise ValueError("payment events are restricted to cfo")
    raw = source.get("sales_funnel_events")
    if raw is None:
        payload = source.get("payload", {})
        raw = payload.get("sales_funnel_events", []) if isinstance(payload, dict) else []
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        raise ValueError("sales_funnel_events must be an array")
    accepted = []
    for index, event in enumerate(raw):
        if not isinstance(event, dict) or event.get("stage") != "paid":
            raise ValueError(f"sales_funnel_events[{index}] contains a stage not owned by CFO")
        if event.get("mission_id") != source.get("mission_id"):
            raise ValueError(f"sales_funnel_events[{index}] mission_id mismatch")
        required = ("event_id", "lead_id", "observed_at", "source_id", "source_url",
                    "payment_id", "payment_record_id", "currency")
        if any(not isinstance(event.get(key), str) or not event[key].strip() for key in required):
            raise ValueError(f"sales_funnel_events[{index}] missing payment identity/provenance")
        if not event["source_url"].startswith("https://"):
            raise ValueError(f"sales_funnel_events[{index}] source_url must use HTTPS")
        try:
            observed = datetime.fromisoformat(event["observed_at"].replace("Z", "+00:00"))
        except ValueError:
            raise ValueError(f"sales_funnel_events[{index}] observed_at must be ISO-8601") from None
        if observed.tzinfo is None or observed.utcoffset() is None:
            raise ValueError(f"sales_funnel_events[{index}] observed_at must be timezone-aware")
        amount = event.get("amount")
        if isinstance(amount, bool) or not isinstance(amount, (int, float)) or amount <= 0:
            raise ValueError(f"sales_funnel_events[{index}] amount must be positive")
        evidence_ids = event.get("evidence_ids")
        if not isinstance(evidence_ids, list) or not evidence_ids or any(
            not isinstance(item, str) or not item.strip() for item in evidence_ids
        ) or event["payment_record_id"] not in evidence_ids:
            raise ValueError(f"sales_funnel_events[{index}] payment record must be in evidence_ids")
        keys = ("event_id", "mission_id", "lead_id", "stage", "observed_at",
                "source_id", "source_url", "evidence_ids", "payment_id",
                "payment_record_id", "currency", "amount")
        accepted.append({key: event[key] for key in keys})
    return accepted


def analyse(manager: str, source: dict) -> dict:
    if manager not in {"procurement","sales","cfo","data_analyst"}: raise ValueError("unsupported specialist")
    if source.get("manager_id") != manager: raise ValueError("source report manager_id mismatch")
    if source.get("demo_mode") is True: raise ValueError("demo report cannot be analysed as real")
    evidence=source.get("evidence",[])
    if not isinstance(evidence,list): raise ValueError("evidence must be a list")
    observed=[e for e in evidence if isinstance(e,dict) and e.get("source") and e.get("captured_at") and (e.get("evidence_status") in {"observed","independently_validated","formal_quote","transaction_confirmed"} or e.get("verified") is True) and e.get("mode") not in {"demo","synthetic"}]
    verified=[e for e in observed if e.get("verified") is True]
    findings=source.get("findings",{})
    missing=source.get("missing_inputs",[])
    if not isinstance(findings,dict) or not isinstance(missing,list): raise ValueError("source report findings/missing_inputs have invalid shape")
    result={"schema_version":"meverd.manager-report.v1","mission_id":source["mission_id"],"task_id":source.get("task_id",source["mission_id"]+"-"+manager.upper()),
      "manager_id":manager,"status":"partial_needs_validation","execution_mode":"specialist_analysis",
      "manager_workflow_executed":True,"analysis_performed":True,"execution_performed":False,"demo_mode":False,
      "generated_at":datetime.now(timezone.utc).isoformat(),"source_report_producer":source.get("producer"),
      "evidence":observed,"verified_evidence":verified,"observed_evidence_count":len(observed),"unit_economics_inputs":extract_unit_economics_inputs(manager, source),"findings":{},"outputs":["output/manager-report.json","output/manager-report.md"],
      "missing_inputs":missing,"risks":[],"recommendations":[],"external_actions_performed":False,"approval_requests":[]}
    if manager=="procurement":
        result["findings"]={"public_supplier_candidates_reported":int(findings.get("supplier_candidates",len(verified))),
          "public_evidence_items":len(observed),"independently_verified_evidence_items":len(verified),"formal_quotes_received":int(findings.get("formal_quotes_received",0)),
          "credit_terms_verified":int(findings.get("credit_terms_verified",0)),"freight_quotes_received":int(findings.get("freight_quotes_received",0)),
          "analysis":"Public listings establish supplier discovery only. They do not establish current stock, price validity, product equivalence, credit or delivery."}
        result["risks"]=["public listings may be stale","product specifications may not match","availability and credit terms are unverified"]
        result["recommendations"]=["Compare candidates against one fixed specification: 50 mm width, 90-yard length, thickness/micron, roll weight, adhesive type and carton quantity.","Keep purchase blocked until dated written quotes, stock confirmation, freight, sample test and credit terms are documented."]
    elif manager=="sales":
        leads=int(findings.get("public_leads_identified",0)); buyers=int(findings.get("verified_buyers",0)); contacted=int(findings.get("contacted",0)); demand=int(findings.get("customer_demand_confirmed",0))
        result["findings"]={"public_business_leads":leads,"verified_buyers":buyers,"contacted_with_permission":contacted,"confirmed_demand":demand,
          "conversion_rate":"not calculable: no verified buyer/contact outcomes","analysis":"A public business lead is a prospecting hypothesis, not proof of tape consumption or purchasing intent."}
        result["risks"]=["directory entries may be stale","industry fit does not prove tape consumption","no customer demand is confirmed"]
        result["recommendations"]=["Prioritize carton makers, fulfillment/warehouse operators and wholesalers as hypotheses, then verify actual tape use and monthly consumption.","Prepare a discovery script, but do not contact prospects until owner approval."]
    elif manager=="cfo":
        result["findings"]={"profitability_calculated":False,"break_even_calculated":False,"cash_capacity_verified":False,
          "formal_quotes_available":int(findings.get("formal_supplier_quotes",0))>0,
          "analysis":"Unit economics cannot be calculated without current purchase price, freight, selling price, fees, returns, taxes, payment terms and approved cash budget."}
        result["risks"]=["unpriced freight and selling costs can erase gross margin","cash conversion and credit terms are unknown","unverified prices must not be used as committed costs"]
        result["recommendations"]=["Build landed-cost and contribution-margin scenarios only after comparable written quotes and channel costs arrive.","Do not release working capital or recommend a purchase while required cash and payment inputs are missing."]
    else:
        products=int(findings.get("products",0)); raw=int(findings.get("raw_offer_rows",0)); unique=int(findings.get("unique_offer_rows",0))
        duplicates=int(findings.get("exact_duplicate_extra_rows",0)); reliable=int(findings.get("unique_reliable_price_observations",0))
        unreliable=int(findings.get("unreliable_prices_flagged",0)); outliers=int(findings.get("outliers_flagged_not_removed",0))
        result["findings"]={"products_observed":products,"raw_offer_rows":raw,"unique_offer_rows":unique,
          "duplicate_extra_rows":duplicates,"duplicate_share_of_raw_rows":round(duplicates/raw,4) if raw else None,
          "reliable_price_observations":reliable,"unreliable_prices_flagged":unreliable,"outliers_flagged_not_removed":outliers,
          "analysis":"The observed listings are a price-discovery snapshot, not transaction/sales data. Product specifications must be normalized before cross-seller comparison."}
        result["risks"]=["listings do not prove sales or demand","specification mismatch can invalidate comparisons","outliers were flagged but not removed"]
        result["recommendations"]=["Keep product-level medians separate; do not aggregate prices across brands or thicknesses.","Add a normalized SKU key and timestamp/availability fields before refreshing price benchmarks."]
    result["kpi_records"] = extract_manager_kpi_records(manager, source)
    result["sales_funnel_events"] = extract_sales_funnel_events(manager, source) if manager == "cfo" else []
    return result

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--manager",required=True,choices=["procurement","sales","cfo","data_analyst"])
    p.add_argument("--input",default="input/source-report.json")
    p.add_argument("--output",default="output")
    a=p.parse_args()
    source=json.loads(Path(a.input).read_text(encoding="utf-8"))
    report=analyse(a.manager,source)
    out=Path(a.output); out.mkdir(parents=True,exist_ok=True)
    (out/"manager-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    lines=["# Specialist analysis — "+a.manager,"","Mission: "+report["mission_id"],"Observed evidence references: "+str(len(report["evidence"]))+"; independently verified: "+str(len(report.get("verified_evidence",[]))),"","## Findings",json.dumps(report["findings"],ensure_ascii=False,indent=2),"","## Recommendations"]
    lines += ["- "+x for x in report["recommendations"]]
    lines += ["","## Missing real inputs"]+["- "+x for x in report["missing_inputs"]]
    lines += ["","No external contact, purchase, payment or contractual action was performed."]
    (out/"manager-report.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(json.dumps({"manager_id":a.manager,"mission_id":report["mission_id"],"analysis_performed":True,"verified_evidence_count":len(report.get("verified_evidence",[])),"observed_evidence_count":len(report["evidence"])}))
if __name__=="__main__": main()
