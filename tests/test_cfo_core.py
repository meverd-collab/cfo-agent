from __future__ import annotations
import csv
from pathlib import Path
import pytest
from cfo_agent import agents, tools

def write_csv(path: Path, headers, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=headers); w.writeheader(); w.writerows(rows)
    return path

def fixture_data(tmp_path):
    ledger=write_csv(tmp_path/"ledger.csv",["date","type","category","amount"],[
      {"date":"2026-10-01","type":"revenue","category":"sales","amount":"2000"},
      {"date":"2026-10-02","type":"cogs","category":"goods","amount":"1000"},
      {"date":"2026-10-03","type":"opex","category":"rent","amount":"200"},
      {"date":"2026-11-01","type":"revenue","category":"sales","amount":"2200"},
      {"date":"2026-11-02","type":"cogs","category":"goods","amount":"1100"},
      {"date":"2026-11-03","type":"opex","category":"rent","amount":"200"}])
    ar=write_csv(tmp_path/"ar.csv",["invoice_id","customer","amount","issue_date","due_date","status","paid_date"],[
      {"invoice_id":"A1","customer":"Client A","amount":"500","issue_date":"2026-11-01","due_date":"2026-11-10","status":"open","paid_date":""},
      {"invoice_id":"A2","customer":"Client B","amount":"300","issue_date":"2026-10-01","due_date":"2026-10-20","status":"paid","paid_date":"2026-10-25"}])
    ap=write_csv(tmp_path/"ap.csv",["bill_id","vendor","amount","issue_date","due_date","status","paid_date","flexible"],[
      {"bill_id":"P1","vendor":"Supplier A","amount":"400","issue_date":"2026-11-01","due_date":"2026-11-20","status":"open","paid_date":"","flexible":"yes"}])
    bal=write_csv(tmp_path/"balance.csv",["as_of","cash","inventory","short_term_debt","min_cash_buffer","monthly_fixed_cash_costs","monthly_debt_service"],[
      {"as_of":"2026-11-30","cash":"1000","inventory":"500","short_term_debt":"200","min_cash_buffer":"800","monthly_fixed_cash_costs":"300","monthly_debt_service":"50"}])
    return ledger,ar,ap,bal

def load_all(paths):
    ledger,ar,ap,bal=paths
    return tools.load_ledger(ledger),tools.load_docs(ar,"invoice_id","customer"),tools.load_docs(ap,"bill_id","vendor"),tools.load_balance(bal)

def test_loaders_and_supervisor_run(tmp_path):
    r=agents.supervisor(*load_all(fixture_data(tmp_path)))
    assert len(r.pnl)==2 and len(r.scenarios)==3 and len(r.scenarios[0].weeks)==13

def test_pnl_arithmetic(tmp_path):
    ledger,*_=load_all(fixture_data(tmp_path)); p=tools.monthly_pnl(ledger,"2026-11")
    assert p.revenue==2200 and p.gross_profit==1100 and p.net_profit==900

def test_cash_identity_each_week(tmp_path):
    ledger,ar,ap,bal=load_all(fixture_data(tmp_path)); r=agents.supervisor(ledger,ar,ap,bal)
    for s in r.scenarios:
        cash=bal.cash
        for w in s.weeks:
            cash = round(cash + w.inflow - w.outflow, 2)
            assert abs(cash-w.closing_cash)<0.01

def test_opening_cash_below_buffer_creates_gap(tmp_path):
    ledger,ar,ap,bal=load_all(fixture_data(tmp_path)); bal.cash=100; bal.min_cash_buffer=800
    q=agents.supervisor(ledger,ar,ap,bal).liquidity
    assert q.status=="RED" and q.funding_gap>=700 and q.first_breach_week==0

def test_green_when_cash_is_ample(tmp_path):
    ledger,ar,ap,bal=load_all(fixture_data(tmp_path)); bal.cash=100000
    q=agents.supervisor(ledger,ar,ap,bal).liquidity
    assert q.status=="GREEN" and q.funding_gap==0

