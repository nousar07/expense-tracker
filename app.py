from flask import Flask, render_template, request, redirect, url_for, jsonify, flash, send_from_directory
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import text
from datetime import datetime, date, timedelta
from models import db, User, Category, Transaction

app = Flask(__name__)
app.config['SECRET_KEY'] = 'change-this-secret-key-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)

login_manager = LoginManager()
login_manager.login_view = 'login'
login_manager.init_app(app)

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

def init_db():
    with app.app_context():
        db.create_all()
        # Purani database mein missing columns automatically add karega
        with db.engine.begin() as conn:
            cols = [row[1] for row in conn.execute(text("PRAGMA table_info(users)")).fetchall()]
            if 'budget_limit' not in cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN budget_limit FLOAT DEFAULT 0.0"))
            if 'budget_period' not in cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN budget_period VARCHAR(20) DEFAULT 'monthly'"))
            if 'budget_start' not in cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN budget_start DATE"))
            if 'budget_end' not in cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN budget_end DATE"))

        if Category.query.count() == 0:
            defaults = [
                ('Food', 'expense'),
                ('Travel', 'expense'),
                ('Bills', 'expense'),
                ('Shopping', 'expense'),
                ('Entertainment', 'expense'),
                ('Other Expense', 'expense'),
                ('Salary', 'income'),
                ('Freelance', 'income'),
                ('Tutoring', 'income'),
                ('Other Income', 'income'),
            ]
            for name, c_type in defaults:
                db.session.add(Category(name=name, type=c_type))
            db.session.commit()

def get_budget_date_range(user):
    today = date.today()
    period = user.budget_period or 'monthly'
    if period == 'daily':
        return today, today
    elif period == 'weekly':
        start = today - timedelta(days=today.weekday())  # Monday
        end = start + timedelta(days=6)
        return start, end
    elif period == 'custom' and user.budget_start and user.budget_end:
        return user.budget_start, user.budget_end
    else:  # monthly
        start = today.replace(day=1)
        if today.month == 12:
            end = today.replace(year=today.year + 1, month=1, day=1) - timedelta(days=1)
        else:
            end = today.replace(month=today.month + 1, day=1) - timedelta(days=1)
        return start, end

# --- PWA Service Worker Route ---
@app.route('/sw.js')
def service_worker():
    return send_from_directory('static', 'sw.js', mimetype='application/javascript')

# --- Page Routes ---
@app.route('/')
@login_required
def dashboard():
    categories = Category.query.all()
    return render_template('dashboard.html', user=current_user, categories=categories)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        action = request.form.get('action')
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')

        if action == 'register':
            name = request.form.get('name', '').strip()
            if User.query.filter_by(email=email).first():
                flash('Email already registered.', 'error')
                return redirect(url_for('login'))
            user = User(name=name, email=email, password_hash=generate_password_hash(password))
            db.session.add(user)
            db.session.commit()
            login_user(user)
            return redirect(url_for('dashboard'))

        if action == 'forgot_password':
            new_password = request.form.get('new_password', '')
            confirm_password = request.form.get('confirm_password', '')
            user = User.query.filter_by(email=email).first()
            if not user:
                flash('Email not found.', 'error')
                return redirect(url_for('login'))
            if len(new_password) < 6:
                flash('Password must be at least 6 characters.', 'error')
                return redirect(url_for('login'))
            if new_password != confirm_password:
                flash('Passwords do not match.', 'error')
                return redirect(url_for('login'))
            user.password_hash = generate_password_hash(new_password)
            db.session.commit()
            flash('Password updated successfully! Please login.', 'success')
            return redirect(url_for('login'))

        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            return redirect(url_for('dashboard'))
        flash('Invalid email or password.', 'error')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

# --- API Routes ---
@app.route('/api/transactions', methods=['GET'])
@login_required
def get_transactions():
    month = request.args.get('month')
    query = Transaction.query.filter_by(user_id=current_user.id)

    if month:
        year, m = map(int, month.split('-'))
        query = query.filter(
            db.extract('year', Transaction.transaction_date) == year,
            db.extract('month', Transaction.transaction_date) == m
        )

    items = query.order_by(Transaction.transaction_date.desc(), Transaction.id.desc()).all()
    return jsonify([
        {
            'id': t.id,
            'amount': t.amount,
            'note': t.note,
            'date': t.transaction_date.isoformat(),
            'category': t.category.name,
            'category_id': t.category_id,
            'type': t.category.type
        }
        for t in items
    ])

