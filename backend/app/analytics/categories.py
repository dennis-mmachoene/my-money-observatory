"""Category taxonomy and the rule-based categoriser.

Money Observatory keeps its OWN category list, separate from the bank's.
Bank categories are a useful hint, but they are sometimes wrong (a staff
canteen labelled "Doctors & Therapists"), and they change between statement
versions. Our list stays stable so trends over years remain comparable.

Order of trust when choosing a category:
    1. the user's own correction          (category_source = "user", never overwritten)
    2. a merchant/description rule        (confidence 0.95); personal rules from the
       git-ignored backend/local_rules.json are checked first
    3. a mapping of the bank's category    (confidence 0.80)
    4. a fallback from the transaction type (confidence 0.40, flagged for review)

A machine learning model (app/ml/classifier.py) learns from these labels and
the user's corrections. It may relabel only rows the rules were unsure about
(confidence below 0.8), marks them category_source = "model", and never
touches the user's own choices.
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Category:
    key: str
    label: str
    group: str  # see GROUPS
    fixed: bool = False  # usually the same amount every month (contracts, debit orders)


# Groups answer "what kind of money is this?"
GROUPS = {
    "income": "Income",
    "essential": "Essentials",
    "obligation": "Obligations (family support and debt)",
    "discretionary": "Lifestyle (discretionary)",
    "unclear": "Unclear (cash and payments to people)",
    "fees": "Bank fees",
    "saving": "Saving and investing",
    "transfer": "Moves between your own accounts",
}

CATEGORIES: dict[str, Category] = {
    c.key: c
    for c in [
        # income
        Category("salary", "Salary", "income"),
        Category("bursary_stipend", "Bursary or stipend", "income"),
        Category("government_grant", "Government grant", "income"),
        Category("money_from_people", "Money from people", "income"),
        Category("refund", "Refunds", "income"),
        Category("interest", "Interest", "income"),
        Category("cash_deposit", "Cash deposits", "income"),
        Category("betting_winnings", "Betting winnings", "income"),
        Category("other_income", "Other income", "income"),
        # essentials
        Category("groceries", "Groceries", "essential"),
        Category("electricity", "Electricity", "essential"),
        Category("cellphone_data", "Airtime and data", "essential"),
        Category("internet_phone", "Internet and phone contracts", "essential", fixed=True),
        Category("medical_aid", "Medical aid", "essential", fixed=True),
        Category("health", "Health and pharmacy", "essential"),
        Category("education", "Education", "essential"),
        Category("public_transport", "Public transport", "essential"),
        Category("fuel", "Fuel", "essential"),
        Category("insurance", "Insurance", "essential", fixed=True),
        Category("government_fees", "Licences and government fees", "essential"),
        Category("home_maintenance", "Home maintenance", "essential"),
        # obligations
        Category("family_support", "Family support", "obligation"),
        Category("debt_repayment", "Accounts, credit and buy-now-pay-later", "obligation", fixed=True),
        # discretionary
        Category("takeaways", "Takeaways and food delivery", "discretionary"),
        Category("restaurants", "Restaurants", "discretionary"),
        Category("alcohol", "Alcohol and taverns", "discretionary"),
        Category("going_out", "Events and going out", "discretionary"),
        Category("ride_hailing", "Bolt and Uber rides", "discretionary"),
        Category("clothing", "Clothing and shoes", "discretionary"),
        Category("sport_fitness", "Sport and fitness", "discretionary"),
        Category("online_shopping", "Online shopping", "discretionary"),
        Category("subscriptions", "Subscriptions and apps", "discretionary", fixed=True),
        Category("betting", "Betting and lottery", "discretionary"),
        Category("home_goods", "Furniture and home goods", "discretionary"),
        Category("personal_care", "Personal care", "discretionary"),
        Category("gifts_donations", "Gifts and donations", "discretionary"),
        Category("holiday", "Travel and holidays", "discretionary"),
        # unclear
        Category("cash", "Cash withdrawals and cash sends", "unclear"),
        Category("payments_to_people", "Payments to people", "unclear"),
        Category("uncategorised", "Not yet categorised", "unclear"),
        # other
        Category("bank_fees", "Bank fees", "fees"),
        Category("investing", "Investing and trading", "saving"),
        Category("internal_transfer", "Own-account transfers", "transfer"),
    ]
}

# (pattern on description, category). First match wins. Applied before bank categories.
MERCHANT_RULES: list[tuple[re.Pattern, str]] = [
    (re.compile(p, re.I), cat)
    for p, cat in [
        (r"\bsalary\b|\bwage\b|payroll", "salary"),
        (r"stipend|fundi|bursary|nsfas", "bursary_stipend"),
        (r"sassa", "government_grant"),
        (r"betway|hollywoodbets|supabets|lotto|ithuba|voucher purchase: ott|\(ott\)|ott \(", "betting"),
        (
            r"uber eats|mr d\b|mr\.? delivery|\bmrd\b|debonairs|kfc|steers|mcdonalds|hungry lion|king pie|"
            r"chicken licken|fat cake|krispy kreme|wimpy|nando|roman'?s pizza|food factory|braai corner|"
            r"canteen|mr chips",
            "takeaways",
        ),
        (r"\bbolt\b|dl\*bolt|dlo\*bolt|\buber\b|indriver", "ride_hailing"),
        (r"gautrain|greyhound|intercape|putco|metrorail", "public_transport"),
        (
            r"netflix|spotify|showmax|apple\.com|anthropic|claude\.ai|youtube|reelshort|dstv",
            "subscriptions",
        ),
        (r"takealot|shein|temu|amazon|superbalist|globale|nike swords", "online_shopping"),
        (r"payjustnow|pay just now|pm8@intdeb|tfgaccount|railway furn|store account", "debt_repayment"),
        (r"rcg markets|paystack \*rcg|luno|first world trader|easy equities|easyequities", "investing"),
        (r"virgin act|planet fitness", "sport_fitness"),
        (r"discovery health|bonitas|momentum health|medshield|bestmed|fedhealth|compcare", "medical_aid"),
        (r"telkom|rain\b|afrihost|vumatel|openserve", "internet_phone"),
        (r"clicks|dis-chem|pharmacy|medirite", "health"),
        (r"liquor|tavern|tops |ultra liquors|\bbar\b|lounge", "alcohol"),
        (r"computicket|quicket|all events|open tickets|stadium management", "going_out"),
        (r"motor vehicle license|home affairs|psira|minister of p", "government_fees"),
        (r"^mama\b", "family_support"),
    ]
]

LOCAL_RULES_DEFAULT = Path(__file__).resolve().parents[2] / "local_rules.json"


def load_local_rules(path: str | Path | None = None) -> list[tuple[re.Pattern, str]]:
    """Personal rules kept out of git (payee names, local shops, your employer's payroll reference).

    File format (backend/local_rules.json, or the path in MMO_LOCAL_RULES):
        [{"pattern": "my employer payroll ref", "category": "salary"}, ...]
    Invalid entries are skipped with a warning; an unknown category is never accepted.
    """
    target = Path(path or os.environ.get("MMO_LOCAL_RULES") or LOCAL_RULES_DEFAULT)
    if not target.is_file():
        return []
    try:
        entries = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        log.warning("Ignoring local rules file %s: %s", target, exc)
        return []
    rules: list[tuple[re.Pattern, str]] = []
    for i, entry in enumerate(entries if isinstance(entries, list) else []):
        try:
            pattern, category = entry["pattern"], entry["category"]
            if category not in CATEGORIES:
                raise ValueError(f"unknown category {category!r}")
            rules.append((re.compile(pattern, re.I), category))
        except (KeyError, TypeError, ValueError, re.error) as exc:
            log.warning("Skipping local rule %d in %s: %s", i, target, exc)
    return rules


LOCAL_RULES: list[tuple[re.Pattern, str]] = load_local_rules()

# Capitec category -> our category.
BANK_MAP: dict[str, str] = {
    "groceries": "groceries",
    "electricity": "electricity",
    "cellphone": "cellphone_data",
    "telephone": "internet_phone",
    "medical aid": "medical_aid",
    "pharmacy": "health",
    "doctors & therapists": "health",
    "education": "education",
    "public transport": "public_transport",
    "fuel": "fuel",
    "life insurance": "insurance",
    "licence": "government_fees",
    "home maintenance": "home_maintenance",
    "home improvements": "home_maintenance",
    "children & dependants": "family_support",
    "allowance": "family_support",
    "store account payments": "debt_repayment",
    "other loans & accounts": "debt_repayment",
    "takeaways": "takeaways",
    "restaurants": "restaurants",
    "alcohol": "alcohol",
    "going out": "going_out",
    "activities": "going_out",
    "movies": "going_out",
    "other transport": "ride_hailing",
    "clothing & shoes": "clothing",
    "sport & hobbies": "sport_fitness",
    "online store": "online_shopping",
    "digital subscriptions": "subscriptions",
    "software/games": "subscriptions",
    "betting/lottery": "betting",
    "furniture & appliances": "home_goods",
    "other household": "home_goods",
    "personal care": "personal_care",
    "other personal & family": "personal_care",
    "gifts": "gifts_donations",
    "donations": "gifts_donations",
    "holiday": "holiday",
    "cash withdrawal": "cash",
    "digital payments": "payments_to_people",
    "investments": "investing",
    "other savings & investments": "investing",
    "fees": "bank_fees",
    "interest": "interest",
    "refunds": "refund",
    "cash deposit": "cash_deposit",
    "pension": "government_grant",
    "wage": "salary",
    "salary": "salary",
}

PERSON_RE = re.compile(r"^(mr|mrs|ms|dr)?\.?\s*([a-z]\.?\s+)?[a-z][a-z'\-]+(\s+[a-z][a-z'\-]+)?$", re.I)


@dataclass(frozen=True)
class CategoryResult:
    category: str
    source: str  # "rule"
    confidence: float


def categorise(
    *,
    description: str,
    merchant: str | None,
    amount_cents: int,
    tx_type: str,
    bank_category: str | None,
    is_internal_transfer: bool,
    is_fee: bool,
) -> CategoryResult:
    """Pick a category for one transaction using deterministic rules."""
    if is_internal_transfer:
        return CategoryResult("internal_transfer", "rule", 0.95)
    if is_fee or tx_type == "fee":
        return CategoryResult("bank_fees", "rule", 0.99)
    if tx_type == "interest":
        return CategoryResult("interest", "rule", 0.99)
    if tx_type == "refund" and amount_cents > 0:
        return CategoryResult("refund", "rule", 0.9)

    incoming = amount_cents > 0
    text = f"{description} {merchant or ''}"
    for pattern, cat in (*LOCAL_RULES, *MERCHANT_RULES):
        if pattern.search(text):
            if incoming and CATEGORIES[cat].group != "income":
                if cat == "betting":
                    return CategoryResult("betting_winnings", "rule", 0.9)
                if cat in {"online_shopping", "subscriptions", "takeaways"}:
                    return CategoryResult("refund", "rule", 0.8)
                continue
            if not incoming and CATEGORIES[cat].group == "income":
                continue
            return CategoryResult(cat, "rule", 0.95)

    if incoming:
        mapped = BANK_MAP.get((bank_category or "").strip().lower())
        if mapped and CATEGORIES[mapped].group == "income":
            return CategoryResult(mapped, "rule", 0.8)
        if tx_type == "cash_deposit":
            return CategoryResult("cash_deposit", "rule", 0.9)
        if tx_type in {"incoming_payment", "payshap_in"} and merchant and PERSON_RE.match(merchant.strip()):
            return CategoryResult("money_from_people", "rule", 0.7)
        return CategoryResult("other_income", "rule", 0.5)

    if tx_type in {"atm_withdrawal", "cash_send"}:
        return CategoryResult("cash", "rule", 0.95)
    mapped = BANK_MAP.get((bank_category or "").strip().lower())
    if mapped and CATEGORIES[mapped].group != "income":
        return CategoryResult(mapped, "rule", 0.8)
    if tx_type in {"instant_payment", "payshap_out", "eft_out"}:
        return CategoryResult("payments_to_people", "rule", 0.6)
    if tx_type == "prepaid":
        return CategoryResult("cellphone_data", "rule", 0.7)
    return CategoryResult("uncategorised", "rule", 0.4)


def group_of(category: str | None) -> str:
    return CATEGORIES[category].group if category in CATEGORIES else "unclear"
