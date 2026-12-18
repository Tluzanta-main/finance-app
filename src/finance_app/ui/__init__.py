"""NiceGUI pages. Talk to services only, never to adapters."""

from __future__ import annotations

from finance_app.services.container import AppServices


def register_pages(services: AppServices) -> None:
    """Register every page route with NiceGUI."""
    raise NotImplementedError("T07")
