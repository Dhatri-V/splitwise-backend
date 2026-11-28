"""Balances service: works out who owes whom from the expenses service.

Every expense is split equally between the group members. The group is the ``members`` query
parameter (comma-separated) plus everyone who paid for something; without ``members`` it is just
the payers. Money is handled in whole paise so the totals always add up.

Run: ``uvicorn services.balances:app --port 8001`` (expects the expenses API on EXPENSES_URL).
"""

import os
from typing import Any, Dict, Iterable, List, Optional

import httpx
from fastapi import Depends, FastAPI, HTTPException

EXPENSES_URL = os.environ.get("EXPENSES_URL", "http://localhost:8000").rstrip("/")
TIMEOUT_SECONDS = float(os.environ.get("BALANCES_UPSTREAM_TIMEOUT", "5"))

app = FastAPI(title="splitwise-balances")
_client = httpx.Client(timeout=TIMEOUT_SECONDS)


def get_client() -> httpx.Client:
    return _client


def _to_paise(amount: Any) -> int:
    return int(round(float(amount) * 100))


def _to_rupees(paise: int) -> float:
    return round(paise / 100, 2)


def compute_balances(expenses: Iterable[Dict[str, Any]], members: Iterable[str] = ()) -> Dict[str, Any]:
    """Net balance per member and the fewest simple payments that settle the group."""
    expenses = list(expenses)
    paid: Dict[str, int] = {}
    for expense in expenses:
        payer = str(expense["paid_by"]).strip()
        paid[payer] = paid.get(payer, 0) + _to_paise(expense["amount"])

    group = sorted({name.strip() for name in members if name.strip()} | set(paid))
    total = sum(paid.values())
    if not group:
        return {"members": [], "total": 0.0, "share": 0.0, "net": {}, "settlements": []}

    # Equal shares; any leftover paise go one each to the first members in name order.
    base, leftover = divmod(total, len(group))
    share = {name: base + (1 if index < leftover else 0) for index, name in enumerate(group)}
    net = {name: paid.get(name, 0) - share[name] for name in group}

    settlements: List[Dict[str, Any]] = []
    debtors = sorted(([name, -amount] for name, amount in net.items() if amount < 0), key=lambda item: (-item[1], item[0]))
    creditors = sorted(([name, amount] for name, amount in net.items() if amount > 0), key=lambda item: (-item[1], item[0]))
    d = c = 0
    while d < len(debtors) and c < len(creditors):
        amount = min(debtors[d][1], creditors[c][1])
        settlements.append({"from": debtors[d][0], "to": creditors[c][0], "amount": _to_rupees(amount)})
        debtors[d][1] -= amount
        creditors[c][1] -= amount
        if debtors[d][1] == 0:
            d += 1
        if creditors[c][1] == 0:
            c += 1

    return {
        "members": group,
        "total": _to_rupees(total),
        "share": _to_rupees(base),
        "net": {name: _to_rupees(amount) for name, amount in net.items()},
        "settlements": settlements,
    }


def fetch_expenses(client: httpx.Client) -> List[Dict[str, Any]]:
    try:
        response = client.get(f"{EXPENSES_URL}/expenses")
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="expenses service timed out")
    except httpx.HTTPError:
        raise HTTPException(status_code=503, detail="expenses service unavailable")
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail=f"expenses service returned {response.status_code}")
    return response.json()


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok", "service": "balances"}


@app.get("/balances")
def get_balances(members: Optional[str] = None, client: httpx.Client = Depends(get_client)) -> Dict[str, Any]:
    names = members.split(",") if members else []
    return compute_balances(fetch_expenses(client), names)
