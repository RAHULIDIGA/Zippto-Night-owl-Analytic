# Data Dictionary — Zippto Night Owl Analytics

All raw source files reside untouched in `data/raw/` (Zippto Night Owl v1.1, India AI Open Round 2). No customer personal information (names, emails, phone numbers, street addresses) exists in the dataset; customers, stores, and riders are identified solely by synthetic IDs (`C000000`, `SBEN00`, `RBEN000`).

## Raw Source Files (`data/raw/`)

### 1. `orders.csv` (340,249 rows × 15 columns)
Transactional log containing delivered orders, cancelled orders, refund adjustment rows, duplicates, and QA test orders across 16 weeks (3 August 2026 – 22 November 2026 IST; refund rows extend +6 hours into 23 November 2026 IST).

| Column | Raw Type | Description | Notes / Issues Found |
|---|---|---|---|
| `order_id` | string | Order identifier (`O0000001` for orders, `O0000001-R` for refunds) | 336,547 unique values; 3,702 duplicate `(order_id, status)` pairs (1,133 exact row duplicates + 2,569 hidden cross-system/city-variant duplicates) |
| `customer_id` | string | Customer FK (`C000000`–`C041999`, or `C_TEST_QA`) | All 917 missing FK matches are `is_test = True` (`C_TEST_QA`) |
| `store_id` | string | Dark-store FK (`SBEN00`–`SHYD06`) | 0 unmatched rows |
| `rider_id` | string | Rider FK (`RBEN000`–`RHYD059`) | 0 unmatched rows |
| `city` | string | Order city name | 13 raw spellings/casings (`Bengaluru`, `bengaluru `, `Bangalore`, `BLR`, `Mumbai`, `Bombay`, `mumbai `, `Gurugram`, `Gurgaon`, `gurugram `, `Hyderabad`, `hyderabad `, `Hyd`) → 4 canonical cities |
| `created_at` | string | Order/event creation timestamp | Mixed timezone formats: `app` = naive IST (`YYYY-MM-DD HH:MM:SS`, 238,025 rows); `legacy_pos` = UTC ISO-8601 (`YYYY-MM-DDTHH:MM:SSZ`, 102,224 rows) |
| `source_system` | string | Originating system (`app`, `legacy_pos`) | 100% aligns with timestamp format (`legacy_pos` ⇔ ends with `Z` and contains `T`) |
| `status` | string | Row status (`DELIVERED`, `CANCELLED`, `REFUNDED`) | `DELIVERED`: 321,328; `REFUNDED`: 10,128; `CANCELLED`: 8,793 |
| `gmv` | float64 | Gross Merchandise Value (INR) | Strictly positive for `DELIVERED`/`CANCELLED`; strictly negative for `REFUNDED` (20%–100% of original order GMV) |
| `discount` | float64 | Promotional discount (INR) | Non-negative; `0.0` on all `REFUNDED` rows |
| `delivery_fee` | float64 | Delivery fee charged to customer (INR) | Values: `0.0`, `15.0`, `25.0`; `0.0` on all `REFUNDED` rows |
| `promo_code` | string | Applied promo code (nullable) | `NULL` (280,899), `SAVE15` (53,726), `NIGHT15` (5,624) |
| `promised_minutes` | int64 | SLA promised delivery time (minutes) | Values: `10`, `15` |
| `delivered_minutes` | float64 | Actual delivery time (minutes, nullable) | Non-null for all `DELIVERED` rows (min 4, max 27); null for all `CANCELLED` and `REFUNDED` rows |
| `is_test` | bool | QA test-order flag | `True` for 917 raw rows (900 unique after deduplication), all `customer_id = 'C_TEST_QA'` |

### 2. `customers.csv` (42,000 rows × 3 columns)
| Column | Type | Description |
|---|---|---|
| `customer_id` | string (PK) | Unique synthetic customer identifier |
| `city` | string | Customer home city (4 canonical cities) |
| `signup_date` | date | Customer signup date (`2025-06-30` to `2026-08-03`) |

### 3. `stores.csv` (28 rows × 3 columns)
| Column | Type | Description |
|---|---|---|
| `store_id` | string (PK) | Unique dark-store identifier (7 per city) |
| `city` | string | Canonical city name |
| `night_enabled` | bool | `True` for 16 stores (4 per city: `*00`–`*03`); `False` for 12 stores (`*04`–`*06`) |

### 4. `riders.csv` (240 rows × 2 columns)
| Column | Type | Description |
|---|---|---|
| `rider_id` | string (PK) | Unique rider identifier (60 per city) |
| `city` | string | Canonical city name |

### 5. `experiment_assignment.csv` (42,000 rows × 3 columns)
| Column | Type | Description |
|---|---|---|
| `customer_id` | string (PK / FK) | 1-to-1 with `customers.csv` (42,000 assigned users) |
| `experiment_group` | string | `free_delivery` (21,098) or `control` (20,902) |
| `assigned_at` | date | All assigned on `2026-09-28` (launch date of Night Owl) |

### 6. `cost_rider_by_hour.csv` (24 rows × 2 columns)
| Column | Type | Description |
|---|---|---|
| `hour` | int64 (PK) | Hour of day in IST (`0`–`23`) |
| `rider_cost_per_order` | float64 | INR per delivered order: `58.0` (00–03), `42.0` (04–05, 22–23), `34.0` (06–21) |

### 7. `cost_sheet.json`
| Key | Value | Description |
|---|---|---|
| `gross_margin_on_goods` | `0.22` | 22% gross margin on goods after discount (and refund sensitivity documented) |
| `packaging_cost_per_order` | `7.0` | INR per delivered order |
| `night_store_cost_per_store_per_night_inr` | `2300.0` | Fixed cost per night-enabled store per night (00:00–04:00 IST) since launch |
| `notes` | text | `"Net revenue = 22% of (GMV - discount) + delivery fee. Night store cost applies to night-enabled stores for every night (00:00-04:00 IST) since launch, spread over that store-night's orders."` |

## Cleaned Analytical Grain & Key Definitions
- **Analytical Delivered Order Grain**: 1 row per unique non-test `order_id` with `status = 'DELIVERED'` (316,981 rows total; 173,726 since launch on `2026-09-28 00:00:00 IST`).
- **Night Order**: `EXTRACT(hour FROM created_at_ist) BETWEEN 0 AND 3` (00:00 inclusive to 04:00 exclusive, IST).
- **Since Launch**: `created_at_ist >= '2026-09-28 00:00:00'` (IST). Weeks 1–8 = pre-launch (`2026-08-03` to `2026-09-27`); Weeks 9–16 = post-launch (`2026-09-28` to `2026-11-22`).
- **Refund Linkage**: `REFUNDED` rows carry `order_id = '<base_order_id>-R'` and timestamp exactly +6 hours after the original order. Refunds are always attributed to the **original delivered order's timestamp, city, store, and night/day flag** via `base_order_id`.
- **Store-Night Cost Allocation**: Cartesian spine of all 16 night-enabled stores × 56 post-launch nights (`896` store-nights × ₹2,300 = ₹20,60,800 total). Zero-order store-nights retain their ₹2,300 fixed cost in the business-level total.