def test_invalid_date_format_rejected():
    with pytest.raises(ValueError): tools.d("20261130")

def test_negative_or_non_numeric_amount_rejected(tmp_path):
    p=write_csv(tmp_path/"ledger.csv",["date","type","category","amount"],[
      {"date":"2026-11-01","type":"revenue","category":"sales","amount":"-10"}])
    with pytest.raises(ValueError,match="non-negative"): tools.load_ledger(p)

def test_invalid_ledger_type_rejected(tmp_path):
    p=write_csv(tmp_path/"ledger.csv",["date","type","category","amount"],[
      {"date":"2026-11-01","type":"cash","category":"sales","amount":"10"}])
    with pytest.raises(ValueError,match="unsupported type"): tools.load_ledger(p)

def test_open_invoice_cannot_have_paid_date(tmp_path):
    p=write_csv(tmp_path/"ar.csv",["invoice_id","customer","amount","issue_date","due_date","status","paid_date"],[
      {"invoice_id":"A1","customer":"Client","amount":"10","issue_date":"2026-11-01","due_date":"2026-11-10","status":"open","paid_date":"2026-11-12"}])
    with pytest.raises(ValueError,match="cannot have paid_date"): tools.load_docs(p,"invoice_id","customer")

def test_paid_invoice_requires_paid_date(tmp_path):
    p=write_csv(tmp_path/"ar.csv",["invoice_id","customer","amount","issue_date","due_date","status","paid_date"],[
      {"invoice_id":"A1","customer":"Client","amount":"10","issue_date":"2026-11-01","due_date":"2026-11-10","status":"paid","paid_date":""}])
    with pytest.raises(ValueError,match="paid_date is required"): tools.load_docs(p,"invoice_id","customer")

def test_due_date_cannot_precede_issue_date(tmp_path):
    p=write_csv(tmp_path/"ar.csv",["invoice_id","customer","amount","issue_date","due_date","status","paid_date"],[
      {"invoice_id":"A1","customer":"Client","amount":"10","issue_date":"2026-11-10","due_date":"2026-11-01","status":"open","paid_date":""}])
    with pytest.raises(ValueError,match="due_date is before"): tools.load_docs(p,"invoice_id","customer")

def test_duplicate_document_id_rejected(tmp_path):
    p=write_csv(tmp_path/"ar.csv",["invoice_id","customer","amount","issue_date","due_date","status","paid_date"],[
      {"invoice_id":"A1","customer":"Client","amount":"10","issue_date":"2026-11-01","due_date":"2026-11-10","status":"open","paid_date":""},
      {"invoice_id":"A1","customer":"Client","amount":"20","issue_date":"2026-11-02","due_date":"2026-11-11","status":"open","paid_date":""}])
    with pytest.raises(ValueError,match="duplicated"): tools.load_docs(p,"invoice_id","customer")


def test_net_working_capital_includes_cash_and_short_term_debt(tmp_path):
    ledger, ar, ap, bal = load_all(fixture_data(tmp_path))
    wc = agents.working_capital_agent(ledger, ar, ap, bal)
    assert wc.net_working_capital == 1000 + 500 + 500 - 400 - 200


def test_liquidity_ratios_are_unavailable_without_current_liabilities(tmp_path):
    ledger, ar, _, bal = load_all(fixture_data(tmp_path))
    bal.short_term_debt = 0
    wc = agents.working_capital_agent(ledger, ar, [], bal)
    assert wc.current_ratio is None
    assert wc.quick_ratio is None


def test_paid_document_after_report_date_is_rejected(tmp_path):
    p = write_csv(tmp_path / "ar.csv",
        ["invoice_id", "customer", "amount", "issue_date", "due_date", "status", "paid_date"], [
        {"invoice_id": "A1", "customer": "Client", "amount": "10",
         "issue_date": "2026-11-01", "due_date": "2026-11-10",
         "status": "paid", "paid_date": "2026-12-01"}])
    with pytest.raises(ValueError, match="after report date"):
        tools.load_docs(p, "invoice_id", "customer", as_of="2026-11-30")


