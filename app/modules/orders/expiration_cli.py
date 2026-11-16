from __future__ import annotations

import argparse
import logging
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.modules.orders.expiration import (
    ExpirationBatchResult,
    expire_pending_order_reservations,
)

logger = logging.getLogger(__name__)


def run_expiration_batches(
    session_factory: Callable[[], Session],
    *,
    batch_size: int = 100,
) -> ExpirationBatchResult:
    orders_cancelled = 0
    reservations_expired = 0

    while True:
        with session_factory() as db:
            try:
                batch = expire_pending_order_reservations(
                    db,
                    now=datetime.now(UTC),
                    batch_size=batch_size,
                )
                db.commit()
            except Exception:
                db.rollback()
                raise

        orders_cancelled += batch.orders_cancelled
        reservations_expired += batch.reservations_expired

        logger.info(
            "Lote concluído: %s pedidos cancelados, %s reservas expiradas.",
            batch.orders_cancelled,
            batch.reservations_expired,
        )

        if batch.orders_cancelled == 0:
            break

    return ExpirationBatchResult(
        orders_cancelled=orders_cancelled,
        reservations_expired=reservations_expired,
    )


def positive_batch_size(value: str) -> int:
    try:
        size = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            "O tamanho do lote deve ser um número inteiro."
        ) from error

    if not 1 <= size <= 1000:
        raise argparse.ArgumentTypeError("O tamanho do lote deve estar entre 1 e 1000.")

    return size


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Expira reservas vencidas de pedidos pendentes."
    )
    parser.add_argument(
        "--batch-size",
        type=positive_batch_size,
        default=100,
        help="Quantidade máxima de pedidos por transação (padrão: 100).",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    try:
        result = run_expiration_batches(
            SessionLocal,
            batch_size=args.batch_size,
        )
    except Exception:
        logger.exception("Falha ao expirar reservas de pedidos.")
        return 1

    logger.info(
        "Expiração finalizada: %s pedidos cancelados e %s reservas expiradas.",
        result.orders_cancelled,
        result.reservations_expired,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
