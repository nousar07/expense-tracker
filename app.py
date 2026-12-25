import os
import random
import smtplib
from datetime import datetime, timedelta
from email.mime.text import MIMEText

from flask import Flask, render_template, request, jsonify, redirect, url_for, send_from_directory
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash

from models import db, User, Category, Transaction

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-secret-key-in-production")
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///database.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db.init_app(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login_page"

# Temporary OTP store (email -> {otp, expires_at, verified})
otp_store = {}


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def init_db():
    with app.app_context():
        db.create_all()
        # Seed default categories if empty
        if Category.query.count() == 0:
            default_categories = [
                ("Salary", "income"),
                ("Freelance", "income"),
                ("Other Income", "income"),
                ("Food", "expense"),
                ("Travel", "expense"),
                ("Shopping", "expense"),
                ("Bills", "expense"),
                ("Health", "expense"),
                ("Education", "expense"),
                ("Other Expense", "expense"),
            ]
            for name, c_type in default_categories:
                db.session.add(Category(name=name, type=c_type))
            db.session.commit()


def send_otp_email(to_email, otp):
    sender_email = os.environ.get("MAIL_USERNAME")
    sender_password = os.environ.get("MAIL_PASSWORD")

    if not sender_email or not sender_password:
        raise Exception("Server par MAIL_USERNAME aur MAIL_PASSWORD set nahi hain.")

    body = f"""Hello,

Aapka Expense Tracker password reset OTP hai: {otp}

Yeh OTP 10 minute ke liye valid hai. Agar aapne yeh request nahi ki thi, toh is email ko ignore karein.
"""
    msg = MIMEText(body)
    msg["Subject"] = "Password Reset OTP - Expense Tracker"
    msg["From"] = sender_email
    msg["To"] = to_email

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(sender_email, sender_password)
        server.sendmail(sender_email, to_email, msg.as_string())


# ---------------- PWA Routes ----------------
@app.route("/manifest.json")
def manifest():
    return send_from_directory("static", "manifest.json")


@app.route("/sw.js")
def service_worker():
    return send_from_directory("static", "sw.js", mimetype="application/javascript")


# ---------------- Page Routes ----------------
@app.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login_page"))


@app.route("/login")
def login_page():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    return render_template("login.html")


@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html", user=current_user)


# ---------------- Auth API ----------------
@app.route("/api/register", methods=["POST"])
def register():
    data = request.get_json() or {}
    name = data.get("name", "").strip()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not name or not email or len(password) < 6:
        return jsonify({"error": "Valid name, email aur kam se kam 6-character password daalein."}), 400

    if User.query.filter_by(email=email).first():
        return jsonify({"error": "Yeh email pehle se registered hai."}), 409

    user = User(name=name, email=email, password=generate_password_hash(password))
    db.session.add(user)
    db.session.commit()
    login_user(user)
    return jsonify({"message": "Account ban gaya!", "redirect": url_for("dashboard")}), 201


@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json() or {}
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    user = User.query.filter_by(email=email).first()
    if not user or not check_password_hash(user.password, password):
        return jsonify({"error": "Galat email ya password."}), 401

    login_user(user)
    return jsonify({"message": "Login successful!", "redirect": url_for("dashboard")}), 200


@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login_page"))


# ---------------- Forgot Password / OTP API ----------------
@app.route("/api/forgot-password", methods=["POST"])
def forgot_password():
    data = request.get_json() or {}
    email = data.get("email", "").strip().lower()

    user = User.query.filter_by(email=email).first()
    if not user:
        return jsonify({"error": "Yeh email registered nahi hai."}), 404

    otp = str(random.randint(100000, 999999))
    otp_store[email] = {
        "otp": otp,
        "expires_at": datetime.utcnow() + timedelta(minutes=10),
        "verified": False,
    }

    try:
        send_otp_email(email, otp)
        return jsonify({"message": "OTP aapke email par bhej diya gaya hai!"}), 200
    except Exception as e:
        return jsonify({"error": f"Email bhejne mein error: {str(e)}"}), 500