@pytest.mark.parametrize("month", ["202611", "2026-13", "2026-00", "2026-1"])
def test_invalid_report_month_rejected(month):
    with pytest.raises(ValueError, match="YYYY-MM"):
        tools.monthly_pnl([], month)


def test_forecast_minimum_includes_opening_cash():
    from cfo_agent.models import Balance
    bal = Balance("2026-11-30", 100, 0, 0, 50, 0, 0)
    wc = agents.working_capital_agent([], [], [], bal)
    scenarios = agents.forecast_agent([], [], [], bal, wc)
    assert all(s.min_cash == 100 and s.min_week == 0 for s in scenarios)


def test_as_of_override_must_match_balance_snapshot():
    assert tools.resolve_as_of("2026-11-30", "2026-11-30") == "2026-11-30"
    with pytest.raises(ValueError, match="must match balance.csv"):
        tools.resolve_as_of("2026-11-30", "2026-12-01")


@pytest.mark.parametrize(
    ("days_after", "expected_week"),
    [(1, 1), (6, 1), (7, 1), (8, 2), (13, 2), (14, 2), (15, 3), (91, 13), (92, 14)],
)
def test_week_index_respects_seven_day_boundaries(days_after, expected_week):
    from datetime import date, timedelta

    as_of = date(2026, 11, 30)
    assert tools.week_index(as_of + timedelta(days=days_after), as_of) == expected_week


def test_week_index_keeps_past_and_report_date_in_first_bucket():
    from datetime import date, timedelta

    as_of = date(2026, 11, 30)
    assert tools.week_index(as_of, as_of) == 1
    assert tools.week_index(as_of - timedelta(days=1), as_of) == 1


def test_working_capital_day_metrics_are_unavailable_without_denominators():
    from cfo_agent.models import Balance

    bal = Balance("2026-11-30", 1000, 500, 0, 800, 300, 0)
    wc = agents.working_capital_agent([], [], [], bal)
    assert wc.dso is None
    assert wc.dio is None
    assert wc.dpo is None
    assert wc.ccc is None

    scenarios = agents.forecast_agent([], [], [], bal, wc)
    assert len(scenarios) == 3
    assert all(len(s.weeks) == 13 for s in scenarios)


def test_report_formats_unavailable_working_capital_days_as_na():
    from cfo_agent.report import _days

    assert _days(None) == "N/A"
    assert _days(12.34) == "12.3"


def test_fallback_summary_handles_unavailable_ccc():
    from cfo_agent.explain import _fallback
    from cfo_agent.models import Balance

    bal = Balance("2026-11-30", 1000, 500, 0, 800, 300, 0)
    rep = agents.supervisor([], [], [], bal, month="2026-11")
    summary = _fallback(rep)
    assert "CCC N/A" in summary


def test_zero_revenue_month_has_unavailable_margins():
    pnl = tools.monthly_pnl([], "2026-11")
    assert pnl.gross_margin is None
    assert pnl.net_margin is None


def test_latest_month_requires_explicit_month_for_empty_ledger():
    with pytest.raises(ValueError, match="set REPORT_MONTH explicitly"):
        tools.latest_month([])


def test_opening_buffer_breach_does_not_recommend_deferring_distant_bills():
    from cfo_agent.models import Balance, Doc

    bal = Balance("2026-11-30", 100, 0, 0, 800, 0, 0)
    distant_bill = Doc("P-FAR", "Supplier Far", 1000, "2026-11-01", "2027-02-15",
                       "open", "", True)
    wc = agents.working_capital_agent([], [], [distant_bill], bal)
    scenarios = agents.forecast_agent([], [], [distant_bill], bal, wc)
    liquidity = agents.liquidity_agent(bal, wc, scenarios, [distant_bill])

    assert liquidity.first_breach_week == 0
    assert not any("Supplier Far" in action for action in liquidity.actions)


