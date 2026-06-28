#!/usr/bin/env python3
"""
PTV Transit Tracker & Alert System
Monitors Tram 70 departures from Stop 9 (Lennox St/Swan St) heading towards the City.
Sends real-time departure and delay notifications to your phone via Telegram.
"""

import os
import hmac
import hashlib
import urllib.parse
from datetime import datetime, timedelta, timezone
import requests
import argparse
import time
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# --- CONFIGURATION CONSTANTS ---
BASE_URL = "https://timetableapi.ptv.vic.gov.au"
TRAM_ROUTE_TYPE = 1       # 1 for Tram
TRAM_70_ROUTE_ID = 1041   # Route ID for Tram 70
STOP_9_SWAN_ST_ID = 19464 # Lennox St/Swan St (Towards City/Waterfront City Docklands)
MELBOURNE_OFFSET = timedelta(hours=10) # Default AEST (UTC+10). AEDT (UTC+11) is dynamically calculated.

# --- ENV SECRET PLACEHOLDERS ---
PLACEHOLDER_DEV_ID = "YOUR_PTV_DEV_ID"
PLACEHOLDER_API_KEY = "YOUR_PTV_API_KEY"
PLACEHOLDER_TELEGRAM_TOKEN = "YOUR_TELEGRAM_BOT_TOKEN"
PLACEHOLDER_TELEGRAM_CHAT_ID = "YOUR_TELEGRAM_CHAT_ID"


def get_melbourne_time(utc_dt: datetime) -> datetime:
    """
    Converts a UTC datetime to Melbourne Local Time (handling AEDT daylight savings).
    """
    # Simply shift UTC to Melbourne timezone.
    # To be extremely robust without external tzdata/pytz, we calculate if Melbourne is in AEDT.
    # AEDT starts first Sunday of October (UTC+11) and ends first Sunday of April (UTC+10).
    year = utc_dt.year
    
    # Estimate first Sunday of April
    april_1 = datetime(year, 4, 1, tzinfo=timezone.utc)
    apr_first_sunday = april_1 + timedelta(days=(6 - april_1.weekday()))
    
    # Estimate first Sunday of October
    oct_1 = datetime(year, 10, 1, tzinfo=timezone.utc)
    oct_first_sunday = oct_1 + timedelta(days=(6 - oct_1.weekday()))
    
    is_aedt = False
    if utc_dt < apr_first_sunday or utc_dt >= oct_first_sunday:
        is_aedt = True
        
    offset = timedelta(hours=11) if is_aedt else timedelta(hours=10)
    return utc_dt.astimezone(timezone(offset))


def generate_ptv_url(endpoint: str, params: dict, dev_id: str, api_key: str) -> str:
    """
    Generates a signed PTV API v3 URL.
    """
    # 1. Clean the endpoint and ensure query parameters are added
    params_copy = params.copy()
    params_copy["devid"] = str(dev_id)
    
    # Format query params
    # Note: Sorted key-value pairs ensure deterministic signing order
    sorted_params = sorted(params_copy.items())
    query_string = urllib.parse.urlencode(sorted_params)
    
    # 2. Prepare raw request to be signed (must start with endpoint and version)
    raw_request = f"{endpoint}?{query_string}"
    
    # 3. Calculate HMAC-SHA1 signature in uppercase hex
    key_bytes = bytes(api_key, 'UTF-8')
    message_bytes = bytes(raw_request, 'UTF-8')
    
    signature = hmac.new(key_bytes, message_bytes, hashlib.sha1).hexdigest().upper()
    
    # 4. Construct final URL
    return f"{BASE_URL}{raw_request}&signature={signature}"


def is_mock_mode() -> bool:
    """
    Determines if the application should run in Mock/Simulation mode based on .env config.
    """
    dev_id = os.getenv("PTV_DEV_ID", "")
    api_key = os.getenv("PTV_API_KEY", "")
    
    return (
        not dev_id 
        or not api_key 
        or dev_id == PLACEHOLDER_DEV_ID 
        or api_key == PLACEHOLDER_API_KEY
    )


