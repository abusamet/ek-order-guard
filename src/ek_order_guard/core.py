# SPDX-License-Identifier: MIT
"""Cross-channel duplicate-order detection for Bangladesh F-commerce.

A buyer who does not get a fast reply often orders again on another
channel (Messenger, then WhatsApp, then the website). Each copy looks
like a fresh order, so the seller packs two parcels, pays courier twice,
and eats a COD return. This module clusters orders that are probably
the same purchase, explains *why* they matched, separates true
duplicates from variant changes and genuine second orders, and prices
the taka at risk if every copy ships.

Everything is offline and deterministic: the seller's own CSV in,
an explainable report out. No order is ever cancelled automatically;
the verdict is a recommendation a human confirms with the buyer.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import datetime
from difflib import SequenceMatcher

BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

ACTIVE_STATUSES = {"pending", "confirmed", "packed"}
SHIPPED_STATUSES = {"shipped", "in_transit", "out_for_delivery"}
IGNORED_STATUSES = {"cancelled", "canceled", "returned", "refunded"}
KNOWN_STATUSES = ACTIVE_STATUSES | SHIPPED_STATUSES | IGNORED_STATUSES | {"delivered"}

REQUIRED_COLUMNS = ("order_id", "ordered_at", "phone", "product")


def to_ascii_digits(text: str) -> str:
    return (text or "").translate(BANGLA_DIGITS)


def normalize_phone(raw: str) -> str:
    """Normalize a Bangladeshi mobile to 01XXXXXXXXX form.

    Accepts +8801..., 8801..., 01..., spaces, dashes and Bangla digits.
    Returns the digit string unchanged (best effort) when it does not
    look like a BD mobile, so non-BD numbers still match each other.
    """
    digits = re.sub(r"\D", "", to_ascii_digits(raw or ""))
    if digits.startswith("880") and len(digits) == 13:
        digits = "0" + digits[3:]
    elif digits.startswith("88") and len(digits) == 13:
        digits = digits[2:]
    return digits


def is_bd_mobile(phone: str) -> bool:
    return bool(re.fullmatch(r"01[3-9]\d{8}", phone or ""))


def mask_phone(phone: str) -> str:
    if len(phone) >= 7:
        return phone[:3] + "*****" + phone[-3:]
    return "***"


def normalize_text(raw: str) -> str:
    text = to_ascii_digits((raw or "").lower())
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def tokens(raw: str) -> set[str]:
    return set(normalize_text(raw).split())


def similarity(a: str, b: str) -> float:
    """0..1 blend of token Jaccard and character sequence ratio."""
    na, nb = normalize_text(a), normalize_text(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    ta, tb = set(na.split()), set(nb.split())
    jaccard = len(ta & tb) / len(ta | tb) if ta | tb else 0.0
    ratio = SequenceMatcher(None, na, nb).ratio()
    return round(max(jaccard, ratio * 0.9), 4)


def parse_time(raw: str) -> datetime | None:
    text = to_ascii_digits((raw or "").strip())
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%d %H:%M", "%Y-%m-%d", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text.replace("Z", ""))
    except ValueError:
        return None


def parse_money(raw: str) -> float:
    cleaned = re.sub(r"[^\d.]", "", to_ascii_digits(raw or ""))
    try:
        return float(cleaned) if cleaned else 0.0
    except ValueError:
        return 0.0


@dataclass
class Order:
    order_id: str
    ordered_at: datetime | None
    channel: str
    customer_name: str
    phone: str
    product: str
    variant: str
    quantity: int
    total_taka: float
    address: str
    status: str

    @property
    def is_active(self) -> bool:
        return self.status in ACTIVE_STATUSES

    @property
    def is_shipped(self) -> bool:
        return self.status in SHIPPED_STATUSES


def order_from_row(row: dict) -> Order:
    def get(*names: str) -> str:
        for name in names:
            value = row.get(name)
            if value not in (None, ""):
                return str(value).strip()
        return ""

    qty_raw = re.sub(r"\D", "", to_ascii_digits(get("quantity", "qty"))) or "1"
    status = normalize_text(get("status") or "pending").replace(" ", "_")
    return Order(
        order_id=get("order_id", "id"),
        ordered_at=parse_time(get("ordered_at", "date", "time")),
        channel=normalize_text(get("channel", "source")) or "unknown",
        customer_name=get("customer_name", "name"),
        phone=normalize_phone(get("phone", "mobile")),
        product=get("product", "item"),
        variant=get("variant", "size", "colour", "color"),
        quantity=max(1, int(qty_raw)),
        total_taka=parse_money(get("total_taka", "total", "amount")),
        address=get("address"),
        status=status if status in KNOWN_STATUSES else "pending",
    )


def load_orders(csv_text: str) -> list[Order]:
    reader = csv.DictReader(io.StringIO(csv_text))
    if reader.fieldnames is None:
        raise ValueError("CSV has no header row")
    headers = {h.strip().lower() for h in reader.fieldnames if h}
    missing = [c for c in REQUIRED_COLUMNS if c not in headers]
    if missing:
        raise ValueError(f"CSV is missing required column(s): {', '.join(missing)}")
    orders = []
    for row in reader:
        clean = {(k or "").strip().lower(): v for k, v in row.items()}
        if not any((v or "").strip() for v in clean.values()):
            continue
        orders.append(order_from_row(clean))
    return orders


@dataclass
class PairMatch:
    a: str
    b: str
    score: int
    reasons: list[str] = field(default_factory=list)


def score_pair(a: Order, b: Order, window_hours: float) -> PairMatch | None:
    """Score two orders 0..100; None means they cannot be duplicates."""
    if not a.phone or a.phone != b.phone:
        return None
    if a.ordered_at and b.ordered_at:
        gap_hours = abs((a.ordered_at - b.ordered_at).total_seconds()) / 3600
        if gap_hours > window_hours:
            return None
    else:
        gap_hours = None

    product_sim = similarity(a.product, b.product)
    if product_sim < 0.45:
        return None

    score = 40
    reasons = ["same phone number"]
    score += round(product_sim * 30)
    reasons.append(f"product similarity {product_sim:.0%}")

    if gap_hours is not None:
        if gap_hours <= 2:
            score += 15
            reasons.append(f"ordered {gap_hours:.1f}h apart")
        elif gap_hours <= 24:
            score += 12
            reasons.append(f"ordered {gap_hours:.0f}h apart")
        elif gap_hours <= 48:
            score += 9
            reasons.append(f"ordered {gap_hours:.0f}h apart")
        else:
            score += 5
            reasons.append(f"ordered {gap_hours:.0f}h apart")

    if a.variant and b.variant:
        if normalize_text(a.variant) == normalize_text(b.variant):
            score += 5
            reasons.append("same variant")
        else:
            reasons.append(f"variant differs ({a.variant} vs {b.variant})")
    if a.address and b.address and similarity(a.address, b.address) >= 0.5:
        score += 5
        reasons.append("similar delivery address")
    if a.total_taka and a.total_taka == b.total_taka:
        score += 5
        reasons.append("same total")
    if a.channel != b.channel:
        reasons.append(f"different channels ({a.channel} vs {b.channel})")
    return PairMatch(a=a.order_id, b=b.order_id, score=min(score, 100), reasons=reasons)


@dataclass
class Cluster:
    orders: list[Order]
    matches: list[PairMatch]
    kind: str
    verdict: str
    keeper_id: str
    duplicate_ids: list[str]
    taka_at_risk: float
    draft_en: str
    draft_bn: str

    @property
    def phone_masked(self) -> str:
        return mask_phone(self.orders[0].phone)


def _classify(orders: list[Order]) -> tuple[str, str]:
    shipped = [o for o in orders if o.is_shipped]
    active = [o for o in orders if o.is_active]
    variants = {normalize_text(o.variant) for o in orders if o.variant}
    quantities = {o.quantity for o in orders}
    channels = {o.channel for o in orders}
    names = {normalize_text(o.customer_name) for o in orders if o.customer_name}
    addresses = [o.address for o in orders if o.address]
    address_differs = (
        len(addresses) >= 2
        and min(similarity(addresses[0], x) for x in addresses[1:]) < 0.35
    )
    times = sorted(o.ordered_at for o in orders if o.ordered_at)
    span_hours = (
        (times[-1] - times[0]).total_seconds() / 3600 if len(times) >= 2 else 0
    )

    if shipped and active:
        return "already_shipped_risk", "HOLD_NEW_ORDER_SHIPPED_EXISTS"
    if len(variants) > 1:
        return "variant_change", "ASK_BUYER_WHICH_VARIANT"
    if len(names) > 1 and address_differs:
        return "possible_second_order", "ASK_BUYER_SECOND_ORDER_OR_FAMILY"
    if span_hours > 48:
        return "possible_second_order", "ASK_BUYER_SECOND_ORDER_OR_REPEAT"
    if len(quantities) > 1:
        return "quantity_change", "ASK_BUYER_CONFIRM_QUANTITY"
    if len(channels) > 1:
        return "cross_channel_duplicate", "KEEP_EARLIEST_CANCEL_REST"
    return "exact_duplicate", "KEEP_EARLIEST_CANCEL_REST"


def _drafts(keeper: Order, duplicates: list[Order], kind: str) -> tuple[str, str]:
    dup_ids = ", ".join(o.order_id for o in duplicates)
    if kind == "variant_change":
        en = (f"Assalamu alaikum! We have two orders from your number for "
              f"{keeper.product} with different variants. Which one should we "
              f"send? We will keep only that one, so you pay once.")
        bn = (f"আসসালামু আলাইকুম! আপনার নম্বর থেকে {keeper.product}-এর দুটি অর্ডার "
              f"এসেছে, ভ্যারিয়েন্ট আলাদা। কোনটি পাঠাবো জানাবেন? শুধু সেটিই রাখবো, "
              f"টাকা একবারই দিতে হবে।")
    elif kind == "already_shipped_risk":
        en = (f"Assalamu alaikum! Your order {keeper.order_id} for "
              f"{keeper.product} is already on its way. We also received "
              f"{dup_ids} — should we cancel the new one so you are not "
              f"charged twice?")
        bn = (f"আসসালামু আলাইকুম! আপনার {keeper.order_id} নম্বর অর্ডারটি "
              f"({keeper.product}) ইতিমধ্যে পাঠানো হয়েছে। নতুন {dup_ids} অর্ডারটিও "
              f"এসেছে — দ্বিগুণ টাকা এড়াতে নতুনটি বাতিল করবো কি?")
    elif kind == "possible_second_order":
        en = (f"Assalamu alaikum! We see two orders from your number for "
              f"{keeper.product}. Is the second one a separate order, or "
              f"the same order sent again? We will ship only what you confirm.")
        bn = (f"আসসালামু আলাইকুম! আপনার নম্বর থেকে {keeper.product}-এর দুটি "
              f"অর্ডার দেখছি। দ্বিতীয়টি কি আলাদা অর্ডার, নাকি একই অর্ডার আবার "
              f"পাঠানো হয়েছে? আপনি নিশ্চিত করলেই শুধু সেটি পাঠাবো।")
    else:
        en = (f"Assalamu alaikum! Good news — your order {keeper.order_id} for "
              f"{keeper.product} is already confirmed, so you do not need to "
              f"order again. We have cancelled the repeat ({dup_ids}); "
              f"you will receive one parcel and pay once.")
        bn = (f"আসসালামু আলাইকুম! সুখবর — আপনার {keeper.order_id} নম্বর অর্ডারটি "
              f"({keeper.product}) ইতিমধ্যে নিশ্চিত করা হয়েছে, আবার অর্ডার করার "
              f"দরকার নেই। পুনরাবৃত্ত অর্ডার ({dup_ids}) বাতিল করা হয়েছে; "
              f"একটি পার্সেলই পাবেন, টাকাও একবারই দিতে হবে।")
    return en, bn


def analyze(
    orders: list[Order],
    window_hours: float = 72,
    return_cost_taka: float = 0,
    min_score: int = 70,
) -> dict:
    """Cluster probable duplicate orders and price the risk.

    ``return_cost_taka`` is the seller's own per-parcel return cost
    (courier return charge + packing); it is never guessed here.
    """
    usable = [o for o in orders if o.status not in IGNORED_STATUSES]
    ignored = len(orders) - len(usable)

    parent = {o.order_id: o.order_id for o in usable}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    matches: list[PairMatch] = []
    for i, a in enumerate(usable):
        for b in usable[i + 1:]:
            match = score_pair(a, b, window_hours)
            if match and match.score >= min_score:
                matches.append(match)
                parent[find(a.order_id)] = find(b.order_id)

    groups: dict[str, list[Order]] = {}
    for order in usable:
        groups.setdefault(find(order.order_id), []).append(order)

    clusters: list[Cluster] = []
    for group in groups.values():
        if len(group) < 2:
            continue
        group.sort(key=lambda o: (o.ordered_at or datetime.max, o.order_id))
        shipped = [o for o in group if o.is_shipped]
        keeper = shipped[0] if shipped else group[0]
        duplicates = [o for o in group if o.order_id != keeper.order_id]
        kind, verdict = _classify(group)
        at_risk = sum(o.total_taka for o in duplicates if o.is_active)
        at_risk += return_cost_taka * sum(1 for o in duplicates if o.is_active)
        draft_en, draft_bn = _drafts(keeper, duplicates, kind)
        ids = {o.order_id for o in group}
        clusters.append(Cluster(
            orders=group,
            matches=[m for m in matches if m.a in ids and m.b in ids],
            kind=kind,
            verdict=verdict,
            keeper_id=keeper.order_id,
            duplicate_ids=[o.order_id for o in duplicates],
            taka_at_risk=round(at_risk, 2),
            draft_en=draft_en,
            draft_bn=draft_bn,
        ))

    clusters.sort(key=lambda c: -c.taka_at_risk)
    clustered_ids = {o.order_id for c in clusters for o in c.orders}
    return {
        "orders_checked": len(usable),
        "orders_ignored_cancelled_or_returned": ignored,
        "window_hours": window_hours,
        "return_cost_taka": return_cost_taka,
        "clusters": clusters,
        "clean_order_ids": [o.order_id for o in usable
                            if o.order_id not in clustered_ids],
        "total_taka_at_risk": round(sum(c.taka_at_risk for c in clusters), 2),
        "exact_duplicate_clusters": sum(
            1 for c in clusters
            if c.kind in {"exact_duplicate", "cross_channel_duplicate"}),
    }
