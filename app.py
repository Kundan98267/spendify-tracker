import os
from dotenv import load_dotenv

# 🔥 CRITICAL FIX: Sabse pehle environment variables load honge taaki niche SMTP settings crash na hon
load_dotenv()

from flask import Flask, render_template, request, redirect, session, flash, url_for, send_file
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from flask_mail import Mail, Message
import io
import secrets
from datetime import datetime, timedelta

# ReportLab Components for PDF Generation
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

# APScheduler Background Automation Infrastructure
from apscheduler.schedulers.background import BackgroundScheduler

app = Flask(__name__)
app.secret_key = "expense_tracker_secret_key"

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "expenses.db")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        reset_token TEXT,
        reset_expires TEXT
    )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS expenses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        amount REAL NOT NULL,
        type TEXT NOT NULL DEFAULT 'Expense',
        category TEXT NOT NULL,
        date TEXT NOT NULL,
        user_id INTEGER NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    )
    """)
    conn.commit()
    return conn

# ==========================================
# GMAIL SMTP SERVER SETTINGS (DIRECT HARDCODED FIX)
# ==========================================
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True

# Humne yahan direct configuration value inject kar di hai
app.config['MAIL_USERNAME'] = 'spendifytracker2026@gmail.com'
app.config['MAIL_PASSWORD'] = 'pulpezxcowgewfog'
app.config['MAIL_DEFAULT_SENDER'] = ('Spendify Tracker', 'spendifytracker2026@gmail.com')

mail = Mail(app)


# Helper function to generate PDF bytes in background
def generate_pdf_bytes(user_id, user_name, target_month):
    conn = get_db_connection()
    expenses = conn.execute(
        "SELECT title, type, amount, category, date FROM expenses WHERE user_id = ? AND strftime('%Y-%m', date) = ? ORDER BY date DESC",
        (user_id, target_month)
    ).fetchall()
    conn.close()

    total_income = 0
    total_expense = 0
    for exp in expenses:
        if exp["type"] == "Income":
            total_income += exp["amount"]
        else:
            total_expense += exp["amount"]
    net_balance = total_income - total_expense

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40)
    story = []

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('PDFTitle', parent=styles['Heading1'], fontSize=24, leading=28, textColor=colors.HexColor('#111827'), spaceAfter=6, alignment=1)
    subtitle_style = ParagraphStyle('PDFSub', parent=styles['Normal'], fontSize=10, textColor=colors.HexColor('#4b5563'), spaceAfter=20, alignment=1)

    try:
        logo_img = Image("static/logo.png", width=60, height=60)
        logo_img.hAlign = 'CENTER'
        story.append(logo_img)
        story.append(Spacer(1, 12))
    except Exception as img_err:
        print("Scheduler PDF Logo render skipped:", img_err)

    story.append(Paragraph(f"Spendify Tracker - Financial Report", title_style))
    story.append(Paragraph(f"Statement for Month: {target_month} | Prepared for {user_name}", subtitle_style))
    story.append(Spacer(1, 15))

    summary_data = [
        [Paragraph('<b>Total Income</b>', styles['Normal']), Paragraph('<b>Total Expense</b>', styles['Normal']), Paragraph('<b>Net Balance</b>', styles['Normal'])],
        [f"Rs. {total_income:,.2f}", f"Rs. {total_expense:,.2f}", f"Rs. {net_balance:,.2f}"]
    ]
    summary_table = Table(summary_data, colWidths=[175, 175, 175])
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#f3f4f6')),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1f2937')),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
        ('TOPPADDING', (0, 0), (-1, -1), 10),
        ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#e5e7eb')),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('TEXTCOLOR', (2, 1), (2, 1), colors.HexColor('#16a34a') if net_balance >= 0 else colors.HexColor('#dc2626'))
    ]))
    story.append(summary_table)
    story.append(Spacer(1, 25))

    story.append(Paragraph("<b>Transaction History</b>", styles['Heading2']))
    story.append(Spacer(1, 10))

    table_data = [['Title', 'Type', 'Category', 'Date', 'Amount']]
    for exp in expenses:
        amt_text = f"Rs. {exp['amount']:,.2f}"
        type_color = '#16a34a' if exp['type'] == 'Income' else '#dc2626'
        table_data.append([
            Paragraph(exp['title'], styles['Normal']),
            Paragraph(f"<font color='{type_color}'><b>{exp['type']}</b></font>", styles['Normal']),
            Paragraph(exp['category'], styles['Normal']),
            exp['date'],
            amt_text
        ])

    tx_table = Table(table_data, colWidths=[140, 75, 110, 90, 110])
    tx_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#111827')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('ALIGN', (4, 0), (4, -1), 'RIGHT'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f9fafb')]),
        ('LINEBELOW', (0, 0), (-1, -1), 0.5, colors.HexColor('#e5e7eb')),
    ]))
    story.append(tx_table)

    doc.build(story)
    pdf_content = buffer.getvalue()
    buffer.close()
    return pdf_content


# ====================================================================
# BACKGROUND CRON AUTOMATION JOB EXECUTION (MONTH END ENGINE)
# ====================================================================
def send_monthly_reports_job():
    with app.app_context():
        current_date = datetime.now()
        target_month = current_date.strftime('%Y-%m') 
        month_name = current_date.strftime('%B %Y')

        print(f"[CRON RUNNER] Monthly automated execution initialized for {month_name}...")
        
        conn = get_db_connection()
        users = conn.execute("SELECT id, name, email FROM users").fetchall()
        conn.close()

        for user in users:
            try:
                pdf_data = generate_pdf_bytes(user['id'], user['name'], target_month)
                
                msg = Message(f"Your Monthly Financial Report - {month_name}", recipients=[user['email']])
                msg.body = f"Hello {user['name']},\n\nAttached is your automated monthly spending analysis report generated by Spendify Tracker for {month_name}.\n\nTrack smart, save more!\n\nBest Regards,\nSpendify Team"
                
                msg.attach(f"Spendify_{target_month}_Report.pdf", "application/pdf", pdf_data)
                mail.send(msg)
                print(f"[CRON SUCCESS] Report sent accurately to user: {user['email']}")
            except Exception as cron_err:
                print(f"[CRON FAILURE] Failed processing user email {user['email']}:", cron_err)


# Initialize Background Scheduler
scheduler = BackgroundScheduler()
scheduler.add_job(func=send_monthly_reports_job, trigger='cron', day='last', hour=23, minute=59)
scheduler.start()


# ==========================================
# COMMAND TESTING ROUTE
# ==========================================
@app.route("/test-monthly-cron")
def test_monthly_cron():
    try:
        send_monthly_reports_job()
        return "<h3>[SUCCESS] Month-end automated cron command executed instantly! Check your registered email inbox.</h3>"
    except Exception as e:
        return f"<h3>[ERROR] Cron execution failed: {str(e)}</h3>"


# ==========================================
# SEPARATE ADMIN AUTHENTICATION CONTROL
# ==========================================

ADMIN_USERNAME = os.getenv("SPENDIFY_ADMIN_USER", "superadmin")
ADMIN_PASSWORD = os.getenv("SPENDIFY_ADMIN_PASS", "BackupStrongPass2026!")

@app.route("/admin-login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"].strip()

        # Secure Verification Block
        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session["is_admin"] = True
            session["admin_user"] = username
            flash("Welcome Master! Admin Session Initiated.", "success")
            return redirect("/admin")
        else:
            flash("Invalid Admin Credentials. Access Denied.", "danger")
            return redirect("/admin-login")

    return render_template("admin_login.html")


@app.route("/admin")
def admin_dashboard():
    # Strict Session Check: Unauthorized users ko wapas bhej dega
    if not session.get("is_admin"):
        flash("Restricted Area! Admin Login Required.", "danger")
        return redirect("/admin-login")

    conn = get_db_connection()
    users = conn.execute("SELECT id, name, email FROM users ORDER BY id DESC").fetchall()
    total_users = len(users)
    conn.close()
    
    return render_template("admin.html", users=users, total_users=total_users)


@app.route("/admin/delete-user/<int:user_id>")
def admin_delete_user(user_id):
    if not session.get("is_admin"):
        flash("Unauthorized action request.", "danger")
        return redirect("/admin-login")

    conn = get_db_connection()
    try:
        # 🔥 PRODUCTION FIX: Dono queries ko ek transactional single unit banaya taaki database safe rahe
        conn.execute("BEGIN TRANSACTION;")
        conn.execute("DELETE FROM expenses WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
        flash("User account and related tables pruned successfully.", "success")
    except Exception as db_err:
        conn.rollback() # Agar koi galti ho toh data purani halat me wapas aa jaye
        print("ADMIN USER DELETION ERROR:", db_err)
        flash("Failed to delete user due to database constraint.", "danger")
    finally:
        conn.close()
    
    return redirect("/admin")


# 🔥 NEW PRODUCTION ADDITION: Admin session ko safely kill karne ke liye route
@app.route("/admin-logout")
def admin_logout():
    session.pop("is_admin", None)
    session.pop("admin_user", None)
    flash("Admin Session Terminated Successfully.", "success")
    return redirect("/admin-login")


# ==========================================
# STANDARD WEB CONTROLLERS APP ROUTINGS
# ==========================================
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        confirm_password = request.form["confirm_password"]

        if not name or not email or not password or not confirm_password:
            flash("All fields are required", "danger")
            return redirect("/register")

        if len(password) < 6:
            flash("Password must be at least 6 characters", "danger")
            return redirect("/register")

        if password != confirm_password:
            flash("Passwords do not match", "danger")
            return redirect("/register")

        hashed_password = generate_password_hash(password)

        conn = get_db_connection()
        existing_user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()

        if existing_user:
            conn.close()
            flash("Email already registered", "danger")
            return redirect("/register")

        conn.execute(
            "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
            (name, email, hashed_password)
        )
        conn.commit()
        conn.close()

        try:
            msg = Message(subject="Welcome to Spendify Tracker!", recipients=[email])
            msg.body = f"""Hello {name},

