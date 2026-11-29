"""Futbol haftalık skor tahmini ve takım analiz motoru."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from engine.coupons import EXPERIMENTAL_MARKETS as EXPERIMENTAL_MARKETS
    from engine.ledger import compute_record_hash as compute_record_hash
    from engine.ledger import verify_ledger_hash_chain as verify_ledger_hash_chain

__all__ = ["EXPERIMENTAL_MARKETS", "compute_record_hash", "verify_ledger_hash_chain"]


def __getattr__(name: str) -> Any:
    if name in ("compute_record_hash", "verify_ledger_hash_chain"):
        from engine import ledger

        return getattr(ledger, name)
    if name == "EXPERIMENTAL_MARKETS":
        from engine import coupons

        return coupons.EXPERIMENTAL_MARKETS
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
