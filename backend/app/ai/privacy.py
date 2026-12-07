"""Keep people's names away from the language model.

Before anything is sent to Claude:
  * every person you pay or who pays you becomes "Person 1", "Person 2", ...
  * whoever pays your salary becomes "Your employer" (or "Employer 1", "Employer 2")
  * your own other accounts become "Your own account"
  * long digit runs (account numbers, references) become "#" (rand amounts are kept)

Businesses keep their names, because "Pick n Pay" is not personal data and the
analysis needs it. Raw statement descriptions are never sent at all.

After Claude answers, "Person 3" is swapped back to the real name, so you read
the name but Claude only ever saw "Person 3".

Aliases are numbered by total money moved (largest first), so they are stable
for the same data and Claude can refer back to them in follow-ups.
"""

from __future__ import annotations

import re

import pandas as pd

from app.analytics.rules import merchant_key

# Statement types that are payments between people (or could be).
PERSON_TYPES = {"instant_payment", "payshap_out", "payshap_in", "eft_out", "incoming_payment", "cash_send"}
# Categories that mean "a person", whatever the payment type.
PERSON_CATEGORIES = {"money_from_people", "payments_to_people", "family_support"}
# A person-type payment in one of these categories is most likely a business (a rule matched it).
# Anything else (unclear, other income, uncategorised) is treated as a person, to be safe.
EMPLOYER_CATEGORIES = {"salary", "bursary_stipend"}
OWN_ACCOUNT_TYPES = {"own_account_transfer", "savings_transfer"}
SAFE_GROUPS = {"unclear", "income"}
NOT_PEOPLE = {"government_grant", "interest", "refund", "cash_deposit", "betting_winnings"}

DIGITS = re.compile(r"(?<!R)(?<!R )\d{7,}")
ALIAS = re.compile(r"\b(Person \d{1,4})\b")
# Words that can be a payer's name on a statement but also appear in normal text: never scrubbed.
COMMON = {
    "data", "thank you", "transfer", "payment", "payments", "cash", "savings", "salary", "income", "spending",
    "groceries", "rent", "school", "fees", "other", "unknown", "person", "month", "money", "account", "employer",
    "refund", "interest", "deposit", "food", "home", "family", "gift", "loan", "atm", "mom", "dad",
}  # fmt: skip


def is_person(tx_type: str, category: str, group: str) -> bool:
    if category in PERSON_CATEGORIES:
        return True
    if tx_type not in PERSON_TYPES or category in EMPLOYER_CATEGORIES or category in NOT_PEOPLE:
        return False
    return group in SAFE_GROUPS


class Aliases:
    """The alias table for one person's data, built fresh for each question."""

    def __init__(self, df: pd.DataFrame):
        self.to_alias: dict[str, str] = {}  # merchant key -> alias
        self.to_name: dict[str, str] = {}  # "Person 3" -> name as shown on the statement
        self._words: dict[str, str] = {}  # one word of a person's name -> alias
        self._pattern: re.Pattern | None = None
        if df.empty:
            return
        keys = [merchant_key(m, None) for m in df["merchant"].fillna("")]
        data = df.assign(key=keys, size=df["amount_cents"].abs())
        data = data[data["key"] != ""]

        own = data[data["tx_type"].isin(OWN_ACCOUNT_TYPES)]
        for key in own["key"].unique():
            self.to_alias[key] = "Your own account"

        employers = data[data["category"].isin(EMPLOYER_CATEGORIES) & (data["amount_cents"] > 0)]
        totals = employers.groupby("key")["size"].sum().sort_values(ascending=False)
        for n, key in enumerate(totals.index, start=1):
            self.to_alias.setdefault(key, "Your employer" if len(totals) == 1 else f"Employer {n}")

        person = pd.Series(
            [is_person(t, c, g) for t, c, g in zip(data["tx_type"], data["category"], data["group"], strict=True)],
            index=data.index,
            dtype=bool,
        )
        people = data[person & ~data["key"].isin(list(self.to_alias))]
        totals = people.groupby("key")["size"].sum().sort_values(ascending=False)
        shown = people.groupby("key")["merchant"].agg(lambda s: s.mode().iloc[0])
        for n, key in enumerate(totals.index, start=1):
            alias = f"Person {n}"
            self.to_alias[key] = alias
            self.to_name[alias] = str(shown[key]).strip()

        # People are often typed by first name only ("how much did I send Zandi?"), so each word of a
        # person's name also maps to their alias, when only one person has that word.
        words: dict[str, set[str]] = {}
        for key, alias in self.to_alias.items():
            if alias.startswith("Person "):
                for w in key.split():
                    words.setdefault(w, set()).add(alias)
        for w, owners in words.items():
            if len(owners) == 1 and len(w) >= 4 and w not in self.to_alias:
                self._words[w] = next(iter(owners))

        names = [k for k in [*self.to_alias, *self._words] if _scrubbable(k)]
        if names:
            body = "|".join(re.escape(n).replace(r"\ ", r"\s+") for n in sorted(names, key=len, reverse=True))
            self._pattern = re.compile(rf"(?<!\w)(?:{body})(?!\w)", re.IGNORECASE)

    def payee(self, merchant: str | None) -> str:
        """The name to send for a merchant: an alias for people, the business name otherwise."""
        if not merchant:
            return "Unknown"
        return self.to_alias.get(merchant_key(merchant, None)) or DIGITS.sub("#", merchant)

    def hide(self, value):
        """Replace every known person's name in a value (str, list or dict) and mask long numbers."""
        if isinstance(value, str):
            text = DIGITS.sub("#", value)
            if self._pattern is not None:
                text = self._pattern.sub(lambda m: self._alias_for(m.group(0)), text)
            return text
        if isinstance(value, list):
            return [self.hide(v) for v in value]
        if isinstance(value, dict):
            return {k: self.hide(v) for k, v in value.items()}
        return value

    def restore(self, text: str) -> str:
        """Turn "Person 3" back into the name you know. Unknown aliases are left as they are."""
        return ALIAS.sub(lambda m: self.to_name.get(m.group(1), m.group(1)), text)

    def _alias_for(self, found: str) -> str:
        key = " ".join(found.lower().split())
        return self.to_alias.get(key) or self._words.get(key, found)


def _scrubbable(key: str) -> bool:
    return key not in COMMON and len(key) >= 3