@app.route("/api/verify-otp", methods=["POST"])
def verify_otp():
    data = request.get_json() or {}
    email = data.get("email", "").strip().lower()
    otp = data.get("otp", "").strip()

    record = otp_store.get(email)
    if not record:
        return jsonify({"error": "Pehle OTP request karein."}), 400
    if datetime.utcnow() > record["expires_at"]:
        otp_store.pop(email, None)
        return jsonify({"error": "OTP expire ho gaya hai. Dobara bhejein."}), 400
    if record["otp"] != otp:
        return jsonify({"error": "Galat OTP hai. Dobara check karein."}), 400

    record["verified"] = True
    return jsonify({"message": "OTP verified! Ab naya password set karein."}), 200


@app.route("/api/reset-password", methods=["POST"])
def reset_password():
    data = request.get_json() or {}
    email = data.get("email", "").strip().lower()
    new_password = data.get("new_password", "")
    confirm_password = data.get("confirm_password", "")

    record = otp_store.get(email)
    if not record or not record.get("verified"):
        return jsonify({"error": "Pehle OTP verify karein."}), 400
    if len(new_password) < 6:
        return jsonify({"error": "Password kam se kam 6 characters ka hona chahiye."}), 400
    if new_password != confirm_password:
        return jsonify({"error": "Dono passwords match nahi kar rahe."}), 400

    user = User.query.filter_by(email=email).first()
    if not user:
        return jsonify({"error": "User nahi mila."}), 404

    user.password = generate_password_hash(new_password)
    db.session.commit()
    otp_store.pop(email, None)
    return jsonify({"message": "Password reset ho gaya! Ab login karein."}), 200


# ---------------- Expense Tracker API ----------------
@app.route("/api/categories", methods=["GET"])
@login_required
def get_categories():
    cats = Category.query.order_by(Category.type, Category.name).all()
    return jsonify([{"id": c.id, "name": c.name, "type": c.type} for c in cats])


@app.route("/api/transactions", methods=["GET"])
@login_required
def get_transactions():
    txs = (
        Transaction.query.filter_by(user_id=current_user.id)
        .order_by(Transaction.date.desc(), Transaction.id.desc())
        .all()
    )
    total_income = sum(t.amount for t in txs if t.type == "income")
    total_expense = sum(t.amount for t in txs if t.type == "expense")
    balance = total_income - total_expense

    return jsonify({
        "summary": {
            "income": round(total_income, 2),
            "expense": round(total_expense, 2),
            "balance": round(balance, 2),
        },
        "transactions": [
            {
                "id": t.id,
                "type": t.type,
                "category": t.category.name if t.category else "General",
                "amount": t.amount,
                "note": t.note,
                "date": t.date.strftime("%Y-%m-%d"),
            }
            for t in txs
        ],
    })


@app.route("/api/transactions", methods=["POST"])
@login_required
def add_transaction():
    data = request.get_json() or {}
    t_type = data.get("type", "expense")
    category_id = data.get("category_id")
    note = data.get("note", "").strip()
    date_str = data.get("date", "")

    try:
        amount = float(data.get("amount", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid amount."}), 400

    if amount <= 0 or t_type not in ("income", "expense") or not category_id:
        return jsonify({"error": "Valid type, category aur amount daalein."}), 400

    tx_date = datetime.strptime(date_str, "%Y-%m-%d").date() if date_str else datetime.utcnow().date()

    tx = Transaction(
        user_id=current_user.id,
        category_id=int(category_id),
        type=t_type,
        amount=amount,
        note=note,
        date=tx_date,
    )
    db.session.add(tx)
    db.session.commit()
    return jsonify({"message": "Transaction saved!"}), 201


@app.route("/api/transactions/<int:tx_id>", methods=["DELETE"])
@login_required
def delete_transaction(tx_id):
    tx = Transaction.query.filter_by(id=tx_id, user_id=current_user.id).first()
    if not tx:
        return jsonify({"error": "Transaction nahi mila."}), 404

    db.session.delete(tx)
    db.session.commit()
    return jsonify({"message": "Deleted!"}), 200


# Gunicorn ke liye hamesha database initialize karega
init_db()

if __name__ == "__main__":
    app.run(debug=True)
