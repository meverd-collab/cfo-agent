from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class LedgerRow:
    date: str
    type: str  # revenue | cogs | opex | interest | tax
    category: str
    amount: float


@dataclass
class Doc:
    """An invoice (receivable) or a bill (payable)."""
    doc_id: str
    party: str
    amount: float
    issue_date: str
    due_date: str
    status: str  # open | paid
    paid_date: str
    flexible: bool = False  # payables only: can the payment be deferred?


@dataclass
class Balance:
    as_of: str
    cash: float
    inventory: float
    short_term_debt: float
    min_cash_buffer: float
    monthly_fixed_cash_costs: float
    monthly_debt_service: float


@dataclass
class PnL:
    month: str
    revenue: float
    cogs: float
    gross_profit: float
    opex: float
    ebit: float
    interest: float
    tax: float
    net_profit: float
    gross_margin: float | None
    net_margin: float | None


@dataclass
class OverdueInvoice:
    invoice_id: str
    customer: str
    amount: float
    days_overdue: int
    collect_prob: float


@dataclass
class WorkingCapital:
    receivables: float
    payables: float
    inventory: float
    net_working_capital: float
    dso: float | None
    dio: float | None
    dpo: float | None
    ccc: float | None
    current_ratio: float | None
    quick_ratio: float | None
    overdue: list[OverdueInvoice] = field(default_factory=list)
    alerts: list[str] = field(default_factory=list)


@dataclass
class WeekFlow:
    week: int
    start: str
    inflow: float
    outflow: float
    closing_cash: float


@dataclass
class Scenario:
    name: str
    revenue_factor: float
    extra_delay_days: int
    collect_factor: float
    weeks: list[WeekFlow] = field(default_factory=list)
    min_cash: float = 0.0
    min_week: int = 0


@dataclass
class Liquidity:
    status: str  # GREEN | AMBER | RED
    cash: float
    buffer: float
    runway_note: str
    funding_gap: float
    first_breach_week: int | None
    actions: list[str] = field(default_factory=list)


@dataclass
class CFOReport:
    as_of: str
    pnl: list[PnL]
    working_capital: WorkingCapital
    scenarios: list[Scenario]
    liquidity: Liquidity
    summary: str = ""