def test_liquidity_gap_does_not_double_count_forecasted_overdue_collections():
    from cfo_agent.models import Balance, Doc

    bal = Balance("2026-11-30", 1000, 0, 0, 800, 300, 0)
    overdue_invoice = Doc("AR-OLD", "Customer Old", 1000, "2026-07-01", "2026-07-15",
                          "open", "", False)
    wc = agents.working_capital_agent([], [overdue_invoice], [], bal)
    scenarios = agents.forecast_agent([], [overdue_invoice], [], bal, wc)
    liquidity = agents.liquidity_agent(bal, wc, scenarios, [])

    assert liquidity.funding_gap == pytest.approx(474.99)
    assert any("Customer Old" in action for action in liquidity.actions)
    assert any("Still short by about 475" in action for action in liquidity.actions)


def test_synthetic_scenarios_apply_distinct_collection_timing_and_cash_outcomes():
    from cfo_agent.models import Balance, Doc, LedgerRow

    as_of = "2026-11-30"
    ledger = [
        LedgerRow("2026-10-01", "revenue", "sales", 3000),
        LedgerRow("2026-11-01", "revenue", "sales", 3000),
        LedgerRow("2026-11-20", "revenue", "sales", 3000),
    ]
    invoice = Doc("AR-SYN", "Synthetic Customer", 9000, "2026-11-20", "2026-12-01",
                  "open", "", False)
    bal = Balance(as_of, 1000, 0, 0, 500, 0, 0)

    wc = agents.working_capital_agent(ledger, [invoice], [], bal)
    base, downside, upside = agents.forecast_agent(ledger, [invoice], [], bal, wc)

    # The same open invoice is collected earlier in upside and later in downside.
    assert base.weeks[1].inflow == pytest.approx(8730)
    assert downside.weeks[1].inflow == pytest.approx(0)
    assert downside.weeks[3].inflow == pytest.approx(7857)
    assert upside.weeks[0].inflow == pytest.approx(8730)

    # Upside includes one additional future-sales collection within the horizon;
    # downside receives less on the existing receivable than base.
    assert downside.weeks[-1].closing_cash < base.weeks[-1].closing_cash
    assert upside.weeks[-1].closing_cash > base.weeks[-1].closing_cash
    assert all(len(s.weeks) == 13 for s in (base, downside, upside))


def test_scenario_parameters_are_explicit_and_ordered():
    assert agents.SCENARIOS == [
        ("base", 1.00, 0, 1.00),
        ("downside", 0.85, 15, 0.90),
        ("upside", 1.10, -5, 1.00),
    ]


def test_csv_loader_reports_missing_required_columns(tmp_path):
    p = tmp_path / "ledger.csv"
    p.write_text("date,type,amount\\n2026-11-01,revenue,10\\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing required columns: category"):
        tools.load_ledger(p)


def test_csv_loader_rejects_duplicate_column_names(tmp_path):
    p = tmp_path / "ledger.csv"
    p.write_text("date,type,category,amount,amount\\n2026-11-01,revenue,sales,10,20\\n",
                 encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate column names"):
        tools.load_ledger(p)


def test_csv_loader_rejects_rows_with_extra_values(tmp_path):
    p = tmp_path / "ledger.csv"
    p.write_text("date,type,category,amount\\n2026-11-01,revenue,sales,10,unexpected\\n",
                 encoding="utf-8")
    with pytest.raises(ValueError, match="more values than the header"):
        tools.load_ledger(p)


def test_balance_loader_reports_missing_required_columns(tmp_path):
    p = tmp_path / "balance.csv"
    p.write_text("as_of,cash,inventory\\n2026-11-30,100,20\\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing required columns"):
        tools.load_balance(p)


def test_csv_loader_accepts_utf8_bom(tmp_path):
    p = tmp_path / "ledger.csv"
    p.write_text("\\ufeffdate,type,category,amount\\n2026-11-01,revenue,sales,10\\n",
                 encoding="utf-8")
    rows = tools.load_ledger(p)
    assert len(rows) == 1 and rows[0].amount == 10