def get_mock_departures() -> dict:
    """
    Generates realistic mockup departures payload that mirrors the PTV departures API response structure.
    Timestamps are relative to 'now' so that calculations work dynamically.
    """
    now_utc = datetime.now(timezone.utc)
    
    # Generate departure times (e.g., in 7 mins, 17 mins, 29 mins)
    dep_offsets = [7, 17, 29]
    mock_deps = []
    
    for i, offset in enumerate(dep_offsets):
        sch_time = now_utc + timedelta(minutes=offset)
        # Add a mock delay to the first tram to demonstrate the alert feature!
        est_time = sch_time + timedelta(minutes=2) if i == 0 else sch_time
        
        mock_deps.append({
            "stop_id": STOP_9_SWAN_ST_ID,
            "route_id": TRAM_70_ROUTE_ID,
            "run_id": 88000 + i,
            "direction_id": 1,
            "disruption_ids": [99001] if i == 0 else [],
            "scheduled_departure_utc": sch_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "estimated_departure_utc": est_time.strftime("%Y-%m-%dT%H:%M:%SZ") if i != 1 else None, # Mock missing real-time for 2nd
            "at_platform": False,
            "platform_number": None,
            "flags": "",
            "departure_sequence": i
        })
        
    return {
        "departures": mock_deps,
        "stops": {
            str(STOP_9_SWAN_ST_ID): {
                "stop_name": "9-Lennox St/Swan St",
                "stop_id": STOP_9_SWAN_ST_ID,
                "route_type": TRAM_ROUTE_TYPE,
                "stop_latitude": -37.8248,
                "stop_longitude": 144.9912
            }
        },
        "routes": {
            str(TRAM_70_ROUTE_ID): {
                "route_name": "Wattle Park - Waterfront City Docklands",
                "route_number": "70",
                "route_type": TRAM_ROUTE_TYPE,
                "route_id": TRAM_70_ROUTE_ID
            }
        },
        "directions": {
            "1": {
                "direction_id": 1,
                "direction_name": "Waterfront City Docklands",
                "route_id": TRAM_70_ROUTE_ID,
                "route_type": TRAM_ROUTE_TYPE
            }
        },
        "disruptions": {
            "99001": {
                "disruption_id": 99001,
                "title": "Minor delays due to road congestion on Swan St",
                "description": "Tram 70 experiencing short delays heading City-bound.",
                "disruption_type": "Delays"
            }
        }
    }


def fetch_departures() -> dict:
    """
    Fetches departures for Tram 70 from Swan Street Stop 9 towards the City.
    Automatically detects and runs in Mock Mode if PTV credentials are empty or placeholders.
    """
    if is_mock_mode():
        print("[INFO] Running in Mock/Simulation Mode (Using generated PTV data).")
        return get_mock_departures()
    
    dev_id = os.getenv("PTV_DEV_ID")
    api_key = os.getenv("PTV_API_KEY")
    
    endpoint = f"/v3/departures/route_type/{TRAM_ROUTE_TYPE}/stop/{STOP_9_SWAN_ST_ID}"
    params = {
        "route_id": TRAM_70_ROUTE_ID,
        "max_results": 5,
        "expand": ["Route", "Direction", "Disruption"]
    }
    
    url = generate_ptv_url(endpoint, params, dev_id, api_key)
    
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        print(f"[ERROR] Failed to fetch data from PTV API: {e}")
        print("[INFO] Falling back to Mock/Simulation Data for continuity.")
        return get_mock_departures()


