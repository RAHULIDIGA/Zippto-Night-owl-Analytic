# Data Relationships & Analytical Model

```mermaid
erDiagram
    CUSTOMERS ||--|| EXPERIMENT_ASSIGNMENT : "1:1 assigned"
    CUSTOMERS ||--o{ ORDERS_DELIVERED : "places"
    STORES ||--o{ ORDERS_DELIVERED : "fulfills"
    RIDERS ||--o{ ORDERS_DELIVERED : "delivers"
    ORDERS_DELIVERED ||--o| REFUNDS : "0..1 refunded via base_order_id"
    COST_RIDER_BY_HOUR ||--o{ ORDERS_DELIVERED : "hour_ist lookup"
    STORES ||--o{ STORE_NIGHTS : "16 night_enabled x 56 nights"
    STORE_NIGHTS ||--o{ ORDERS_DELIVERED : "allocated night cost"

    CUSTOMERS {
        string customer_id PK
        string city
        date signup_date
    }
    EXPERIMENT_ASSIGNMENT {
        string customer_id PK, FK
        string experiment_group
        date assigned_at
    }
    STORES {
        string store_id PK
        string city
        boolean night_enabled
    }
    RIDERS {
        string rider_id PK
        string city
    }
    COST_RIDER_BY_HOUR {
        int hour PK
        double rider_cost_per_order
    }
    STORE_NIGHTS {
        string store_id PK, FK
        date order_date_ist PK
        double store_night_cost_inr
        int night_delivered_orders
    }
    ORDERS_DELIVERED {
        string order_id PK
        string customer_id FK
        string store_id FK
        string rider_id FK
        string city
        timestamp created_at_ist
        int hour_ist
        boolean is_night
        boolean since_launch
        double gmv
        double discount
        double delivery_fee
        double refund_amount
        boolean is_on_time
    }
    REFUNDS {
        string refund_order_id PK
        string base_order_id FK
        timestamp refunded_at_ist
        double refund_gmv_negative
        double refund_amount
    }
```

## Referential Integrity Rules Verified
1. `customers.customer_id` ↔ `experiment_assignment.customer_id`: exact 1-to-1 match (`42,000` users in both; 0 orphans, 0 duplicates).
2. `orders_delivered.customer_id` → `customers.customer_id`: 0 unmatched after removing `is_test = True` (`C_TEST_QA`).
3. `orders_delivered.store_id` → `stores.store_id`: 0 unmatched; 0 city mismatches after canonical city normalization.
4. `orders_delivered.rider_id` → `riders.rider_id`: 0 unmatched.
5. `refunds.base_order_id` (stripped of `-R`) → `orders_delivered.order_id`: 100% match (`10,005 / 10,005`); 0 match `CANCELLED`; 0 duplicate `base_order_id`.
6. `orders_delivered.hour_ist` → `cost_rider_by_hour.hour`: 100% match (`0`–`23`).
7. `store_nights` spine (`16 × 56 = 896` rows): prevents zero-order store-nights from dropping out of total night store cost calculations.

## Fan-Out Prevention
- Refunds are **pre-aggregated** by `base_order_id` before left-joining to `orders_delivered` (guaranteed 1-to-1/0-to-1).
- Store-night fixed costs are **divided** by `night_delivered_orders` per `(store_id, order_date_ist)` inside `store_nights` and joined back at order level only for nights with orders > 0; **total** business/city/week night store cost always sums directly from `store_nights` so zero-order store-nights are never lost.
