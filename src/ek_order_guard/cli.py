# SPDX-License-Identifier: MIT
"""Command-line interface: ``ek-order-guard analyze orders.csv``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import analyze, load_orders
from .report import render_csv, render_json, render_text

DEMO_CSV = """order_id,ordered_at,channel,customer_name,phone,product,variant,quantity,total_taka,address,status
A101,2026-12-20 10:05,messenger,Ruma Akter,01712345678,Cotton Kurta,Black M,1,1250,"House 4, Road 2, Mirpur 10, Dhaka",confirmed
A102,2026-12-20 11:40,whatsapp,Ruma A.,+8801712345678,cotton kurta,Black M,1,1250,"Mirpur 10, Dhaka",pending
A103,2026-12-20 13:15,website,Ruma Akter,8801712345678,Cotton Kurta,Black M,1,1250,"House 4, Road 2, Mirpur 10, Dhaka",pending
B201,2026-12-20 09:00,messenger,Tanvir Hasan,01898765432,Running Shoes,UK 42,1,2400,"Uttara Sector 7, Dhaka",shipped
B202,2026-12-20 18:30,phone,Tanvir Hasan,01898765432,Running Shoes,UK 42,1,2400,"Uttara Sector 7, Dhaka",pending
C301,2026-12-19 15:00,messenger,Sharmin Sultana,01911223344,Leather Bag,Brown,1,3100,"Banani, Dhaka",confirmed
C302,2026-12-20 08:00,messenger,Sharmin Sultana,01911223344,Silk Scarf,Red,1,850,"Banani, Dhaka",pending
D401,2026-12-18 12:00,website,Arif Chowdhury,01655667788,Denim Jacket,L,1,1950,"Chattogram",cancelled
D402,2026-12-20 12:30,website,Arif Chowdhury,01655667788,Denim Jacket,L,1,1950,"Chattogram",pending
E501,2026-12-20 14:00,messenger,Nusrat Jahan,01533445566,Three Piece Set,Green,1,2200,"Khulna Sadar",pending
E502,2026-12-20 16:20,whatsapp,Nusrat Jahan,01533445566,Three Piece Set,Maroon,1,2200,"Khulna Sadar",pending
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ek-order-guard",
        description="Find cross-channel duplicate COD orders before you "
                    "pack the same parcel twice.")
    sub = parser.add_subparsers(dest="command", required=True)

    analyze_cmd = sub.add_parser("analyze", help="analyze an orders CSV")
    analyze_cmd.add_argument("csv_path", help="path to orders CSV")
    _add_options(analyze_cmd)

    demo_cmd = sub.add_parser("demo", help="run on built-in fictional data")
    _add_options(demo_cmd)
    return parser


def _add_options(cmd: argparse.ArgumentParser) -> None:
    cmd.add_argument("--window-hours", type=float, default=72,
                     help="duplicate time window in hours (default 72)")
    cmd.add_argument("--return-cost-taka", type=float, default=0,
                     help="your own per-parcel return cost in taka "
                          "(courier return + packing); default 0")
    cmd.add_argument("--min-score", type=int, default=70,
                     help="minimum match score 0-100 (default 70)")
    cmd.add_argument("--format", choices=("text", "bn", "json", "csv"),
                     default="text")
    cmd.add_argument("--strict", action="store_true",
                     help="exit 2 when exact/cross-channel duplicates exist")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "demo":
        csv_text = DEMO_CSV
    else:
        path = Path(args.csv_path)
        if not path.is_file():
            print(f"error: file not found: {path}", file=sys.stderr)
            return 1
        csv_text = path.read_text(encoding="utf-8-sig")
    try:
        orders = load_orders(csv_text)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    result = analyze(orders, window_hours=args.window_hours,
                     return_cost_taka=args.return_cost_taka,
                     min_score=args.min_score)
    if args.format == "json":
        print(render_json(result))
    elif args.format == "csv":
        print(render_csv(result))
    else:
        print(render_text(result, lang=args.format))
    if args.strict and result["exact_duplicate_clusters"]:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
