# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

Install deps and run scripts via `uv` (Python >=3.11):

```bash
uv sync                              # install dependencies
uv run python fetch_receipts.py [--since 2026-01-01] [--until YYYY-MM-DD]  # quarterly receipt lists into data/ (default 2020-01-01 → today)
uv run python fetch_all_receipt_details.py [--since 2026-01-01]             # per-receipt details into data/receipts/ (--since skips older list files)
uv run python generate_csv_file.py          # flatten data/receipts/*.json → costco-items.csv
python -m http.server 8000                  # then open http://localhost:8000/index.html
```

```bash
uv run python process_receipt.py receipt.txt|receipt.pdf [--lookup]   # parse → discounts → identify → names → categories → validate → data/orders.json
uv run python -m unittest test_receipt_pipeline -v          # stdlib tests, synthetic receipt
```

No linter is configured.

## Architecture

Three-stage data pipeline; each stage's output is the next stage's input on disk, so stages can be re-run independently.

1. **List fetch** (`fetch_receipts.py`) — calls Costco's `receiptsWithCounts` GraphQL endpoint in quarterly windows from 2020-01-01 to today. Each quarter is saved as `data/costco_data_<start>_to_<end>.json`. Only summary fields (incl. `transactionBarcode`) come back at this stage.

2. **Detail fetch** (`fetch_all_receipt_details.py` → `fetch_receipt_details.py`) — scans `data/costco_data_*.json` for every `transactionBarcode`, then calls the same GraphQL endpoint with a barcode-scoped query to pull full item-level data. Each receipt is saved as `data/receipts/costco_data_receipt_<barcode>.json`. The batch script skips barcodes that already have a receipt file on disk, so it's safe to re-run. `fetch_all_receipt_details.py` loads `fetch_receipt_details.py` via `importlib.util.spec_from_file_location` (not a package import) — the file must stay at repo root.

3. **CSV export** (`generate_csv_file.py`) — uses DuckDB's `read_json_auto('data/receipts/*.json')` to write two CSVs at repo root: `costco-items.csv` (one row per line item, unnested from `itemArray`, includes department + paid amount) and `costco-receipts.csv` (one row per receipt with subtotal / taxes / total / instant savings). Both queries live as `ITEMS_QUERY` / `RECEIPTS_QUERY` module constants. `index.html` (a self-contained ECharts dashboard, no build step) fetches both via same-origin requests and renders three tabs: Item Trends, Price Index (personal CPI keyed on `item_number`), Departments (top-10 monthly stacked spend).

4. **Receipt text/PDF parsing** (separate from the API pipeline above; for costco.ca printouts) — `receipt_parser.py` (line extraction, discounts, validation vs SUBTOTAL / INSTANT SAVINGS / item count), `receipt_identify.py` (local catalog `data/item_catalog.json` → keyword rules → tax-code guess; short unique names; categories), `order_store.py` (`JsonOrderStore`, orders in `data/orders.json`, swappable for a DB), `process_receipt.py` (CLI). PDFs are read through the `pdftotext` binary. `--lookup` (opt-in) asks costco.ca for the product name of item numbers missing from the catalog via `product_lookup.py` (needs `COSTCO_CLIENT_ID` + `COSTCO_CLIENT_IDENTIFIER` only, no bearer token; sends item numbers only; header shape mirrors the fetch scripts; warehouse via `--warehouse` or `COSTCO_WAREHOUSE_NUMBER`, default 894) and saves the answer to the catalog. Orders that fail validation are printed and not stored unless `--save-invalid`.

## Auth

All API calls require three env vars (`COSTCO_BEARER_TOKEN`, `COSTCO_CLIENT_ID`, `COSTCO_CLIENT_IDENTIFIER`) loaded from `.env` via `python-dotenv`. These are not obtainable programmatically — the user logs in to costco.com manually and copies them from the GraphQL request headers in browser devtools. The bearer token expires; refresh it when fetches start returning 401/403.

The endpoint, headers, and the `costco.service` / `costco.env` / `costco-x-authorization` / `costco-x-wcs-clientId` / `client-identifier` header shape are duplicated between `fetch_receipts.py` and `fetch_receipt_details.py` — keep them in sync.
