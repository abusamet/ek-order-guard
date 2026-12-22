# Automation workflow — twice-daily duplicate sweep

1. Export/merge orders from every channel into one CSV with columns:
   order_id, ordered_at, channel, customer_name, phone, product,
   variant, quantity, total_taka, address, status.
2. Run before packing (morning) and before courier handover (evening):

   ```bash
   ek-order-guard analyze orders.csv --return-cost-taka <your-return-cost> --strict
   ```

3. Exit code 2 means exact/cross-channel duplicates exist: resolve
   those clusters before packing. Exit 0 means pack as planned.
4. For each cluster, send the EN/BN buyer draft (after human review),
   then mark repeats cancelled in your order list — never delete rows,
   so the audit trail survives.
5. Log weekly: clusters found, taka saved, variant-change rate. A rising
   variant-change rate usually means size/colour info is unclear in posts.