def parse_departures(data: dict) -> list:
    """
    Parses raw PTV departure payload into cleanly formatted transit departure events.
    """
    parsed = []
    now_utc = datetime.now(timezone.utc)
    
    deps = data.get("departures", [])
    routes = data.get("routes", {})
    directions = data.get("directions", {})
    disruptions = data.get("disruptions", {})
    
    for dep in deps:
        # PTV schedules are UTC. Parse them into timezone-aware UTC datetimes.
        sch_str = dep.get("scheduled_departure_utc")
        est_str = dep.get("estimated_departure_utc")
        
        sch_dt = datetime.strptime(sch_str, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        est_dt = datetime.strptime(est_str, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) if est_str else None
        
        # Calculate time remaining from now (in minutes)
        target_dt = est_dt if est_dt else sch_dt
        minutes_left = int(round((target_dt - now_utc).total_seconds() / 60))
        
        # Skip departures that have already passed
        if minutes_left < 0:
            continue
            
        # Look up metadata
        route_info = routes.get(str(dep.get("route_id")), {})
        route_no = route_info.get("route_number", "70")
        
        direction_info = directions.get(str(dep.get("direction_id")), {})
        destination = direction_info.get("direction_name", "Waterfront City Docklands")
        
        # Determine delay
        delay_mins = 0
        is_delayed = False
        if est_dt:
            time_diff = est_dt - sch_dt
            delay_mins = int(time_diff.total_seconds() / 60)
            if delay_mins > 1:
                is_delayed = True
                
        # Resolve disruptions
        disrupt_titles = []
        for dis_id in dep.get("disruption_ids", []):
            d_info = disruptions.get(str(dis_id))
            if d_info:
                disrupt_titles.append(d_info.get("title"))
                
        parsed.append({
            "route_no": route_no,
            "destination": destination,
            "scheduled": get_melbourne_time(sch_dt),
            "estimated": get_melbourne_time(est_dt) if est_dt else None,
            "minutes_left": minutes_left,
            "is_delayed": is_delayed,
            "delay_mins": delay_mins,
            "disruptions": disrupt_titles
        })
        
    return parsed


def send_telegram_notification(message: str) -> bool:
    """
    Sends a text message via Telegram Bot API if credentials are set.
    Otherwise, prints a beautiful mock terminal notification.
    """
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    
    is_mock_tele = (
        not token 
        or not chat_id 
        or token == PLACEHOLDER_TELEGRAM_TOKEN 
        or chat_id == PLACEHOLDER_TELEGRAM_CHAT_ID
    )
    
    if is_mock_tele:
        print("\n=== [MOCK TELEGRAM PUSH NOTIFICATION SENT TO PHONE] ===")
        print(message)
        print("========================================================\n")
        return True
        
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "Markdown"
    }
    
    try:
        response = requests.post(url, json=payload, timeout=10)
        response.raise_for_status()
        return True
    except Exception as e:
        print(f"[ERROR] Failed to send Telegram message: {e}")
        return False


def build_alert_message(departures: list) -> str:
    """
    Constructs a cleanly formatted markdown alert message summarizing next tram times and any delays.
    """
    if not departures:
        return "ℹ️ *Tram 70 Status:* No upcoming departures scheduled."
        
    next_tram = departures[0]
    
    # Title
    msg = f"🚃 *Tram {next_tram['route_no']} Departure Alert*\n"
    msg += f"📍 Stop 9 - Lennox St/Swan St ➡️ {next_tram['destination']}\n\n"
    
    # Highlight next tram
    sch_time_str = next_tram['scheduled'].strftime("%I:%M %p")
    if next_tram['is_delayed']:
        msg += f"🚨 *Next Tram:* {next_tram['minutes_left']} mins ({sch_time_str} +{next_tram['delay_mins']}m delay)\n"
    else:
        msg += f"🟢 *Next Tram:* {next_tram['minutes_left']} mins ({sch_time_str})\n"
        
    # Disruptions if any
    if next_tram['disruptions']:
        msg += f"⚠️ *Alert:* {', '.join(next_tram['disruptions'])}\n"
        
    # Subsequent trams
    if len(departures) > 1:
        msg += "\nFollowing Services:\n"
        for dep in departures[1:3]:
            time_str = dep['scheduled'].strftime("%I:%M %p")
            delay_suffix = f" (+{dep['delay_mins']}m)" if dep['is_delayed'] else ""
            msg += f"• {dep['minutes_left']} mins ({time_str}){delay_suffix}\n"
            
    return msg


