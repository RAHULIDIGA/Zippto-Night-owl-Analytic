"""Deep forensic profiling of raw Zippto Night Owl v1.1 datasets."""

from pathlib import Path
import json
import pandas as pd
import numpy as np

RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"

def main() -> None:
    orders = pd.read_csv(RAW_DIR / "orders.csv", low_memory=False)
    customers = pd.read_csv(RAW_DIR / "customers.csv")
    stores = pd.read_csv(RAW_DIR / "stores.csv")
    riders = pd.read_csv(RAW_DIR / "riders.csv")
    exp = pd.read_csv(RAW_DIR / "experiment_assignment.csv")
    cost_rider = pd.read_csv(RAW_DIR / "cost_rider_by_hour.csv")
    with open(RAW_DIR / "cost_sheet.json", "r", encoding="utf-8") as f:
        cost_sheet = json.load(f)

    print("=== 1. DIMENSIONS & UNIQUE KEYS ===")
    for name, df, pk in [
        ("orders", orders, "order_id"),
        ("customers", customers, "customer_id"),
        ("stores", stores, "store_id"),
        ("riders", riders, "rider_id"),
        ("experiment_assignment", exp, "customer_id"),
        ("cost_rider_by_hour", cost_rider, "hour"),
    ]:
        print(f"{name}: rows={len(df):,}, cols={df.shape[1]}, unique_{pk}={df[pk].nunique():,}, exact_dups={df.duplicated().sum():,}")

    print("\n=== 2. COST SHEET ===")
    print(json.dumps(cost_sheet, indent=2))

    print("\n=== 3. ORDERS: STATUS & IS_TEST ===")
    print(pd.crosstab(orders["status"].astype(str), orders["is_test"].astype(str), margins=True))

    print("\n=== 4. ORDERS: NEGATIVE GMV / DISCOUNT / DELIVERY_FEE ===")
    print("gmv < 0:", (orders["gmv"] < 0).sum())
    print("gmv == 0:", (orders["gmv"] == 0).sum())
    print("discount < 0:", (orders["discount"] < 0).sum())
    print("delivery_fee < 0:", (orders["delivery_fee"] < 0).sum())
    print("\nstatus vs sign(gmv):")
    print(pd.crosstab(orders["status"].astype(str), np.where(orders["gmv"] < 0, "neg", np.where(orders["gmv"] == 0, "zero", "pos")), margins=True))
    print("\nstatus vs sign(discount):")
    print(pd.crosstab(orders["status"].astype(str), np.where(orders["discount"] < 0, "neg", np.where(orders["discount"] == 0, "zero", "pos")), margins=True))
    print("\nstatus vs sign(delivery_fee):")
    print(pd.crosstab(orders["status"].astype(str), np.where(orders["delivery_fee"] < 0, "neg", np.where(orders["delivery_fee"] == 0, "zero", "pos")), margins=True))

    print("\n=== 5. ORDERS: CITY VALUES ===")
    print(orders["city"].value_counts(dropna=False).to_string())
    print("customers city:", customers["city"].value_counts(dropna=False).to_dict())
    print("stores city:", stores["city"].value_counts(dropna=False).to_dict())
    print("riders city:", riders["city"].value_counts(dropna=False).to_dict())

    print("\n=== 6. ORDERS: SOURCE SYSTEM & TIMESTAMP FORMAT ===")
    print(pd.crosstab(orders["source_system"].astype(str), orders["created_at"].astype(str).str.endswith("Z"), rownames=["source_system"], colnames=["ends_with_Z"], margins=True))
    print("Contains 'T':", pd.crosstab(orders["source_system"].astype(str), orders["created_at"].astype(str).str.contains("T"), margins=True))
    print("Contains '+':", orders["created_at"].astype(str).str.contains(r"\+").sum())
    print("Contains 'UTC':", orders["created_at"].astype(str).str.contains("UTC", case=False).sum())
    print("Contains 'IST':", orders["created_at"].astype(str).str.contains("IST", case=False).sum())
    print("Sample created_at by source_system:")
    for src, grp in orders.groupby("source_system", dropna=False):
        print(f"  {src}: {grp['created_at'].head(5).tolist()}")
    print("\nCheck regex patterns of created_at:")
    patterns = orders["created_at"].astype(str).str.replace(r"\d", "D", regex=True).value_counts()
    print(patterns.to_string())

    print("\n=== 7. ORDERS: DUPLICATES INVESTIGATION ===")
    print("Exact full-row duplicates (keep='first'):", orders.duplicated().sum())
    print("Duplicates on (order_id, status):", orders.duplicated(subset=["order_id", "status"]).sum())
    print("Duplicates on (order_id, status) after stripping city/whitespace:", orders.assign(city_norm=orders["city"].astype(str).str.strip().str.lower()).duplicated(subset=["order_id", "status"]).sum())
    print("Total rows sharing same (order_id, status) > 1:")
    dup_id_status = orders[orders.duplicated(subset=["order_id", "status"], keep=False)].sort_values(["order_id", "status"])
    print(f"  count={len(dup_id_status):,}, unique order_id={dup_id_status['order_id'].nunique():,}")
    if len(dup_id_status) > 0:
        print("  by status:", dup_id_status["status"].value_counts().to_dict())
        print("  by is_test:", dup_id_status["is_test"].value_counts().to_dict())
        print("  exact dups within dup_id_status (excluding first):", dup_id_status.duplicated().sum())
        non_exact = dup_id_status[~dup_id_status.duplicated(keep=False)]
        print("  non-exact rows with same (order_id, status):", len(non_exact))
        if len(non_exact) > 0:
            print(non_exact.head(12).to_string())
        # Also check pairs where one is exact dup vs differs in any column
        g = dup_id_status.groupby(["order_id", "status"]).nunique(dropna=False)
        diff_cols = (g > 1).sum()
        print("  columns differing within same (order_id, status) groups:")
        print(diff_cols[diff_cols > 0])
        # Show examples where any column differs
        diff_keys = g[(g > 1).any(axis=1)].index[:5]
        for k in diff_keys:
            print(f"  DIFF EXAMPLE {k}:")
            print(dup_id_status[(dup_id_status["order_id"]==k[0]) & (dup_id_status["status"]==k[1])].to_string())

    print("\n=== 8. ORDERS: MULTIPLE STATUSES PER ORDER_ID ===")
    oid_statuses = orders.groupby("order_id")["status"].apply(lambda s: ",".join(sorted(s.unique())))
    print(oid_statuses.value_counts().to_string())

    print("\n=== 9. REFUND ROWS INSPECTION ===")
    ref = orders[orders["status"] == "REFUNDED"]
    print("REFUNDED rows:", len(ref), "unique order_id:", ref["order_id"].nunique())
    print("REFUNDED is_test:", ref["is_test"].value_counts().to_dict())
    ref_join = ref[["order_id", "gmv", "discount", "delivery_fee", "created_at", "source_system", "city", "store_id"]].merge(
        orders[orders["status"] != "REFUNDED"][["order_id", "status", "gmv", "discount", "delivery_fee", "created_at", "source_system"]].drop_duplicates(subset=["order_id"]),
        on="order_id", how="left", suffixes=("_ref", "_orig")
    )
    print("REFUNDED matched to non-refunded status:", ref_join["status"].value_counts(dropna=False).to_dict())
    print("REFUNDED ratio abs(gmv_ref)/gmv_orig summary:")
    ratio = (-ref_join["gmv_ref"]) / ref_join["gmv_orig"]
    print(ratio.describe(percentiles=[0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99]))
    print("Are refund timestamps == orig timestamps?", (ref_join["created_at_ref"] == ref_join["created_at_orig"]).value_counts().to_dict())
    print("Sample refund pairs:")
    print(ref_join.head(8).to_string())

    print("\n=== 10. PROMO CODES, DELIVERY FEE, PROMISED/DELIVERED MINUTES ===")
    print("promo_code value counts:\n", orders["promo_code"].value_counts(dropna=False))
    print("delivery_fee value counts:\n", orders["delivery_fee"].value_counts(dropna=False).head(15))
    print("promised_minutes value counts:\n", orders["promised_minutes"].value_counts(dropna=False))
    print("delivered_minutes null by status:")
    print(orders.groupby("status")["delivered_minutes"].apply(lambda s: s.isna().sum()))
    print("delivered_minutes describe:")
    print(orders["delivered_minutes"].describe())
    print("delivered_minutes <= 0:", (orders["delivered_minutes"] <= 0).sum())

    print("\n=== 11. REFERENTIAL INTEGRITY & EXPERIMENT ===")
    print("Missing customer_id in customers:", (~orders["customer_id"].isin(customers["customer_id"])).sum())
    print("Missing store_id in stores:", (~orders["store_id"].isin(stores["store_id"])).sum())
    print("Missing rider_id in riders:", (~orders["rider_id"].isin(riders["rider_id"])).sum())
    print("Missing customer_id in experiment_assignment:", (~orders["customer_id"].isin(exp["customer_id"])).sum())
    print("experiment_group counts:\n", exp["experiment_group"].value_counts(dropna=False))
    print("assigned_at counts:\n", exp["assigned_at"].value_counts(dropna=False))
    print("customers in exp vs customers:", set(customers["customer_id"]) == set(exp["customer_id"]))
    print("customers signup_date min/max:", customers["signup_date"].min(), customers["signup_date"].max())
    print("customers city x exp group:")
    ce = customers.merge(exp, on="customer_id")
    print(pd.crosstab(ce["city"], ce["experiment_group"], margins=True))

    print("\n=== 12. STORE CITY MATCH & ORDER CITY SPELLING CHECK ===")
    orders_s = orders.merge(stores, on="store_id", suffixes=("_ord", "_store"))
    norm_map = {
        "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
        "mumbai": "Mumbai", "bombay": "Mumbai", "mum": "Mumbai",
        "gurugram": "Gurugram", "gurgaon": "Gurugram", "ggn": "Gurugram",
        "hyderabad": "Hyderabad", "hyd": "Hyderabad",
    }
    raw_city_norm = orders_s["city_ord"].astype(str).str.strip().str.lower().map(lambda x: norm_map.get(x, x))
    mismatches = orders_s[raw_city_norm != orders_s["city_store"]]
    print("Store city vs normalized order city mismatches:", len(mismatches))
    if len(mismatches) > 0:
        print(mismatches[["order_id", "city_ord", "city_store", "store_id", "is_test"]].head(10).to_string())

if __name__ == "__main__":
    main()
