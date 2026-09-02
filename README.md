# 🏠 Smart House Security System using Computer Vision

An intelligent, real-time Computer Vision security surveillance system that monitors house entrances, recognizes authorized family members without triggering alarms, and automatically captures photo evidence and emails an immediate alert to the admin whenever an unknown intruder is detected.

---

## 🌟 Key Features

- 👨‍👩‍👧‍👦 **Family Face Whitelisting**: Enroll family members via live webcam snapshots or photos. Enrolled members are recognized with a **Green Box & Name** (`ACCESS GRANTED`) and **do NOT send any email alerts**.
- 🚨 **Intruder Detection & Alert**: Unknown faces are tagged with a **Red Box** (`UNAUTHORIZED ENTRY`), instantly capturing a high-resolution snapshot with a timestamp banner.
- 📧 **Automated Email Dispatch**: Sends an email to the admin with the intruder's photo attached directly via SMTP (supports Gmail, Outlook, or custom SMTP).
- 🛡️ **Anti-Spam Alert Cooldown**: Configurable cooldown timer (e.g. 30 seconds) prevents spamming the admin if an intruder lingers in front of the camera.
- 🌐 **Modern Web Dashboard UI**: Monitor live video, view recent intrusions gallery, enroll family members, and adjust AI sensitivity settings directly from your browser.
- 💻 **Standalone Desktop Monitor**: Option to run high-speed real-time OpenCV HUD window (`main_security.py`).

---

## 🚀 Quick Start Guide

### 1. Install Dependencies
Make sure Python 3.8+ is installed on your computer, then install the required packages:

```bash
pip install -r requirements.txt
```

### 2. Enroll Family Members Initially

You can enroll family members using either the **Web Dashboard** or the **CLI tool**:

#### Option A: Using CLI
```bash
# Interactive Menu
python enroll_faces.py

# Or direct command:
python enroll_faces.py --name "Mom" --relation "Mother"
```
*Look at the webcam and press `SPACEBAR` or `S` to take snapshots from different angles, then press `Q` when finished.*

#### Option B: Using Existing Photos
```bash
python enroll_faces.py --name "John" --photos "C:/path/to/photos"
```

---

### 3. Run Surveillance

#### Method 1: Web Dashboard (Recommended)
```bash
python app.py
```
Open your browser and navigate to: **[http://localhost:5000](http://localhost:5000)**

- **Live Surveillance**: View real-time video stream with AI bounding boxes.
- **Family Members**: Add or remove registered family members.
- **Intruder Logs**: View photo evidence gallery of detected unauthorized people.
- **Settings**: Configure admin email, Gmail SMTP credentials, sensitivity threshold, and simulation mode.

#### Method 2: Standalone Desktop OpenCV Window
```bash
python main_security.py
```
- Press `Q` to exit.
- Press `E` to open the enrollment menu.
- Press `S` to manually capture a snapshot.

---

## 📧 Email Alert Setup (Gmail Guide)

By default, **Simulation Mode** is enabled so the system logs intruder alerts safely to console and web history without requiring email credentials.

To enable **Live Email Sending via Gmail**:
1. Go to your [Google Account Security Settings](https://myaccount.google.com/security).
2. Enable **2-Step Verification**.
3. Under *2-Step Verification*, search for **App Passwords**.
4. Create a new App Password named `Smart House Security` and copy the 16-character code.
5. In the Web Dashboard under **Security Settings** (or in `.env` file):
   - **Admin Email**: `your-personal-email@gmail.com`
   - **Sender Email**: `your-sender-email@gmail.com`
   - **SMTP App Password**: `xxxx xxxx xxxx xxxx`
   - **SMTP Server**: `smtp.gmail.com`
   - **SMTP Port**: `587`
   - Uncheck **Simulation Mode** and click **Save Configuration**.

---

## 📂 Project Structure

```
c:/cvip/
├── config.py              # Central configuration & parameters
├── face_engine.py         # AI Face detection & FaceNet embedding matching
├── emailer.py             # SMTP email dispatcher with image attachment & cooldown
├── enroll_faces.py        # CLI for registering family members
├── main_security.py       # Standalone real-time OpenCV desktop surveillance
├── app.py                 # Flask web dashboard server
├── requirements.txt       # Python package dependencies
├── README.md              # Project documentation
├── dataset/
│   ├── encodings.pkl      # Stored 512-d family face vectors
│   └── known_faces/       # Enrolled family sample photos
├── intruders/             # Captured intruder snapshot evidence
├── templates/             # HTML5 templates (Dashboard, Members, Logs, Settings)
└── static/                # CSS dark theme and JavaScript logic
```

---

## ⚙️ AI Configuration Parameters

| Parameter | Default | Description |
|---|---|---|
| `MATCH_THRESHOLD` | `0.70` | Cosine similarity threshold for face verification (`0.65` - `0.75` recommended) |
| `ALERT_COOLDOWN_SECONDS` | `30` | Seconds to wait between sending alert emails for unauthorized entries |
| `UNKNOWN_CONFIRMATION_FRAMES` | `3` | Consecutive frames an unknown face must be detected before triggering email |
| `SIMULATION_MODE` | `True` | Safe testing mode without live SMTP dispatch |
