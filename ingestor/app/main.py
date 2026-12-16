"""Entrypoint for one DockWatch ingestion cycle across GBFS, CityBikes, and Campus CSV."""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

from app.config import IngestorSettings, load_settings
from app.metrics import push_ingestor_metrics
from app.publisher import RabbitMQPublisher
from app.sources import StagedBatch
from app.sources.citybikes import collect_citybikes
from app.sources.csv_source import CsvStagedItem, collect_csv_files, mark_csv_handled
from app.sources.gbfs import collect_gbfs
from app.staging import cleanup_old_staged_files

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [ingestor] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def run_cycle(settings: IngestorSettings) -> int:
    """Execute one ingestion cycle across all three sources independently."""
    started = time.monotonic()
    staging_dir = Path(settings.staging_dir)

    files_by_source: dict[str, int] = {
        settings.gbfs_source_id: 0,
        settings.citybikes_source_id: 0,
        settings.csv_source_id: 0,
    }
    errors_by_source: dict[str, int] = {
        settings.gbfs_source_id: 0,
        settings.citybikes_source_id: 0,
        settings.csv_source_id: 0,
    }

    staged_api_batches: list[StagedBatch] = []
    staged_csv_items: list[CsvStagedItem] = []
    citybikes_remaining_hour: int | None = None

    # 1. GBFS (Lyft Bike)
    try:
        gbfs_batch = collect_gbfs(settings)
        staged_api_batches.append(gbfs_batch)
        logger.info("Staged GBFS batch %s -> %s", gbfs_batch.batch_id, gbfs_batch.file_path)
    except Exception:
        errors_by_source[settings.gbfs_source_id] += 1
        logger.exception("GBFS collection failed")

    # 2. CityBikes (Santander Cycles)
    try:
        cb_result = collect_citybikes(settings)
        staged_api_batches.append(cb_result.batch)
        citybikes_remaining_hour = cb_result.remaining_hour
        logger.info(
            "Staged CityBikes batch %s -> %s",
            cb_result.batch.batch_id,
            cb_result.batch.file_path,
        )
    except Exception:
        errors_by_source[settings.citybikes_source_id] += 1
        logger.exception("CityBikes collection failed")

    # 3. Campus CSV (each file processed once; originals untouched)
    try:
        staged_csv_items = collect_csv_files(settings)
        logger.info("Staged %d new Campus CSV file(s)", len(staged_csv_items))
    except Exception:
        errors_by_source[settings.csv_source_id] += 1
        logger.exception("Campus CSV collection failed")

    # 4. Publish staged files to RabbitMQ with publisher confirms
    if staged_api_batches or staged_csv_items:
        try:
            with RabbitMQPublisher(settings) as publisher:
                for batch in staged_api_batches:
                    try:
                        publisher.publish_batch(
                            batch_id=batch.batch_id,
                            source=batch.source,
                            file_path=batch.file_path,
                            fetched_at=batch.fetched_at,
                        )
                        files_by_source[batch.source] += 1
                    except Exception:
                        errors_by_source[batch.source] += 1
                        logger.exception("Failed publishing batch %s (%s)", batch.batch_id, batch.source)

                for item in staged_csv_items:
                    try:
                        publisher.publish_batch(
                            batch_id=item.batch.batch_id,
                            source=item.batch.source,
                            file_path=item.batch.file_path,
                            fetched_at=item.batch.fetched_at,
                        )
                        mark_csv_handled(staging_dir, item.original_filename)
                        files_by_source[item.batch.source] += 1
                    except Exception:
                        errors_by_source[item.batch.source] += 1
                        logger.exception(
                            "Failed publishing CSV batch %s (%s); original remains unmarked for retry",
                            item.batch.batch_id,
                            item.original_filename,
                        )
        except Exception:
            for batch in staged_api_batches:
                errors_by_source[batch.source] += 1
            for item in staged_csv_items:
                errors_by_source[item.batch.source] += 1
            logger.exception("RabbitMQ publisher connection failed")

    # 5. Clean up staged files older than staging_retention_hours (24h)
    try:
        removed = cleanup_old_staged_files(staging_dir, settings.staging_retention_hours)
        if removed:
            logger.info("Cleaned up %d expired staged file(s)", removed)
    except Exception:
        logger.exception("Staged file retention cleanup failed")

    duration = time.monotonic() - started
    total_files = sum(files_by_source.values())
    total_errors = sum(errors_by_source.values())
    last_success_ts = time.time() if (total_files > 0 or total_errors == 0) else None

    push_ingestor_metrics(
        pushgateway_url=settings.pushgateway_url,
        duration_seconds=duration,
        files_by_source=files_by_source,
        errors_by_source=errors_by_source,
        last_success_timestamp=last_success_ts,
        citybikes_remaining_hour=citybikes_remaining_hour,
    )

    logger.info(
        "Cycle finished in %.2fs (published=%d, errors=%d)",
        duration,
        total_files,
        total_errors,
    )
    return 1 if total_errors > 0 and total_files == 0 else 0


def main() -> None:
    settings = load_settings()
    sys.exit(run_cycle(settings))


if __name__ == "__main__":
    main()