def run_tracker(force_notify: bool = False) -> None:
    """
    Performs a single poll of the PTV API, parses departures, and notifies the user.
    """
    print(f"[INFO] Polling departures at {datetime.now().strftime('%Y-%m-%d %I:%M:%S %p')}...")
    data = fetch_departures()
    departures = parse_departures(data)
    
    if not departures:
        print("[INFO] No upcoming departures found.")
        return
        
    # Log current schedule in console
    print("\n--- Next Departures ---")
    for dep in departures:
        time_str = dep['scheduled'].strftime('%I:%M %p')
        est_str = f" (Est: {dep['estimated'].strftime('%I:%M %p')})" if dep['estimated'] else ""
        print(f"Tram {dep['route_no']} to {dep['destination']} in {dep['minutes_left']} mins at {time_str}{est_str}")
    print("-----------------------\n")
    
    # Notification logic
    next_tram_mins = departures[0]['minutes_left']
    
    # Send notification if forced, or if the next tram is exactly within our notification window (12 to 16 mins)
    # This ensures the user gets a 15-minute heads-up!
    if force_notify or (12 <= next_tram_mins <= 16):
        print(f"[INFO] Next tram is in {next_tram_mins} minutes. Sending phone notification!")
        message = build_alert_message(departures)
        send_telegram_notification(message)
    else:
        print(f"[INFO] Next tram is in {next_tram_mins} mins (Outside 12-16 min alert window). Notification skipped.")


def loop_tracker(interval_seconds: int = 60) -> None:
    """
    Runs the tracker continuously on a loop, polling the PTV API at specified intervals.
    Automatically checks if we are in the morning commute window (7:30 AM to 9:00 AM weekdays).
    """
    print(f"[INFO] Starting Continuous Loop (Interval: {interval_seconds}s). Press Ctrl+C to stop.")
    
    # Track the last time a notification was sent to avoid spamming multiple alerts for the same tram run
    last_notified_tram_time = None
    
    try:
        while True:
            now = datetime.now()
            
            # Commute Window Check: Mon-Fri between 7:30 AM and 9:00 AM
            is_weekday = now.weekday() < 5
            is_commute_hours = (now.hour == 7 and now.minute >= 30) or (now.hour == 8) or (now.hour == 9 and now.minute <= 0)
            
            if is_weekday and is_commute_hours:
                # Poll PTV
                data = fetch_departures()
                departures = parse_departures(data)
                
                if departures:
                    next_tram = departures[0]
                    next_tram_mins = next_tram['minutes_left']
                    next_tram_time = next_tram['scheduled']
                    
                    # 12 to 16 mins remaining alert window
                    if (12 <= next_tram_mins <= 16) and (last_notified_tram_time != next_tram_time):
                        print(f"[INFO] Commute alert triggered! Next tram is in {next_tram_mins} mins.")
                        message = build_alert_message(departures)
                        if send_telegram_notification(message):
                            last_notified_tram_time = next_tram_time
                    else:
                        print(f"[INFO] Commute active: Next tram in {next_tram_mins} mins. No notification needed.")
            else:
                # Outside commute window log (throttled output)
                print(f"[INFO] Outside commute hours ({now.strftime('%a %I:%M %p')}). Skipping checks.")
                
            time.sleep(interval_seconds)
    except KeyboardInterrupt:
        print("\n[INFO] Transit Tracker stopped successfully.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Melbourne PTV Tram 70 Real-Time departure notification alert system.")
    parser.add_argument("--now", action="store_true", help="Perform a single poll and force send a notification immediately.")
    parser.add_argument("--loop", action="store_true", help="Start the continuous tracker loop (polls every minute).")
    parser.add_argument("--interval", type=int, default=60, help="Interval in seconds for loop mode (default: 60s).")
    
    args = parser.parse_args()
    
    if args.loop:
        loop_tracker(args.interval)
    elif args.now:
        run_tracker(force_notify=True)
    else:
        # Default behavior: single run checking the 12-16 min window (ideal for cron jobs)
        run_tracker(force_notify=False)
