import os
from flask import Flask, render_template, request, redirect, url_for, jsonify, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///packing.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'index'

# ---------- Models ----------
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Trip(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    creator_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    creator = db.relationship('User', backref='created_trips')
    members = db.relationship('TripMember', backref='trip', lazy='dynamic')
    items = db.relationship('Item', backref='trip', lazy='dynamic')

class TripMember(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    trip_id = db.Column(db.Integer, db.ForeignKey('trip.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    user = db.relationship('User', backref='trip_memberships')

class Item(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    trip_id = db.Column(db.Integer, db.ForeignKey('trip.id'), nullable=False)
    name = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(50), default='Other')
    checked = db.Column(db.Boolean, default=False)
    added_by = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    borrowed_from = db.Column(db.Integer, db.ForeignKey('item.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    owner = db.relationship('User', backref='added_items', foreign_keys=[added_by])
    borrowed_item = db.relationship('Item', remote_side=[id], backref='borrowed_copies')

with app.app_context():
    db.create_all()

# ---------- Auth ----------
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# ---------- Routes ----------
@app.route('/')
def index():
    if current_user.is_authenticated:
        trips = Trip.query.join(TripMember).filter(TripMember.user_id == current_user.id).all()
        return render_template('index.html', trips=trips)
    return render_template('index.html')

@app.route('/signup', methods=['POST'])
def signup():
    username = request.form.get('username')
    password = request.form.get('password')
    if not username or not password:
        flash('Username and password required')
        return redirect(url_for('index'))
    if User.query.filter_by(username=username).first():
        flash('Username already taken')
        return redirect(url_for('index'))
    user = User(username=username)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    login_user(user)
    return redirect(url_for('index'))

@app.route('/login', methods=['POST'])
def login():
    username = request.form.get('username')
    password = request.form.get('password')
    user = User.query.filter_by(username=username).first()
    if user and user.check_password(password):
        login_user(user)
        return redirect(url_for('index'))
    flash('Invalid username or password')
    return redirect(url_for('index'))

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

@app.route('/trips/new', methods=['POST'])
@login_required
def new_trip():
    name = request.form.get('name')
    if not name:
        flash('Trip name required')
        return redirect(url_for('index'))
    trip = Trip(name=name, creator_id=current_user.id)
    db.session.add(trip)
    db.session.flush()
    # Add creator as member
    member = TripMember(trip_id=trip.id, user_id=current_user.id)
    db.session.add(member)
    db.session.commit()
    return redirect(url_for('view_trip', trip_id=trip.id))

@app.route('/trips/<int:trip_id>')
@login_required
def view_trip(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    # Check membership
    if not TripMember.query.filter_by(trip_id=trip_id, user_id=current_user.id).first():
        flash('You are not a member of this trip')
        return redirect(url_for('index'))
    members = TripMember.query.filter_by(trip_id=trip_id).all()
    inventory = Item.query.filter(Item.added_by == current_user.id, Item.borrowed_from == None).all()
    return render_template('trip.html', trip=trip, members=members, inventory=inventory)

@app.route('/trips/<int:trip_id>/add_member', methods=['POST'])
@login_required
def add_member(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    # Only creator can add members
    if trip.creator_id != current_user.id:
        flash('Only trip creator can add members')
        return redirect(url_for('view_trip', trip_id=trip_id))
    username = request.form.get('username')
    user = User.query.filter_by(username=username).first()
    if not user:
        flash('User not found')
        return redirect(url_for('view_trip', trip_id=trip_id))
    if TripMember.query.filter_by(trip_id=trip_id, user_id=user.id).first():
        flash('User already a member')
        return redirect(url_for('view_trip', trip_id=trip_id))
    member = TripMember(trip_id=trip_id, user_id=user.id)
    db.session.add(member)
    db.session.commit()
    flash(f'{username} added to trip')
    return redirect(url_for('view_trip', trip_id=trip_id))

# ---------- API (JSON) for real-time sync ----------
@app.route('/api/trips/<int:trip_id>/items')
@login_required
def api_get_items(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    if not TripMember.query.filter_by(trip_id=trip_id, user_id=current_user.id).first():
        return jsonify({'error': 'Not a member'}), 403
    items = Item.query.filter_by(trip_id=trip_id).order_by(Item.created_at).all()
    return jsonify([{
        'id': item.id,
        'name': item.name,
        'category': item.category,
        'checked': item.checked,
        'added_by': item.owner.username,
        'borrowed_from': item.borrowed_from,
        'created_at': item.created_at.isoformat()
    } for item in items])

@app.route('/api/items', methods=['POST'])
@login_required
def api_add_item():
    data = request.get_json()
    trip_id = data.get('trip_id')
    name = data.get('name')
    category = data.get('category', 'Other')
    borrowed_from = data.get('borrowed_from')
    if not trip_id or not name:
        return jsonify({'error': 'Missing fields'}), 400
    trip = Trip.query.get(trip_id)
    if not trip or not TripMember.query.filter_by(trip_id=trip_id, user_id=current_user.id).first():
        return jsonify({'error': 'Not authorized'}), 403
    item = Item(
        trip_id=trip_id,
        name=name,
        category=category,
        added_by=current_user.id,
        borrowed_from=borrowed_from
    )
    db.session.add(item)
    db.session.commit()
    return jsonify({'id': item.id, 'name': item.name, 'category': item.category, 'checked': False, 'added_by': current_user.username, 'borrowed_from': borrowed_from}), 201

@app.route('/api/items/<int:item_id>/toggle', methods=['PUT'])
@login_required
def api_toggle_item(item_id):
    item = Item.query.get_or_404(item_id)
    # Check membership
    if not TripMember.query.filter_by(trip_id=item.trip_id, user_id=current_user.id).first():
        return jsonify({'error': 'Not authorized'}), 403
    item.checked = not item.checked
    db.session.commit()
    return jsonify({'checked': item.checked})

@app.route('/api/items/<int:item_id>', methods=['DELETE'])
@login_required
def api_delete_item(item_id):
    item = Item.query.get_or_404(item_id)
    if not TripMember.query.filter_by(trip_id=item.trip_id, user_id=current_user.id).first():
        return jsonify({'error': 'Not authorized'}), 403
    db.session.delete(item)
    db.session.commit()
    return jsonify({'success': True})

@app.route('/api/inventory')
@login_required
def api_inventory():
    items = Item.query.filter(Item.added_by == current_user.id, Item.borrowed_from == None).all()
    return jsonify([{
        'id': item.id,
        'name': item.name,
        'category': item.category,
        'trip_name': item.trip.name
    } for item in items])

@app.route('/api/borrow', methods=['POST'])
@login_required
def api_borrow():
    data = request.get_json()
    trip_id = data.get('trip_id')
    original_item_id = data.get('item_id')
    if not trip_id or not original_item_id:
        return jsonify({'error': 'Missing fields'}), 400
    original = Item.query.get(original_item_id)
    if not original:
        return jsonify({'error': 'Item not found'}), 404
    # Check that current user is member of both trips? For simplicity, allow borrowing from any item owned by user? Actually, borrowing from inventory means user owns it. We'll check that original.added_by == current_user.id or they are member of original trip? For hackathon, we allow borrowing only if current_user is the owner of the original item (added_by).
    if original.added_by != current_user.id:
        return jsonify({'error': 'You can only borrow your own items'}), 403
    # Create a copy in the new trip
    new_item = Item(
        trip_id=trip_id,
        name=original.name,
        category=original.category,
        added_by=current_user.id,
        borrowed_from=original.id
    )
    db.session.add(new_item)
    db.session.commit()
    return jsonify({'id': new_item.id, 'name': new_item.name, 'category': new_item.category, 'checked': False, 'added_by': current_user.username, 'borrowed_from': original.id}), 201

if __name__ == '__main__':
    app.run(debug=True)
# not sure why
# tweak
