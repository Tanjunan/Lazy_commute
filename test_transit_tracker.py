import unittest
from unittest.mock import patch, MagicMock
from datetime import datetime, timezone, timedelta
import os

# Import functions to test
from transit_tracker import (
    get_melbourne_time,
    generate_ptv_url,
    is_mock_mode,
    get_mock_departures,
    parse_departures,
    build_alert_message,
    TRAM_70_ROUTE_ID,
    STOP_9_SWAN_ST_ID
)

class TestTransitTracker(unittest.TestCase):

    def test_get_melbourne_time_aedt(self):
        # A date in January is definitely in AEDT (Daylight Savings, UTC+11)
        utc_dt = datetime(2026, 1, 15, 12, 0, 0, tzinfo=timezone.utc)
        melb_dt = get_melbourne_time(utc_dt)
        self.assertEqual(melb_dt.tzinfo.utcoffset(melb_dt), timedelta(hours=11))
        self.assertEqual(melb_dt.hour, 23)

    def test_get_melbourne_time_aest(self):
        # A date in June is definitely in AEST (Standard Time, UTC+10)
        utc_dt = datetime(2026, 6, 15, 12, 0, 0, tzinfo=timezone.utc)
        melb_dt = get_melbourne_time(utc_dt)
        self.assertEqual(melb_dt.tzinfo.utcoffset(melb_dt), timedelta(hours=10))
        self.assertEqual(melb_dt.hour, 22)

    def test_generate_ptv_url(self):
        endpoint = "/v3/departures"
        params = {"route_id": 1041}
        dev_id = "12345"
        api_key = "abcde-12345"
        
        url = generate_ptv_url(endpoint, params, dev_id, api_key)
        
        # Verify the base structure is correct
        self.assertTrue(url.startswith("https://timetableapi.ptv.vic.gov.au/v3/departures?"))
        # Verify devid is present
        self.assertIn("devid=12345", url)
        # Verify route_id is present
        self.assertIn("route_id=1041", url)
        # Verify signature is appended at the end
        self.assertIn("signature=", url)

    @patch.dict(os.environ, {"PTV_DEV_ID": "12345", "PTV_API_KEY": "abcde"})
    def test_is_mock_mode_false(self):
        self.assertFalse(is_mock_mode())

    @patch.dict(os.environ, {"PTV_DEV_ID": "YOUR_PTV_DEV_ID", "PTV_API_KEY": "abcde"})
    def test_is_mock_mode_true_with_placeholder(self):
        self.assertTrue(is_mock_mode())

    @patch.dict(os.environ, {"PTV_DEV_ID": "", "PTV_API_KEY": ""})
    def test_is_mock_mode_true_with_empty(self):
        self.assertTrue(is_mock_mode())

    def test_get_mock_departures(self):
        data = get_mock_departures()
        self.assertIn("departures", data)
        self.assertIn("stops", data)
        self.assertIn("routes", data)
        self.assertIn("directions", data)
        self.assertEqual(len(data["departures"]), 3)

    def test_parse_departures(self):
        # Construct a small mock response dictionary
        now_utc = datetime.now(timezone.utc)
        sch_time = now_utc + timedelta(minutes=10)
        est_time = now_utc + timedelta(minutes=12)
        
        mock_data = {
            "departures": [
                {
                    "stop_id": STOP_9_SWAN_ST_ID,
                    "route_id": TRAM_70_ROUTE_ID,
                    "run_id": 111,
                    "direction_id": 1,
                    "disruption_ids": [444],
                    "scheduled_departure_utc": sch_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "estimated_departure_utc": est_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "at_platform": False,
                    "platform_number": None,
                    "flags": "",
                    "departure_sequence": 0
                }
            ],
            "stops": {
                str(STOP_9_SWAN_ST_ID): {"stop_name": "Stop 9"}
            },
            "routes": {
                str(TRAM_70_ROUTE_ID): {"route_number": "70", "route_name": "Tram 70"}
            },
            "directions": {
                "1": {"direction_name": "Waterfront City"}
            },
            "disruptions": {
                "444": {"title": "Road congestion"}
            }
        }
        
        parsed = parse_departures(mock_data)
        
        self.assertEqual(len(parsed), 1)
        item = parsed[0]
        self.assertEqual(item["route_no"], "70")
        self.assertEqual(item["destination"], "Waterfront City")
        self.assertEqual(item["minutes_left"], 12) # calculated using estimated departure
        self.assertTrue(item["is_delayed"])
        self.assertEqual(item["delay_mins"], 2)
        self.assertIn("Road congestion", item["disruptions"])

    def test_build_alert_message(self):
        # Create small mock parsed departure items
        now_melb = datetime.now()
        departures = [
            {
                "route_no": "70",
                "destination": "Waterfront City Docklands",
                "scheduled": now_melb + timedelta(minutes=15),
                "estimated": now_melb + timedelta(minutes=15),
                "minutes_left": 15,
                "is_delayed": False,
                "delay_mins": 0,
                "disruptions": []
            },
            {
                "route_no": "70",
                "destination": "Waterfront City Docklands",
                "scheduled": now_melb + timedelta(minutes=30),
                "estimated": now_melb + timedelta(minutes=32),
                "minutes_left": 32,
                "is_delayed": True,
                "delay_mins": 2,
                "disruptions": []
            }
        ]
        
        msg = build_alert_message(departures)
        
        self.assertIn("Tram 70 Departure Alert", msg)
        self.assertIn("Next Tram:* 15 mins", msg)
        self.assertIn("Following Services", msg)
        self.assertIn("32 mins", msg)
        self.assertIn("(+2m)", msg)

if __name__ == "__main__":
    unittest.main()
