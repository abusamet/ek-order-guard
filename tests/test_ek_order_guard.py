# SPDX-License-Identifier: MIT
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ek_order_guard import analyze, load_orders, normalize_phone  # noqa: E402
from ek_order_guard.cli import DEMO_CSV, main  # noqa: E402
from ek_order_guard.core import is_bd_mobile, mask_phone, similarity  # noqa: E402
from ek_order_guard.report import render_csv, render_json, render_text  # noqa: E402

HEADER = ("order_id,ordered_at,channel,customer_name,phone,product,variant,"
          "quantity,total_taka,address,status\n")


def run(rows, **kwargs):
    return analyze(load_orders(HEADER + rows), **kwargs)


def test_normalize_phone_formats():
    assert normalize_phone("+8801712345678") == "01712345678"
    assert normalize_phone("8801712345678") == "01712345678"
    assert normalize_phone("01712-345 678") == "01712345678"
    assert normalize_phone("০১৭১২৩৪৫৬৭৮") == "01712345678"


def test_is_bd_mobile_and_mask():
    assert is_bd_mobile("01712345678")
    assert not is_bd_mobile("01212345678")
    assert mask_phone("01712345678") == "017*****678"


def test_similarity():
    assert similarity("Cotton Kurta", "cotton kurta") == 1.0
    assert similarity("Cotton Kurta", "Leather Bag") < 0.45


def test_demo_clusters():
    result = analyze(load_orders(DEMO_CSV), return_cost_taka=120)
    kinds = {c.kind for c in result["clusters"]}
    assert kinds == {"cross_channel_duplicate", "already_shipped_risk",
                     "variant_change"}
    assert result["total_taka_at_risk"] == 7580
    assert result["exact_duplicate_clusters"] == 1
    assert set(result["clean_order_ids"]) == {"C301", "C302", "D402"}


def test_cross_channel_keeper_is_earliest():
    result = analyze(load_orders(DEMO_CSV))
    cluster = result["clusters"][0]
    assert cluster.keeper_id == "A101"
    assert cluster.duplicate_ids == ["A102", "A103"]
    assert cluster.verdict == "KEEP_EARLIEST_CANCEL_REST"


def test_cancelled_orders_ignored():
    result = run(
        "X1,2026-12-20 10:00,messenger,A,01712345678,Kurta,M,1,1000,Dhaka,cancelled\n"
        "X2,2026-12-20 11:00,whatsapp,A,01712345678,Kurta,M,1,1000,Dhaka,pending\n")
    assert result["clusters"] == []
    assert result["orders_ignored_cancelled_or_returned"] == 1


def test_different_phone_never_matches():
    result = run(
        "X1,2026-12-20 10:00,messenger,A,01712345678,Kurta,M,1,1000,Dhaka,pending\n"
        "X2,2026-12-20 10:05,messenger,B,01812345678,Kurta,M,1,1000,Dhaka,pending\n")
    assert result["clusters"] == []


def test_different_product_same_phone_is_clean():
    result = run(
        "X1,2026-12-20 10:00,messenger,A,01712345678,Leather Bag,Brown,1,3100,Dhaka,pending\n"
        "X2,2026-12-20 11:00,messenger,A,01712345678,Silk Scarf,Red,1,850,Dhaka,pending\n")
    assert result["clusters"] == []


def test_outside_window_is_clean():
    result = run(
        "X1,2026-12-15 10:00,messenger,A,01712345678,Kurta,M,1,1000,Dhaka,delivered\n"
        "X2,2026-12-20 10:00,messenger,A,01712345678,Kurta,M,1,1000,Dhaka,pending\n",
        window_hours=72)
    assert result["clusters"] == []


def test_variant_change_asks_buyer():
    result = run(
        "X1,2026-12-20 10:00,messenger,A,01712345678,Kurta,Black M,1,1000,Dhaka,pending\n"
        "X2,2026-12-20 12:00,whatsapp,A,01712345678,Kurta,Blue M,1,1000,Dhaka,pending\n")
    assert result["clusters"][0].kind == "variant_change"
    assert result["clusters"][0].verdict == "ASK_BUYER_WHICH_VARIANT"


