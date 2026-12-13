"""Unit tests for Tapo S200D trigger log parsing and deduplication."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import types
import unittest

# Load const.py and parser.py without importing Home Assistant
COMPONENT_DIR = (
    Path(__file__).resolve().parent.parent / "custom_components" / "tapo_s200d_ctp"
)

pkg = types.ModuleType("tapo_s200d_ctp")
pkg.__path__ = [str(COMPONENT_DIR)]
sys.modules["tapo_s200d_ctp"] = pkg

for mod_name in ("const", "parser"):
    spec = importlib.util.spec_from_file_location(
        f"tapo_s200d_ctp.{mod_name}", COMPONENT_DIR / f"{mod_name}.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[f"tapo_s200d_ctp.{mod_name}"] = mod
    spec.loader.exec_module(mod)

const = sys.modules["tapo_s200d_ctp.const"]
parser = sys.modules["tapo_s200d_ctp.parser"]


class TestExtractTriggerLogs(unittest.TestCase):
    """Tests for extract_trigger_logs."""

    def test_real_h100_payload(self) -> None:
        payload = {
            "control_child": {
                "responseData": {
                    "result": {
                        "start_id": 168182,
                        "logs": [
                            {
                                "timestamp": 1796951261,
                                "eventId": "3a1d060b",
                                "event": "rotation",
                                "params": {"rotate_deg": -90},
                                "id": 168182,
                            },
                            {
                                "timestamp": 1796950192,
                                "eventId": "f016e51c",
                                "event": "doubleClick",
                                "id": 168170,
                            },
                        ],
                    }
                }
            }
        }
        start_id, logs = parser.extract_trigger_logs(payload)
        self.assertEqual(start_id, 168182)
        self.assertEqual(len(logs), 2)

    def test_malformed_payload(self) -> None:
        start_id, logs = parser.extract_trigger_logs({})
        self.assertIsNone(start_id)
        self.assertEqual(logs, [])


class TestParseRawLog(unittest.TestCase):
    """Tests for parse_raw_log."""

    def test_single_click(self) -> None:
        ev = parser.parse_raw_log(
            {
                "timestamp": 1796950168,
                "eventId": "abc",
                "event": "singleClick",
                "id": 100,
            }
        )
        self.assertIsNotNone(ev)
        assert ev is not None
        self.assertEqual(ev.event_type, const.EVENT_SINGLE_CLICK)
        self.assertEqual(ev.rotate_deg, 0)
        self.assertEqual(ev.abs_degrees, 0)
        self.assertEqual(ev.direction, "none")

    def test_double_click(self) -> None:
        ev = parser.parse_raw_log(
            {
                "timestamp": 1796950192,
                "eventId": "def",
                "event": "doubleClick",
                "id": 101,
            }
        )
        self.assertIsNotNone(ev)
        assert ev is not None
        self.assertEqual(ev.event_type, const.EVENT_DOUBLE_CLICK)
        self.assertEqual(ev.direction, "none")

    def test_rotate_clockwise(self) -> None:
        ev = parser.parse_raw_log(
            {
                "timestamp": 1796951200,
                "eventId": "rot1",
                "event": "rotation",
                "params": {"rotate_deg": 45},
                "id": 102,
            }
        )
        self.assertIsNotNone(ev)
        assert ev is not None
        self.assertEqual(ev.event_type, const.EVENT_ROTATE_CLOCKWISE)
        self.assertEqual(ev.rotate_deg, 45)
        self.assertEqual(ev.abs_degrees, 45)
        self.assertEqual(ev.direction, "clockwise")

    def test_rotate_counterclockwise(self) -> None:
        ev = parser.parse_raw_log(
            {
                "timestamp": 1796951261,
                "eventId": "rot2",
                "event": "rotation",
                "params": {"rotate_deg": -90},
                "id": 103,
            }
        )
        self.assertIsNotNone(ev)
        assert ev is not None
        self.assertEqual(ev.event_type, const.EVENT_ROTATE_COUNTERCLOCKWISE)
        self.assertEqual(ev.rotate_deg, -90)
        self.assertEqual(ev.abs_degrees, 90)
        self.assertEqual(ev.direction, "counterclockwise")

    def test_zero_degree_rotation_ignored(self) -> None:
        ev = parser.parse_raw_log(
            {
                "timestamp": 1796951262,
                "eventId": "rot0",
                "event": "rotation",
                "params": {"rotate_deg": 0},
                "id": 104,
            }
        )
        self.assertIsNone(ev)


class TestTriggerLogTracker(unittest.TestCase):
    """Tests for TriggerLogTracker seeding, ordering, and deduplication."""

    def test_seed_does_not_replay_history(self) -> None:
        tracker = parser.TriggerLogTracker()
        initial_logs = [
            {"id": 50, "event": "singleClick", "timestamp": 1000},
            {"id": 49, "event": "doubleClick", "timestamp": 999},
        ]
        events = tracker.process("btn1", initial_logs, start_id=50)
        self.assertEqual(events, [])
        self.assertTrue(tracker.is_seeded("btn1"))
        self.assertEqual(tracker.last_seen_id("btn1"), 50)

    def test_emits_only_new_events_in_chronological_order(self) -> None:
        tracker = parser.TriggerLogTracker()
        tracker.process("btn1", [{"id": 50, "event": "singleClick", "timestamp": 1000}])

        # Hub returns newest-first
        poll_logs = [
            {"id": 53, "event": "rotation", "params": {"rotate_deg": 30}, "timestamp": 1003},
            {"id": 52, "event": "doubleClick", "timestamp": 1002},
            {"id": 51, "event": "rotation", "params": {"rotate_deg": -60}, "timestamp": 1001},
            {"id": 50, "event": "singleClick", "timestamp": 1000},
        ]
        events = tracker.process("btn1", poll_logs)
        self.assertEqual([e.log_id for e in events], [51, 52, 53])
        self.assertEqual(
            [e.event_type for e in events],
            [
                const.EVENT_ROTATE_COUNTERCLOCKWISE,
                const.EVENT_DOUBLE_CLICK,
                const.EVENT_ROTATE_CLOCKWISE,
            ],
        )

        # Polling same batch again yields nothing
        self.assertEqual(tracker.process("btn1", poll_logs), [])

    def test_hub_reset_wraparound(self) -> None:
        tracker = parser.TriggerLogTracker()
        tracker.process("btn1", [{"id": 150000, "event": "singleClick", "timestamp": 1000}])
        # After hub factory reset, IDs restart near 1
        events = tracker.process("btn1", [{"id": 5, "event": "singleClick", "timestamp": 2000}])
        self.assertEqual(events, [])
        self.assertEqual(tracker.last_seen_id("btn1"), 5)

        # Next real event after reset fires normally
        events2 = tracker.process("btn1", [{"id": 6, "event": "doubleClick", "timestamp": 2001}])
        self.assertEqual(len(events2), 1)
        self.assertEqual(events2[0].event_type, const.EVENT_DOUBLE_CLICK)


if __name__ == "__main__":
    unittest.main()