@app.route('/api/transactions', methods=['POST'])
@login_required
def add_transaction():
    data = request.get_json()
    tx_date = datetime.strptime(data['date'], '%Y-%m-%d').date() if data.get('date') else date.today()
    tx = Transaction(
        user_id=current_user.id,
        category_id=int(data['category_id']),
        amount=float(data['amount']),
        note=data.get('note', '').strip(),
        transaction_date=tx_date
    )
    db.session.add(tx)
    db.session.commit()
    return jsonify({'message': 'Added', 'id': tx.id}), 201

@app.route('/api/transactions/<int:tx_id>', methods=['PUT'])
@login_required
def update_transaction(tx_id):
    tx = Transaction.query.filter_by(id=tx_id, user_id=current_user.id).first_or_404()
    data = request.get_json()
    tx.category_id = int(data['category_id'])
    tx.amount = float(data['amount'])
    tx.note = data.get('note', '').strip()
    if data.get('date'):
        tx.transaction_date = datetime.strptime(data['date'], '%Y-%m-%d').date()
    db.session.commit()
    return jsonify({'message': 'Updated'})

@app.route('/api/transactions/<int:tx_id>', methods=['DELETE'])
@login_required
def delete_transaction(tx_id):
    tx = Transaction.query.filter_by(id=tx_id, user_id=current_user.id).first_or_404()
    db.session.delete(tx)
    db.session.commit()
    return jsonify({'message': 'Deleted'})

@app.route('/api/budget', methods=['POST'])
@login_required
def set_budget():
    data = request.get_json()
    current_user.budget_limit = float(data.get('limit', 0) or 0)
    current_user.budget_period = data.get('period', 'monthly')

    if current_user.budget_period == 'custom':
        current_user.budget_start = datetime.strptime(data['start_date'], '%Y-%m-%d').date() if data.get('start_date') else None
        current_user.budget_end = datetime.strptime(data['end_date'], '%Y-%m-%d').date() if data.get('end_date') else None
    else:
        current_user.budget_start = None
        current_user.budget_end = None

    db.session.commit()
    return jsonify({'message': 'Budget updated'})

@app.route('/api/summary', methods=['GET'])
@login_required
def get_summary():
    month = request.args.get('month')
    query = Transaction.query.filter_by(user_id=current_user.id)

    if month:
        year, m = map(int, month.split('-'))
        query = query.filter(
            db.extract('year', Transaction.transaction_date) == year,
            db.extract('month', Transaction.transaction_date) == m
        )

    items = query.all()
    total_income = sum(t.amount for t in items if t.category.type == 'income')
    total_expense = sum(t.amount for t in items if t.category.type == 'expense')

    by_category = {}
    for t in items:
        if t.category.type == 'expense':
            by_category[t.category.name] = by_category.get(t.category.name, 0) + t.amount

    start_date, end_date = get_budget_date_range(current_user)
    period_tx = Transaction.query.filter(
        Transaction.user_id == current_user.id,
        Transaction.transaction_date >= start_date,
        Transaction.transaction_date <= end_date
    ).all()
    period_spent = sum(t.amount for t in period_tx if t.category.type == 'expense')

    limit = current_user.budget_limit or 0.0
    percent = round((period_spent / limit) * 100, 1) if limit > 0 else 0

    return jsonify({
        'income': total_income,
        'expense': total_expense,
        'balance': total_income - total_expense,
        'categories': by_category,
        'budget': {
            'limit': limit,
            'period': current_user.budget_period or 'monthly',
            'start_date': start_date.isoformat(),
            'end_date': end_date.isoformat(),
            'spent': period_spent,
            'percent': percent
        }
    })

init_db()

if __name__ == '__main__':
    app.run(debug=True)