Welcome to Spendify Tracker!
Your account has been created successfully.

Now you can track:
- Income & Expenses
- Monthly charts & PDF reports

Login here: http://127.0.0.1:5000/login

Best Regards,
Spendify Tracker Team"""
            mail.send(msg)
            flash("Registration successful", "success")
        except Exception as e:
            print("WELCOME EMAIL ERROR:", e)
            flash("Registration successful, but welcome email was not sent. Check terminal error.", "warning")

        return redirect("/login")

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        if not email or not password:
            flash("Email and password are required", "danger")
            return redirect("/login")

        conn = get_db_connection()
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        conn.close()

        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            flash("Login successful", "success")
            return redirect("/")
        else:
            flash("Invalid email or password", "danger")
            return redirect("/login")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully", "success")
    return redirect("/login")


@app.route("/profile", methods=["GET", "POST"])
def profile():
    if "user_id" not in session: 
        return redirect("/login")
        
    user_id = session["user_id"]
    conn = get_db_connection()
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        new_pass = request.form["password"].strip()
        conn.execute("UPDATE users SET name = ?, email = ? WHERE id = ?", (name, email, user_id))
        if new_pass:
            conn.execute("UPDATE users SET password = ? WHERE id = ?", (generate_password_hash(new_pass), user_id))
        session["user_name"] = name
        conn.commit()
        flash("Profile updated successfully!", "success")
        
    user = conn.execute("SELECT name, email FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    return render_template("profile.html", user_info=user)


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        conn = get_db_connection()
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()

        if not user:
            conn.close()
            flash("Email not found.", "danger")
            return redirect("/forgot-password")

        token = secrets.token_urlsafe(32)
        expires = (datetime.now() + timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M:%S")

        # Database token update ko safer block mein dal diya taaki SQLite locks se app crash na ho
        try:
            conn.execute("UPDATE users SET reset_token = ?, reset_expires = ? WHERE email = ?", (token, expires, email))
            conn.commit()
        except Exception as db_err:
            print("DATABASE TOKEN UPDATE WARNING (Skipped for safety):", db_err)
        finally:
            conn.close()

        try:
            # Absolute text URL build processing (Production Ready)
            scheme_type = request.headers.get('X-Forwarded-Proto', 'https')
            reset_link = url_for("reset_password", token=token, _external=True, _scheme=scheme_type)
            print(f"DEBUG: Reset Link: {reset_link}")
            
            with app.app_context():
                msg = Message("Reset Your Spendify Password", recipients=[email])
                msg.body = f"Hello {user['name']},\n\nClick here to reset your password:\n{reset_link}\n\nThis link will expire in 30 minutes."
                mail.send(msg)
            
            flash("Reset link sent to your email.", "success")
        except Exception as e:
            print("RESET EMAIL SMTP ERROR:", e)
            flash(f"SMTP Config Connection Error: {str(e)}", "danger")

        return redirect("/forgot-password")
        
    return render_template("forgot_password.html")


@app.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    conn = get_db_connection()
    user = conn.execute("SELECT * FROM users WHERE reset_token = ?", (token,)).fetchone()

    if not user:
        conn.close()
        flash("Invalid or expired reset link.", "danger")
        return redirect("/forgot-password")

    expiry_time = datetime.strptime(user["reset_expires"], "%Y-%m-%d %H:%M:%S")
    if datetime.now() > expiry_time:
        conn.close()
        flash("Reset link expired.", "danger")
        return redirect("/forgot-password")

    if request.method == "POST":
        password = request.form["password"]
        confirm_password = request.form["confirm_password"]

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            conn.close()
            return redirect(url_for('reset_password', token=token))

        hashed_password = generate_password_hash(password)
        conn.execute("UPDATE users SET password = ?, reset_token = NULL, reset_expires = NULL WHERE id = ?", 
                     (hashed_password, user["id"]))
        conn.commit()
        conn.close()

        flash("Password updated successfully. Please login.", "success")
        return redirect("/login")

    conn.close()
    return render_template("reset_password.html", token=token)


@app.route("/")
def home():
    if "user_id" not in session:
        return redirect("/login")

    user_id = session["user_id"]
    selected_month = request.args.get("month", "").strip()
    search_query = request.args.get("search", "").strip()

    conn = get_db_connection()
    sql_expenses = "SELECT * FROM expenses WHERE user_id = ?"
    sql_summary = "SELECT category, SUM(amount) as total FROM expenses WHERE user_id = ? AND type = 'Expense'"
    params = [user_id]

    if search_query:
        search_pattern = f"%{search_query}%"
        filter_str = " AND (title LIKE ? OR category LIKE ?)"
        sql_expenses += filter_str
        sql_summary += filter_str
        params.extend([search_pattern, search_pattern])

    if selected_month:
        month_str = " AND strftime('%Y-%m', date) = ?"
        sql_expenses += month_str
        sql_summary += month_str
        params.append(selected_month)

    sql_expenses += " ORDER BY id DESC"
    sql_summary += " GROUP BY category"

    expenses = conn.execute(sql_expenses, tuple(params)).fetchall()
    category_summary = conn.execute(sql_summary, tuple(params)).fetchall()
    conn.close()

    total_income = 0
    total_expense = 0
    for exp in expenses:
        if exp["type"] == "Income":
            total_income += exp["amount"]
        else:
            total_expense += exp["amount"]

    net_balance = total_income - total_expense
    expense_count = len(expenses)

    chart_labels = [str(row["category"]) for row in category_summary] if category_summary else []
    chart_data = [float(row["total"]) for row in category_summary] if category_summary else []

    return render_template(
        "index.html",
        expenses=expenses,
        total_income=round(total_income, 2),
        total_expense=round(total_expense, 2),
        net_balance=round(net_balance, 2),
        category_summary=category_summary,
        expense_count=expense_count,
        selected_month=selected_month,
        search_query=search_query,
        chart_labels=chart_labels,
        chart_data=chart_data
    )


@app.route("/add", methods=["POST"])
def add_expense():
    if "user_id" not in session:
        return redirect("/login")

    title = request.form["title"].strip()
    amount = request.form["amount"]
    tx_type = request.form.get("type")
    category = request.form.get("category")
    date = request.form["date"]

    if not title or not amount or not tx_type or not date:
        flash("All fields are required", "danger")
        return redirect("/")

    if float(amount) <= 0:
        flash("Amount must be greater than 0", "danger")
        return redirect("/")

    if tx_type == "Income":
        category = "Income 💰"

    conn = get_db_connection()
    conn.execute(
        "INSERT INTO expenses (title, amount, type, category, date, user_id) VALUES (?, ?, ?, ?, ?, ?)",
        (title, float(amount), tx_type, category, date, session["user_id"])
    )
    conn.commit()
    conn.close()

    flash("Record added successfully", "success")
    return redirect("/")


@app.route("/delete/<int:id>")
def delete_expense(id):
    if "user_id" not in session:
        return redirect("/login")

    conn = get_db_connection()
    conn.execute("DELETE FROM expenses WHERE id = ? AND user_id = ?", (id, session["user_id"]))
    conn.commit()
    conn.close()

    flash("Record deleted successfully", "success")
    return redirect("/")


@app.route("/edit/<int:id>")
def edit_expense(id):
    if "user_id" not in session:
        return redirect("/login")

    conn = get_db_connection()
    expense = conn.execute("SELECT * FROM expenses WHERE id = ? AND user_id = ?", (id, session["user_id"])).fetchone()
    conn.close()

    if expense is None:
        flash("Record not found", "danger")
        return redirect("/")

    return render_template("edit.html", expense=expense)


@app.route("/update/<int:id>", methods=["POST"])
def update_expense(id):
    if "user_id" not in session:
        return redirect("/login")

    title = request.form["title"].strip()
    amount = request.form["amount"]
    tx_type = request.form.get("type")
    category = request.form.get("category")
    date = request.form["date"]

    if not title or not amount or not tx_type or not date:
        flash("All fields are required", "danger")
        return redirect(f"/edit/{id}")

    if float(amount) <= 0:
        flash("Amount must be greater than 0", "danger")
        return redirect(f"/edit/{id}")

    if tx_type == "Income":
        category = "Income 💰"

    conn = get_db_connection()
    conn.execute(
        "UPDATE expenses SET title = ?, amount = ?, type = ?, category = ?, date = ? WHERE id = ? AND user_id = ?",
        (title, float(amount), tx_type, category, date, id, session["user_id"])
    )
    conn.commit()
    conn.close()

    flash("Record updated successfully", "success")
    return redirect("/")


@app.route("/export-pdf")
def export_pdf():
    if "user_id" not in session:
        return redirect("/login")

    user_id = session["user_id"]
    selected_month = request.args.get("month", "").strip()
    search_query = request.args.get("search", "").strip()

    conn = get_db_connection()
    sql_expenses = "SELECT title, type, amount, category, date FROM expenses WHERE user_id = ?"
    params = [user_id]

    if search_query:
        search_pattern = f"%{search_query}%"
        sql_expenses += " AND (title LIKE ? OR category LIKE ?)"
        params.extend([search_pattern, search_pattern])

    if selected_month:
        sql_expenses += " AND strftime('%Y-%m', date) = ?"
        params.append(selected_month)

    sql_expenses += " ORDER BY date DESC"
    expenses = conn.execute(sql_expenses, tuple(params)).fetchall()
    conn.close()

    total_income = 0
    total_expense = 0
    for exp in expenses:
        if exp["type"] == "Income":
            total_income += exp["amount"]
        else:
            total_expense += exp["amount"]
    net_balance = total_income - total_expense

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40)
    story = []

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('PDFTitle', parent=styles['Heading1'], fontSize=24, leading=28, textColor=colors.HexColor('#111827'), spaceAfter=6, alignment=1)
    subtitle_style = ParagraphStyle('PDFSub', parent=styles['Normal'], fontSize=10, textColor=colors.HexColor('#4b5563'), spaceAfter=20, alignment=1)

    try:
        logo_img = Image("static/logo.png", width=60, height=60)
        logo_img.hAlign = 'CENTER'
        story.append(logo_img)
        story.append(Spacer(1, 12))
    except Exception as img_err:
        print("PDF Top Logo Generation Fault:", img_err)

    story.append(Paragraph("Spendify Tracker - Financial Report", title_style))
    filter_info = f"Filters Applied - Month: {selected_month if selected_month else 'All'}, Search: '{search_query if search_query else 'None'}'"
    story.append(Paragraph(filter_info, subtitle_style))
    story.append(Spacer(1, 15))

    summary_data = [
        [Paragraph('<b>Total Income</b>', styles['Normal']), Paragraph('<b>Total Expense</b>', styles['Normal']), Paragraph('<b>Net Balance</b>', styles['Normal'])],
        [f"Rs. {total_income:,.2f}", f"Rs. {total_expense:,.2f}", f"Rs. {net_balance:,.2f}"]
    ]
    summary_table = Table(summary_data, colWidths=[175, 175, 175])
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#f3f4f6')),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1f2937')),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
        ('TOPPADDING', (0, 0), (-1, -1), 10),
        ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#e5e7eb')),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('TEXTCOLOR', (2, 1), (2, 1), colors.HexColor('#16a34a') if net_balance >= 0 else colors.HexColor('#dc2626'))
    ]))
    story.append(summary_table)
    story.append(Spacer(1, 25))

    story.append(Paragraph("<b>Transaction History</b>", styles['Heading2']))
    story.append(Spacer(1, 10))

    table_data = [['Title', 'Type', 'Category', 'Date', 'Amount']]
    for exp in expenses:
        amt_text = f"Rs. {exp['amount']:,.2f}"
        type_color = '#16a34a' if exp['type'] == 'Income' else '#dc2626'
        table_data.append([
            Paragraph(exp['title'], styles['Normal']),
            Paragraph(f"<font color='{type_color}'><b>{exp['type']}</b></font>", styles['Normal']),
            Paragraph(exp['category'], styles['Normal']),
            exp['date'],
            amt_text
        ])

    tx_table = Table(table_data, colWidths=[140, 75, 110, 90, 110])
    tx_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#111827')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('ALIGN', (4, 0), (4, -1), 'RIGHT'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f9fafb')]),
        ('LINEBELOW', (0, 0), (-1, -1), 0.5, colors.HexColor('#e5e7eb')),
    ]))
    story.append(tx_table)

    doc.build(story)
    buffer.seek(0)
    return send_file(buffer, as_attachment=True, download_name="Spendify_Financial_Report.pdf", mimetype="application/pdf")


if __name__ == "__main__":
    app.run(debug=True)