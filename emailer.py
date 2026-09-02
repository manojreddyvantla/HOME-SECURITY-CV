"""
Email Notification Service for Smart House Security System
Handles intruder email dispatching, image attachments, and alert cooldowns.
"""
import smtplib
import ssl
import time
import logging
import threading
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.image import MIMEImage
from pathlib import Path
from datetime import datetime

import config

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

class SecurityEmailer:
    def __init__(self):
        self.last_alert_time = 0.0
        self._lock = threading.Lock()
        self._smtp_conn = None
        self._conn_lock = threading.Lock()
        self._last_conn_time = 0.0

    def can_send_alert(self) -> bool:
        """Check if cooldown period has passed since last alert."""
        current_time = time.time()
        with self._lock:
            if current_time - self.last_alert_time >= config.ALERT_COOLDOWN_SECONDS:
                return True
            return False

    def _get_or_create_smtp(self):
        """Get an active pre-warmed SMTP connection or establish an instant SSL session."""
        with self._conn_lock:
            # Check if existing connection is still healthy (under 4 minutes old)
            if self._smtp_conn is not None and (time.time() - self._last_conn_time < 240):
                try:
                    status = self._smtp_conn.noop()[0]
                    if status == 250:
                        return self._smtp_conn
                except Exception:
                    try:
                        self._smtp_conn.close()
                    except Exception:
                        pass
                    self._smtp_conn = None

            # Establish ultra-fast direct SSL connection on port 465
            context = ssl.create_default_context()
            try:
                server = smtplib.SMTP_SSL(config.SMTP_SERVER, 465, context=context, timeout=8)
                server.login(config.SENDER_EMAIL, config.SENDER_PASSWORD)
                self._smtp_conn = server
                self._last_conn_time = time.time()
                return self._smtp_conn
            except Exception as e:
                logger.debug("Fast SSL 465 connection fallback: %s", str(e))
                server = smtplib.SMTP(config.SMTP_SERVER, 587, timeout=10)
                server.starttls(context=context)
                server.login(config.SENDER_EMAIL, config.SENDER_PASSWORD)
                self._smtp_conn = server
                self._last_conn_time = time.time()
                return self._smtp_conn

    def send_intruder_alert(self, image_path: Path or str, timestamp: datetime = None) -> bool:
        """
        Trigger an intruder alert email asynchronously.
        Returns True if alert was dispatched (or simulated), False if in cooldown or failed.
        """
        if not self.can_send_alert():
            logger.info("Alert suppressed: cooldown active (%.1fs remaining)", 
                        config.ALERT_COOLDOWN_SECONDS - (time.time() - self.last_alert_time))
            return False

        if timestamp is None:
            timestamp = datetime.now()

        # Update last alert time immediately to prevent multiple parallel threads
        with self._lock:
            self.last_alert_time = time.time()

        # Normalize image paths
        if isinstance(image_path, (list, tuple)):
            target_arg = [Path(p) for p in image_path]
        else:
            target_arg = Path(image_path)

        # Dispatch email in background thread so video streaming never stutters or drops frames
        thread = threading.Thread(
            target=self._send_email_worker,
            args=(target_arg, timestamp),
            daemon=True
        )
        thread.start()
        return True

    def _send_email_worker(self, image_path: Path or List[Path], timestamp: datetime):
        """Worker thread to construct and send email with 3 gallery evidence photos."""
        time_str = timestamp.strftime("%Y-%m-%d %I:%M:%S %p")
        subject = f"🚨 [SECURITY ALERT] Unauthorized Person Detected at Home Entrance - {time_str}"

        # If simulation mode or credentials missing, log and simulate
        if config.SIMULATION_MODE or not config.SENDER_EMAIL or not config.SENDER_PASSWORD:
            logger.warning("=========================================================")
            logger.warning("🔔 [SIMULATION / TEST MODE] Intruder Alert Triggered!")
            logger.warning("Time: %s", time_str)
            logger.warning("Recipient: %s", config.ADMIN_EMAIL)
            logger.warning("Image: %s", image_path)
            logger.warning("Notice: Set SENDER_EMAIL and SENDER_PASSWORD in config or .env for real SMTP dispatch.")
            logger.warning("=========================================================")
            return

        try:
            # Only send the freshly captured live current intruder photos
            photo_paths = []
            if isinstance(image_path, list):
                photo_paths = [Path(p) for p in image_path if Path(p).exists()]
            elif isinstance(image_path, (Path, str)) and Path(image_path).exists():
                photo_paths.append(Path(image_path))

            msg = MIMEMultipart("related")
            msg["Subject"] = subject
            msg["From"] = f"Smart House Security <{config.SENDER_EMAIL}>"
            msg["To"] = config.ADMIN_EMAIL

            # Generate HTML Evidence Display
            gallery_html = ""
            for idx, p in enumerate(photo_paths, 1):
                gallery_html += f"""
                <div style="text-align: center; margin: 15px 0;">
                    <img src="cid:intruder_photo_{idx}" style="max-width: 100%; width: 500px; height: auto; border-radius: 8px; border: 2px solid #e53e3e; box-shadow: 0 4px 12px rgba(0,0,0,0.15);" alt="Evidence Snapshot {idx}" />
                </div>
                """

            # HTML Body
            html_content = f"""
            <html>
            <body style="font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #f4f6f9; padding: 20px; color: #333;">
                <div style="max-width: 600px; margin: 0 auto; background: #ffffff; border-radius: 10px; overflow: hidden; box-shadow: 0 4px 15px rgba(0,0,0,0.1); border-top: 6px solid #e53e3e;">
                    <div style="padding: 24px 30px; background-color: #fff5f5; border-bottom: 1px solid #fed7d7;">
                        <h2 style="color: #c53030; margin: 0; font-size: 22px;">🚨 INTRUDER ALERT: Unauthorized Entry Detected</h2>
                        <p style="margin: 6px 0 0 0; color: #742a2a; font-size: 14px;">Smart House Computer Vision Surveillance System</p>
                    </div>
                    
                    <div style="padding: 24px 30px;">
                        <p style="font-size: 16px; line-height: 1.5; color: #2d3748;">
                            An <strong>unauthorized person</strong> was detected at your house entrance. Evidence snapshot captured below:
                        </p>
                        
                        <table style="width: 100%; border-collapse: collapse; margin: 20px 0; font-size: 14px;">
                            <tr style="border-bottom: 1px solid #edf2f7;">
                                <td style="padding: 10px 0; font-weight: bold; color: #4a5568;">Incident:</td>
                                <td style="padding: 10px 0; color: #e53e3e; font-weight: bold;">Unauthorized Person Detected</td>
                            </tr>
                            <tr style="border-bottom: 1px solid #edf2f7;">
                                <td style="padding: 10px 0; font-weight: bold; color: #4a5568;">Detection Time:</td>
                                <td style="padding: 10px 0; color: #2d3748;">{time_str}</td>
                            </tr>
                        </table>

                        <div style="text-align: center; margin: 20px 0; background: #fafafa; padding: 15px; border-radius: 8px; border: 1px solid #edf2f7;">
                            <p style="font-weight: bold; margin-bottom: 10px; color: #2d3748; font-size: 15px;">📸 Captured Evidence Snapshot:</p>
                            {gallery_html}
                        </div>

                        <div style="background-color: #edf2f7; padding: 15px; border-radius: 6px; font-size: 13px; color: #4a5568;">
                            🛡️ <em>Family members are automatically recognized and will not trigger alerts. If this is a known person, you can enroll them via the Smart House Security Dashboard.</em>
                        </div>
                    </div>

                    <div style="background-color: #2d3748; padding: 15px 30px; text-align: center; color: #a0aec0; font-size: 12px;">
                        Smart House Security System &bull; Computer Vision AI Protection
                    </div>
                </div>
            </body>
            </html>
            """
            msg.attach(MIMEText(html_content, "html"))

            # Attach photo exactly ONCE to prevent duplicate images in mailbox
            for idx, p in enumerate(photo_paths, 1):
                try:
                    with open(p, "rb") as f:
                        img_data = f.read()
                        img_part = MIMEImage(img_data)
                        img_part.add_header("Content-ID", f"<intruder_photo_{idx}>")
                        img_part.add_header("Content-Disposition", "inline", filename=p.name)
                        msg.attach(img_part)
                except Exception as img_e:
                    logger.warning("Error attaching photo %s: %s", p, str(img_e))

            # Send via configured SMTP connection (5s fast timeout to prevent hangs on slow networks)
            t_start = time.time()
            context = ssl.create_default_context()
            sent_ok = False

            if config.SMTP_PORT == 465:
                try:
                    with smtplib.SMTP_SSL(config.SMTP_SERVER, 465, context=context, timeout=5) as server:
                        server.login(config.SENDER_EMAIL, config.SENDER_PASSWORD)
                        server.sendmail(config.SENDER_EMAIL, config.ADMIN_EMAIL, msg.as_string())
                        sent_ok = True
                except Exception as ssl_err:
                    logger.debug("Port 465 attempt failed (%s), trying fallback 587...", str(ssl_err))
                    with smtplib.SMTP(config.SMTP_SERVER, 587, timeout=5) as server:
                        server.starttls(context=context)
                        server.login(config.SENDER_EMAIL, config.SENDER_PASSWORD)
                        server.sendmail(config.SENDER_EMAIL, config.ADMIN_EMAIL, msg.as_string())
                        sent_ok = True
            else:
                try:
                    with smtplib.SMTP(config.SMTP_SERVER, config.SMTP_PORT, timeout=5) as server:
                        server.starttls(context=context)
                        server.login(config.SENDER_EMAIL, config.SENDER_PASSWORD)
                        server.sendmail(config.SENDER_EMAIL, config.ADMIN_EMAIL, msg.as_string())
                        sent_ok = True
                except Exception as tls_err:
                    logger.debug("Port %d attempt failed (%s), trying fallback 465 SSL...", config.SMTP_PORT, str(tls_err))
                    with smtplib.SMTP_SSL(config.SMTP_SERVER, 465, context=context, timeout=5) as server:
                        server.login(config.SENDER_EMAIL, config.SENDER_PASSWORD)
                        server.sendmail(config.SENDER_EMAIL, config.ADMIN_EMAIL, msg.as_string())
                        sent_ok = True

            if sent_ok:
                elapsed = time.time() - t_start
                logger.info("⚡ [INSTANT DISPATCH] Intruder alert email delivered to %s in %.2fs!",
                            config.ADMIN_EMAIL, elapsed)

        except (smtplib.SMTPException, ssl.SSLError, OSError, TimeoutError) as net_err:
            err_str = str(net_err)
            if "550" in err_str or "limit exceeded" in err_str.lower():
                logger.warning("⚠️ Gmail Daily Sending Limit Reached. Suppressing SMTP attempts temporarily. Logged locally in intruder evidence gallery.")
                with self._lock:
                    self.last_alert_time = time.time() + 300  # Cooldown 5 minutes
            else:
                logger.warning("⚠️ Email alert could not be sent (network/SMTP issue): %s", err_str)
        except Exception as e:
            logger.error("❌ Unexpected error in email worker: %s", str(e))


# Global Singleton Instance
emailer = SecurityEmailer()
