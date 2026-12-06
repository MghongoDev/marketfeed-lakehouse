"""Ingestion package initialization.

The package exposes its API clients as submodules. Importing a client here
would pull in HTTP dependencies for callers that only need the object store.
"""
