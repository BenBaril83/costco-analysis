#!/usr/bin/env python3
"""Optional item-number → product-name lookup against costco.ca (used by process_receipt.py --lookup).

Needs COSTCO_CLIENT_ID and COSTCO_CLIENT_IDENTIFIER in .env (no bearer token). Only item
numbers are sent. Header shape mirrors fetch_receipts.py / fetch_receipt_details.py.
"""

import os

import requests
from dotenv import load_dotenv

load_dotenv()

URL = "https://ecom-api.costco.com/ebusiness/product/v1/products/graphql"
QUERY = """query products($clientId:String!, $itemNumbers:[String], $locale:[String], $warehouseNumber:String!){
  products(clientId:$clientId, itemNumbers:$itemNumbers, locale:$locale, warehouseNumber:$warehouseNumber) {
    catalogData { itemNumber description { shortDescription } }
  }
}"""
CHUNK = 25


class ProductLookupError(Exception):
    pass


def lookup_products(item_numbers, warehouse="894", locale="en-CA", session=None) -> dict:
    """Return {item_number: product name} for the numbers Costco recognizes."""
    client_id = os.getenv("COSTCO_CLIENT_ID")
    identifier = os.getenv("COSTCO_CLIENT_IDENTIFIER")
    if not client_id or not identifier:
        raise ProductLookupError("COSTCO_CLIENT_ID and COSTCO_CLIENT_IDENTIFIER must be set in .env")
    http = session or requests
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Accept": "*/*",
        "costco.service": "restOrders",
        "costco.env": "ecom",
        "costco-x-wcs-clientId": client_id,
        "client-identifier": identifier,
        "Content-Type": "application/json-patch+json",
        "Origin": "https://www.costco.ca",
        "Referer": "https://www.costco.ca/",
    }
    numbers = sorted(set(item_numbers))
    found = {}
    for i in range(0, len(numbers), CHUNK):
        payload = {"query": QUERY, "variables": {
            "clientId": client_id, "itemNumbers": numbers[i:i + CHUNK],
            "locale": [locale], "warehouseNumber": str(warehouse)}}
        try:
            resp = http.post(URL, headers=headers, json=payload, timeout=20)
            resp.raise_for_status()
            data = resp.json()
        except (requests.RequestException, ValueError) as e:
            raise ProductLookupError(f"product lookup failed: {e}") from e
        for row in ((data.get("data") or {}).get("products") or {}).get("catalogData") or []:
            name = ((row.get("description") or {}).get("shortDescription") or "").strip()
            if name and row.get("itemNumber"):
                found[str(row["itemNumber"])] = name
    return found