def test_quantity_change():
    result = run(
        "X1,2026-12-20 10:00,messenger,A,01712345678,Kurta,M,1,1000,Dhaka,pending\n"
        "X2,2026-12-20 12:00,messenger,A,01712345678,Kurta,M,2,2000,Dhaka,pending\n")
    assert result["clusters"][0].kind == "quantity_change"


def test_family_shared_phone_possible_second_order():
    result = run(
        "X1,2026-12-20 10:00,messenger,Ruma Akter,01712345678,Kurta,M,1,1000,"
        "\"Mirpur 10 Dhaka\",pending\n"
        "X2,2026-12-20 12:00,whatsapp,Fatema Begum,01712345678,Kurta,M,1,1000,"
        "\"Sylhet Sadar\",pending\n")
    assert result["clusters"][0].kind == "possible_second_order"


def test_shipped_keeper_wins_over_earlier_pending():
    result = run(
        "X1,2026-12-20 10:00,messenger,A,01712345678,Shoes,42,1,2400,Dhaka,pending\n"
        "X2,2026-12-20 11:00,website,A,01712345678,Shoes,42,1,2400,Dhaka,shipped\n")
    cluster = result["clusters"][0]
    assert cluster.kind == "already_shipped_risk"
    assert cluster.keeper_id == "X2"


def test_return_cost_added_per_duplicate():
    result = run(
        "X1,2026-12-20 10:00,messenger,A,01712345678,Kurta,M,1,1000,Dhaka,confirmed\n"
        "X2,2026-12-20 11:00,whatsapp,A,01712345678,Kurta,M,1,1000,Dhaka,pending\n",
        return_cost_taka=150)
    assert result["clusters"][0].taka_at_risk == 1150


def test_fuzzy_product_name_matches():
    result = run(
        "X1,2026-12-20 10:00,messenger,A,01712345678,Premium Cotton Kurta,M,1,1000,Dhaka,pending\n"
        "X2,2026-12-20 11:00,whatsapp,A,01712345678,cotton kurta premium,M,1,1000,Dhaka,pending\n")
    assert len(result["clusters"]) == 1


def test_bangla_digit_phone_matches():
    result = run(
        "X1,2026-12-20 10:00,messenger,A,০১৭১২৩৪৫৬৭৮,Kurta,M,1,1000,Dhaka,pending\n"
        "X2,2026-12-20 11:00,whatsapp,A,+8801712345678,Kurta,M,1,1000,Dhaka,pending\n")
    assert len(result["clusters"]) == 1


def test_missing_column_raises():
    try:
        load_orders("order_id,phone\nX1,01712345678\n")
        raise AssertionError("expected ValueError")
    except ValueError as exc:
        assert "ordered_at" in str(exc)


def test_reports_render():
    result = analyze(load_orders(DEMO_CSV), return_cost_taka=120)
    assert "KEEP_EARLIEST_CANCEL_REST" in render_text(result)
    assert "ডুপ্লিকেট" in render_text(result, lang="bn")
    data = json.loads(render_json(result))
    assert data["total_taka_at_risk"] == 7580
    assert "017*****678" in render_csv(result)
    assert "01712345678" not in render_json(result)


def test_drafts_exist_en_bn():
    result = analyze(load_orders(DEMO_CSV))
    for cluster in result["clusters"]:
        assert cluster.draft_en.startswith("Assalamu alaikum")
        assert "আসসালামু" in cluster.draft_bn


def test_cli_demo_and_strict(capsys):
    assert main(["demo"]) == 0
    assert "cross_channel_duplicate" in capsys.readouterr().out
    assert main(["demo", "--strict"]) == 2
    capsys.readouterr()


def test_cli_missing_file(capsys):
    assert main(["analyze", "no-such-file.csv"]) == 1
    assert "not found" in capsys.readouterr().err


def test_cli_json_format(capsys):
    assert main(["demo", "--format", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["orders_checked"] == 10
