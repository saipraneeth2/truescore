"""Ingestion: the boundary between a data source and the database.

A source implements ProductSource (base.py); ingest() (loader.py) upserts whatever it
yields. The MVP ships one source, the synthetic dataset in app.seed. A marketplace
feed, a retailer API or a lab-results import plugs in by implementing the same
four methods; nothing downstream changes.
"""
