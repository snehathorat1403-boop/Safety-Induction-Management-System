# Safety Induction Management System — Starter v1

A local-network Flask web application for one Admin. It stores employee induction details in SQLite, calculates the next six-month refresher date, shows upcoming/overdue records, and exports an Excel workbook.

## 1. Requirements
- Windows 10/11 company computer (or another computer with Python 3.10+)
- Python 3.10 or newer
- Internet access on the host computer for email/WhatsApp reminders
- Host computer must remain powered on and the application must remain running for scheduled reminders
- For other computers on the company LAN, IT must allow inbound TCP port 5000 on the host firewall

## 2. Install and run (Windows)
1. Extract this ZIP to a folder such as `C:\SafetyInduction`.
2. Open Command Prompt in that folder.
3. Create a virtual environment:
   `py -m venv venv`
4. Activate it:
   `venv\Scripts\activate`
5. Install packages:
   `pip install -r requirements.txt`
6. Copy `.env.example` to `.env`.
7. Generate an admin password hash:
   `python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('ChooseYourOwnStrongPassword'))"`
   Copy the printed hash into `ADMIN_PASSWORD_HASH` in `.env`. Change the example password to your own before running.
8. Set a long random `SECRET_KEY` in `.env`.
9. Start:
   `python app.py`
10. On the host computer, open `http://127.0.0.1:5000`.
11. From another computer on the same LAN, open `http://HOST-COMPUTER-IP:5000` (ask company IT for the host IP and firewall approval).

## 3. Reminder configuration
### Email
For Microsoft 365 or Google Workspace, ask company IT for the approved SMTP host, port, sender account, and authentication method. Do not use a personal email account without company approval. Gmail may require an App Password if the account is eligible and 2-Step Verification is enabled.

### WhatsApp
Use the official Meta WhatsApp Business Platform Cloud API. Configure:
- `WHATSAPP_ACCESS_TOKEN`
- `WHATSAPP_PHONE_NUMBER_ID`
- `ADMIN_WHATSAPP_NUMBER` in international digits, e.g. 91XXXXXXXXXX
- An approved message template name and language

The code sends the reminder text as a parameter to the first body placeholder in the approved template. Create an approved template with one body text placeholder. Meta approval and applicable charges may apply. Never paste API tokens into chat or share them publicly.

## 4. Important behavior / limitations of this starter
- Reminders are scheduled for 9:00 AM on the due date, based on the host computer's local time.
- This starter sends reminders to the configured Admin email and Admin WhatsApp number, not to the employee or emergency contact.
- The host computer and Flask process must be running at the reminder time.
- This starter does not yet keep a reminder delivery log or retry failed messages. Add these before production use.
- Only one admin login is configured through environment settings.
- SQLite is suitable for a small single-admin system. Keep regular backups of `instance/safety_induction.db`.
- Before real company use, ask IT/security to review access control, backups, privacy, firewall rules, HTTPS, and retention requirements.

## 5. Next development steps
1. Confirm the company computer OS and approved email provider.
2. Test the form and Excel export with dummy data.
3. Configure email reminders and test delivery.
4. Configure the approved WhatsApp template and test delivery.
5. Add reminder history, retry handling, edit/search filters, and database backup automation before production.
