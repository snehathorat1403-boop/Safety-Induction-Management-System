import os
import csv
import io
from datetime import date, datetime, timedelta
from functools import wraps

import requests
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash
from apscheduler.schedulers.background import BackgroundScheduler
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "change-this-secret-before-use")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///safety_induction.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)


class Employee(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    company = db.Column(db.String(150), nullable=False)
    department = db.Column(db.String(120), nullable=False)
    designation = db.Column(db.String(120), nullable=False)
    induction_date = db.Column(db.Date, nullable=False)
    conducted_by = db.Column(db.String(150), nullable=False)
    emergency_contact_number = db.Column(db.String(30), nullable=False)
    emergency_contact_name = db.Column(db.String(150), nullable=False)
    relation = db.Column(db.String(80), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def next_refresher_date(self):
        # Calendar-safe six-month calculation (e.g. 31 Aug -> 28/29 Feb)
        month = self.induction_date.month - 1 + 6
        year = self.induction_date.year + month // 12
        month = month % 12 + 1
        import calendar
        day = min(self.induction_date.day, calendar.monthrange(year, month)[1])
        return date(year, month, day)

    @property
    def status(self):
        due = self.next_refresher_date
        today = date.today()
        if due < today:
            return "Overdue"
        if due <= today + timedelta(days=30):
            return "Upcoming"
        return "On Track"


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper


def send_email(subject, body):
    import smtplib
    from email.message import EmailMessage

    host = os.getenv("SMTP_HOST")
    port = int(os.getenv("SMTP_PORT", "587"))
    user = os.getenv("SMTP_USERNAME")
    password = os.getenv("SMTP_PASSWORD")
    recipient = os.getenv("ADMIN_EMAIL")
    if not all([host, user, password, recipient]):
        app.logger.warning("Email reminder skipped: SMTP settings are incomplete.")
        return False

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = user
    message["To"] = recipient
    message.set_content(body)
    with smtplib.SMTP(host, port, timeout=20) as server:
        server.starttls()
        server.login(user, password)
        server.send_message(message)
    return True


def send_whatsapp(message_text):
    token = os.getenv("WHATSAPP_ACCESS_TOKEN")
    phone_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID")
    recipient = os.getenv("ADMIN_WHATSAPP_NUMBER")
    template = os.getenv("WHATSAPP_TEMPLATE_NAME")
    language = os.getenv("WHATSAPP_TEMPLATE_LANGUAGE", "en")
    if not all([token, phone_id, recipient, template]):
        app.logger.warning("WhatsApp reminder skipped: WhatsApp API settings are incomplete.")
        return False

    # WhatsApp Business Platform requires an approved template for business-initiated messages.
    url = f"https://graph.facebook.com/v20.0/{phone_id}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "to": recipient,
        "type": "template",
        "template": {
            "name": template,
            "language": {"code": language},
            "components": [{
                "type": "body",
                "parameters": [{"type": "text", "text": message_text[:1024]}]
            }]
        }
    }
    response = requests.post(
        url, json=payload,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        timeout=20
    )
    response.raise_for_status()
    return True


def run_daily_reminders():
    with app.app_context():
        today = date.today()
        # Send once on the due date. A production deployment should also persist
        # reminder history to prevent duplicates after restarts.
        due_employees = Employee.query.all()
        for employee in due_employees:
            if employee.next_refresher_date == today and employee.status != "Completed":
                body = (
                    "Refresher Site Safety Induction is due today. "
                    f"Employee: {employee.name}; Company: {employee.company}; "
                    f"Department: {employee.department}; Designation: {employee.designation}; "
                    f"Last induction: {employee.induction_date.strftime('%d-%m-%Y')}."
                )
                try:
                    send_email("Safety Refresher Induction Due", body)
                except Exception:
                    app.logger.exception("Email reminder failed")
                try:
                    send_whatsapp(body)
                except Exception:
                    app.logger.exception("WhatsApp reminder failed")


@app.route("/")
def home():
    if not session.get("admin_logged_in"):
        return redirect(url_for("login"))
    return redirect(url_for("dashboard"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = os.getenv("ADMIN_USERNAME", "admin")
        password_hash = os.getenv("ADMIN_PASSWORD_HASH", "")
        supplied_password = request.form.get("password", "")
        if request.form.get("username") == username and password_hash and check_password_hash(password_hash, supplied_password):
            session["admin_logged_in"] = True
            return redirect(url_for("dashboard"))
        flash("Invalid username or password.", "danger")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    employees = Employee.query.order_by(Employee.induction_date.desc()).all()
    counts = {"total": len(employees), "completed": 0, "upcoming": 0, "overdue": 0, "on_track": 0}
    for employee in employees:
        status = employee.status.lower().replace(" ", "_")
        counts[status] = counts.get(status, 0) + 1
    return render_template("dashboard.html", employees=employees, counts=counts, today=date.today())


@app.route("/employees/new", methods=["GET", "POST"])
@login_required
def new_employee():
    if request.method == "POST":
        try:
            employee = Employee(
                name=request.form["name"].strip(),
                company=request.form["company"].strip(),
                department=request.form["department"].strip(),
                designation=request.form["designation"].strip(),
                induction_date=datetime.strptime(request.form["induction_date"], "%Y-%m-%d").date(),
                conducted_by=request.form["conducted_by"].strip(),
                emergency_contact_number=request.form["emergency_contact_number"].strip(),
                emergency_contact_name=request.form["emergency_contact_name"].strip(),
                relation=request.form["relation"].strip(),
            )
            db.session.add(employee)
            db.session.commit()
            flash("Induction record saved successfully.", "success")
            return redirect(url_for("dashboard"))
        except (KeyError, ValueError):
            flash("Please complete all fields with valid information.", "danger")
    return render_template("employee_form.html")


@app.route("/employees/<int:employee_id>/complete-refresher", methods=["POST"])
@login_required
def complete_refresher(employee_id):
    employee = Employee.query.get_or_404(employee_id)
    # A completed refresher becomes the latest induction date and starts a new six-month cycle.
    employee.induction_date = date.today()
    db.session.commit()
    flash(f"Refresher completed for {employee.name}. The next six-month cycle has started.", "success")
    return redirect(url_for("dashboard"))


@app.route("/export")
@login_required
def export_excel():
    employees = Employee.query.order_by(Employee.induction_date.desc()).all()
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Safety Inductions"
    headers = [
        "Name", "Company", "Department", "Designation", "Date of Induction",
        "Induction Conducted By", "Emergency Contact Number",
        "Emergency Contact Person", "Relation", "Next Refresher Date", "Status"
    ]
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E78")
    for e in employees:
        sheet.append([
            e.name, e.company, e.department, e.designation, e.induction_date.strftime("%d-%m-%Y"),
            e.conducted_by, e.emergency_contact_number, e.emergency_contact_name,
            e.relation, e.next_refresher_date.strftime("%d-%m-%Y"), e.status
        ])
    for column in sheet.columns:
        max_length = max(len(str(cell.value or "")) for cell in column)
        sheet.column_dimensions[column[0].column_letter].width = min(max_length + 3, 35)
    output = io.BytesIO()
    workbook.save(output)
    output.seek(0)
    return send_file(output, as_attachment=True, download_name="safety_induction_records.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


with app.app_context():
    db.create_all()

scheduler = BackgroundScheduler(daemon=True)
scheduler.add_job(run_daily_reminders, "cron", hour=9, minute=0, id="daily_safety_reminders", replace_existing=True)
scheduler.start()

if __name__ == "__main__":
    # Use the host computer's LAN IP to access from other computers on the same network.
    app.run(host="0.0.0.0", port=5000, debug=False)
