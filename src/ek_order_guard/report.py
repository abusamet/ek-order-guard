# SPDX-License-Identifier: MIT
"""Human (EN/BN), JSON and CSV rendering of duplicate-order clusters."""

from __future__ import annotations

import csv
import io
import json

from .core import Cluster


def cluster_to_dict(cluster: Cluster) -> dict:
    return {
        "kind": cluster.kind,
        "verdict": cluster.verdict,
        "phone_masked": cluster.phone_masked,
        "keeper_order_id": cluster.keeper_id,
        "duplicate_order_ids": cluster.duplicate_ids,
        "taka_at_risk": cluster.taka_at_risk,
        "orders": [
            {
                "order_id": o.order_id,
                "ordered_at": o.ordered_at.isoformat() if o.ordered_at else None,
                "channel": o.channel,
                "customer_name": o.customer_name,
                "product": o.product,
                "variant": o.variant,
                "quantity": o.quantity,
                "total_taka": o.total_taka,
                "status": o.status,
            }
            for o in cluster.orders
        ],
        "match_reasons": [
            {"pair": [m.a, m.b], "score": m.score, "reasons": m.reasons}
            for m in cluster.matches
        ],
        "draft_en": cluster.draft_en,
        "draft_bn": cluster.draft_bn,
    }


def result_to_dict(result: dict) -> dict:
    return {
        "orders_checked": result["orders_checked"],
        "orders_ignored_cancelled_or_returned":
            result["orders_ignored_cancelled_or_returned"],
        "window_hours": result["window_hours"],
        "return_cost_taka": result["return_cost_taka"],
        "total_taka_at_risk": result["total_taka_at_risk"],
        "exact_duplicate_clusters": result["exact_duplicate_clusters"],
        "clean_order_ids": result["clean_order_ids"],
        "clusters": [cluster_to_dict(c) for c in result["clusters"]],
    }


def render_json(result: dict) -> str:
    return json.dumps(result_to_dict(result), ensure_ascii=False, indent=2)


def render_csv(result: dict) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["kind", "verdict", "phone_masked", "keeper_order_id",
                     "duplicate_order_ids", "taka_at_risk"])
    for cluster in result["clusters"]:
        writer.writerow([cluster.kind, cluster.verdict, cluster.phone_masked,
                         cluster.keeper_id, ";".join(cluster.duplicate_ids),
                         f"{cluster.taka_at_risk:.2f}"])
    return buffer.getvalue().rstrip("\n")


def render_text(result: dict, lang: str = "en") -> str:
    bn = lang == "bn"
    lines: list[str] = []
    if bn:
        lines.append("এক অর্ডার গার্ড — ডুপ্লিকেট অর্ডার রিপোর্ট")
        lines.append(
            f"পরীক্ষা করা অর্ডার: {result['orders_checked']} | "
            f"বাদ (বাতিল/ফেরত): {result['orders_ignored_cancelled_or_returned']} | "
            f"ঝুঁকিতে থাকা টাকা: {result['total_taka_at_risk']:.0f} টাকা")
    else:
        lines.append("Ek Order Guard — duplicate order report")
        lines.append(
            f"Orders checked: {result['orders_checked']} | "
            f"ignored (cancelled/returned): "
            f"{result['orders_ignored_cancelled_or_returned']} | "
            f"taka at risk: {result['total_taka_at_risk']:.0f}")
    if not result["clusters"]:
        lines.append("কোনো ডুপ্লিকেট পাওয়া যায়নি। সব অর্ডার পরিষ্কার।" if bn
                     else "No duplicates found. Every order is clean.")
        return "\n".join(lines)
    for index, cluster in enumerate(result["clusters"], 1):
        lines.append("")
        lines.append(f"[{index}] {cluster.kind} → {cluster.verdict} "
                     f"({cluster.phone_masked}, "
                     f"{'ঝুঁকি' if bn else 'at risk'} "
                     f"{cluster.taka_at_risk:.0f} {'টাকা' if bn else 'taka'})")
        for order in cluster.orders:
            mark = "KEEP" if order.order_id == cluster.keeper_id else "DUP "
            when = order.ordered_at.strftime("%Y-%m-%d %H:%M") if order.ordered_at else "?"
            lines.append(
                f"  {mark} {order.order_id}  {when}  {order.channel:<10} "
                f"{order.product} [{order.variant or '-'}] x{order.quantity}  "
                f"{order.total_taka:.0f} taka  {order.status}")
        for match in cluster.matches:
            lines.append(f"  match {match.a}~{match.b} score {match.score}: "
                         + "; ".join(match.reasons))
        lines.append(f"  {'ক্রেতাকে পাঠানোর খসড়া' if bn else 'Buyer draft'}: "
                     + (cluster.draft_bn if bn else cluster.draft_en))
    return "\n".join(lines)
