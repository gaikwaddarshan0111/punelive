import asyncio
import unittest

from unittest.mock import AsyncMock, patch
from app.services import cache


class TestCacheBackoff(unittest.IsolatedAsyncioTestCase):

    async def test_automatic_retry_and_recovery(self):

        recorded_intervals = []

        async def simulated_sleep(seconds):

            recorded_intervals.append(seconds)

            # Stop the background loop after recovery
            if len(recorded_intervals) == 7:
                raise asyncio.CancelledError()

        with patch(
            "app.services.cache.refresh_cache",
            new_callable=AsyncMock
        ) as mock_refresh, patch(
            "app.services.cache.asyncio.sleep",
            side_effect=simulated_sleep
        ):

            # Simulate five failures followed by success

            mock_refresh.side_effect = [
                RuntimeError("Simulated failure 1"),
                RuntimeError("Simulated failure 2"),
                RuntimeError("Simulated failure 3"),
                RuntimeError("Simulated failure 4"),
                RuntimeError("Simulated failure 5"),
                None
            ]

            with self.assertRaises(asyncio.CancelledError):
                await cache.background_sync()

            expected_intervals = [
                30,
                60,
                120,
                240,
                300,
                300,
                30
            ]

            self.assertEqual(
                recorded_intervals,
                expected_intervals
            )

            self.assertEqual(
                mock_refresh.await_count,
                6
            )

            self.assertLessEqual(
                max(recorded_intervals),
                cache.MAX_RETRY_INTERVAL
            )

            print(
                "\nRecorded intervals:",
                recorded_intervals

            )

            print("[PASS] Initial retry interval")
            print("[PASS] Exponential backoff")
            print("[PASS] Maximum retry interval")
            print("[PASS] Automatic retry")
            print("[PASS] Recovery interval reset")
            print("[PASS] Background task cancellation")


if __name__ == "__main__":
    unittest.main(verbosity=2)
