import asyncio
import unittest

from time import time
from unittest.mock import AsyncMock, patch

from app.schemas.bus import BusPosition
from app.services import cache

class TestCacheRecovery(unittest.IsolatedAsyncioTestCase):

    async def test_failure_and_recovery(self):

        # Create a simulated bus

        bus = BusPosition(
            bus_id="TEST-BUS-001",
            latitude=18.5204,
            longitude=73.8567,
            bearing=90,
            timestamp=int(time())
        )

        with patch(
            "app.services.cache.get_live_buses",
            new_callable=AsyncMock
        ) as mock_gps, patch(
            "app.services.cache.get_vehicle_routes",
            new_callable=AsyncMock
        ) as mock_trips:

            # Stage 1: Successful synchronization

            mock_gps.return_value = [bus]
            mock_trips.return_value = {}

            await cache.refresh_cache()

            health = cache.get_cache_health()

            self.assertTrue(health["gps_feed_available"])
            self.assertTrue(health["trip_feed_available"])
            self.assertEqual(health["cached_buses"], 1)
            self.assertEqual(health["live_buses"], 1)
            self.assertEqual(health["consecutive_failures"], 0)
            self.assertIsNotNone(health["last_success"])

            previous_success = health["last_success"]

            print("\n[PASS] Initial synchronization")

            # Stage 2: Simulate upstream failure

            mock_gps.side_effect = RuntimeError(
                "Simulated GPS API failure"
            )

            mock_trips.side_effect = RuntimeError(
                "Simulated Trip API failure"
            )

            with self.assertRaises(RuntimeError):
                await cache.refresh_cache()

            health = cache.get_cache_health()

            self.assertFalse(health["gps_feed_available"])
            self.assertFalse(health["trip_feed_available"])
            self.assertEqual(health["consecutive_failures"], 1)
            self.assertIsNotNone(health["last_error"])
            self.assertIsNotNone(health["trip_feed_error"])

            print("[PASS] Upstream failure detected")

            # Stage 3: Validate cache retention

            self.assertEqual(health["cached_buses"], 1)
            self.assertEqual(
                health["last_success"],
                previous_success
            )

            self.assertIsNotNone(
                cache.get_cached_bus("TEST-BUS-001")
            )

            print("[PASS] Existing cache retained")

            # Stage 4: Simulate upstream recovery

            mock_gps.side_effect = None
            mock_trips.side_effect = None

            mock_gps.return_value = [bus]
            mock_trips.return_value = {}

            await cache.refresh_cache()

            health = cache.get_cache_health()

            self.assertTrue(health["gps_feed_available"])
            self.assertTrue(health["trip_feed_available"])
            self.assertEqual(health["consecutive_failures"], 0)
            self.assertIsNone(health["last_error"])
            self.assertIsNone(health["trip_feed_error"])
            self.assertEqual(health["cached_buses"], 1)

            print("[PASS] Upstream recovery")
            print("[PASS] Failure counter reset")
            print("[PASS] Error messages cleared")


if __name__ == "__main__":
    unittest.main(verbosity=2)
