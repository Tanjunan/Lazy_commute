# Melbourne PTV Tram 70 Tracker & Alert System

A lightweight, local, and renter-friendly transit notification engine designed for Cremorne residents. It monitors Tram 70 departures from **Stop 9 (Lennox St/Swan St)** heading into the City/Flinders Street and sends real-time push notifications to your phone via **Telegram** when a tram is 15 minutes away, including any delays or disruptions.

---

## 🛠️ How to Get Your Free Credentials & Setup

This project costs **$0** to run and can be set up entirely in under 10 minutes.

### 1. Set Up Your Free Telegram Bot (Phone Notifications)
1. Search for `@BotFather` on Telegram and click **Start**.
2. Send the command `/newbot` and follow the prompts to name your bot (e.g., `CremorneTransitBot`).
3. Copy the **HTTP API Token** provided by BotFather (this goes into your `.env` file as `TELEGRAM_BOT_TOKEN`).
4. To find your personal Chat ID:
   - Search for `@userinfobot` on Telegram and click **Start**.
   - It will reply with your `Id` (this goes into your `.env` file as `TELEGRAM_CHAT_ID`).
5. Send a quick hello message to your newly created bot to initiate the chat!

### 2. Get Your Free PTV API Credentials
1. Register on the [PTV API Portal](https://api.ptv.vic.gov.au/) or submit a request on the [PTV Timetable API page](https://www.ptv.vic.gov.au/about-ptv/psd/ptv-timetable-api/).
2. You will receive a **Developer ID** (integer) and an **API Key** (Developer Key string).
3. Put these into your `.env` file as `PTV_DEV_ID` and `PTV_API_KEY`.

---

## 🚀 How to Run the Tracker

First, ensure your virtual environment is active and dependencies are installed:

```bash
# Activate virtual environment
source venv/bin/activate

# Install dependencies (requests, python-dotenv)
pip install -r requirements.txt
```

### Run Options:

#### A. Single Poll (Force Notification)
Test your setup and force a notification to send immediately:
```bash
python transit_tracker.py --now
```

#### B. Single Poll (Alert Window)
Checks if there is a tram 12-16 minutes away. If yes, it sends a notification. If no, it does nothing. (Perfect for scheduling with `cron`):
```bash
python transit_tracker.py
```

#### C. Continuous Commute Monitoring (Loop)
Runs in the background, checking PTV every minute, but **only** triggers alerts during the morning commute window (**Monday to Friday, 7:30 AM – 9:00 AM**):
```bash
python transit_tracker.py --loop
```

---

## ⏰ Automating with macOS Cron (Recommended)

Instead of keeping a terminal window open continuously, you can use macOS's built-in `cron` utility to execute the check every 5 minutes during your morning commute.

1. Open your terminal and run:
   ```bash
   crontab -e
   ```
2. Paste the following line to run the script every 5 minutes between 7:30 AM and 8:45 AM, Monday to Friday (adjust the paths to match your system):
   ```cron
   */5 7-8 * * 1-5 cd /Users/yumingtan/Documents/HomeProject && venv/bin/python transit_tracker.py > /dev/null 2>&1
   ```
3. Save and close. The tracker is now fully automated!

---

## 🧪 Running Unit Tests

Verify the math, time zone shifts, and cryptographic URL signatures of the script with the built-in test suite:

```bash
python -m unittest test_transit_tracker.py
```
