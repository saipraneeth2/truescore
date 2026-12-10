"""Ingestion: the boundary between a data source and the database.

A source implements ProductSource (base.py); ingest() (loader.py) upserts whatever it
yields. Two sources ship: the synthetic dataset in app.seed, loaded in bulk, and Open
Food Facts (open_food_facts.py), asked one barcode at a time through the
ProductLookup contract when a scanned product is not stored yet. A marketplace feed,
a retailer API or a lab-results import plugs in by implementing the same four
methods; nothing downstream changes.
"""
