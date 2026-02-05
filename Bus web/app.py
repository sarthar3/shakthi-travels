from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename
from datetime import datetime
from functools import wraps
import json
import os
import uuid
import secrets

app = Flask(__name__)

# Environment Configuration
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', secrets.token_hex(32))
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Database Configuration - PostgreSQL for production, SQLite for development
database_url = os.environ.get('DATABASE_URL')
if database_url:
    # Render provides postgres:// but SQLAlchemy needs postgresql://
    if database_url.startswith('postgres://'):
        database_url = database_url.replace('postgres://', 'postgresql://', 1)
    app.config['SQLALCHEMY_DATABASE_URI'] = database_url
    app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
        'pool_size': 10,
        'pool_recycle': 3600,
        'pool_pre_ping': True,
    }
else:
    # Local development with SQLite
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'

# File Upload Configuration
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'uploads')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max

# Create upload folder if it doesn't exist
try:
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
except Exception as e:
    print(f"Warning: Could not create upload folder: {e}")

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def save_uploaded_file(file):
    """Save uploaded file and return the URL path"""
    if file and allowed_file(file.filename):
        # Generate unique filename
        ext = file.filename.rsplit('.', 1)[1].lower()
        filename = f"{uuid.uuid4().hex}.{ext}"
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        return f"/static/uploads/{filename}"
    return None

db = SQLAlchemy(app)

# Business Details
MANAGER_NAME = "Rathish Kumar"
PHONE_1 = "9443896796"
PHONE_2 = "7845986796"
INSTAGRAM = "@shakthi_travels"
LOCATION = "Bhavani, Erode"

# Admin Credentials (from environment variables)
ADMIN_USERNAME = os.environ.get('ADMIN_USERNAME', 'Shakthitravels')
ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD', 'Shakthi@bhavani')

# --- Database Models ---
class Bus(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    number = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=True)
    description = db.Column(db.Text, nullable=True)
    image_url = db.Column(db.String(500), default='https://images.unsplash.com/photo-1544620347-c4fd4a3d5957?w=400')
    gallery_images = db.Column(db.Text, default='[]')  # JSON array of image URLs
    video_url = db.Column(db.String(500), nullable=True)  # YouTube video URL
    seats = db.Column(db.Integer, default=50)
    features = db.Column(db.Text, default='[]')  # JSON array of features
    
    def get_gallery(self):
        try:
            return json.loads(self.gallery_images or '[]')
        except:
            return []
    
    def set_gallery(self, images):
        self.gallery_images = json.dumps(images)
    
    def get_features(self):
        try:
            return json.loads(self.features or '[]')
        except:
            return []
    
    def set_features(self, features_list):
        self.features = json.dumps(features_list)

class Booking(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    bus_number = db.Column(db.String(20), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    travel_date = db.Column(db.String(20), nullable=False)
    end_date = db.Column(db.String(20), nullable=True)
    num_days = db.Column(db.Integer, default=1)
    source = db.Column(db.String(100), nullable=False)
    destination = db.Column(db.String(100), nullable=False)
    passengers = db.Column(db.Integer, default=1)
    notes = db.Column(db.Text, nullable=True)

class Review(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_name = db.Column(db.String(100), nullable=False)
    bus_number = db.Column(db.String(20), nullable=True)
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text, nullable=True)
    date = db.Column(db.DateTime, default=datetime.utcnow)

class Update(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)

# --- Login Required Decorator ---
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('admin_logged_in'):
            flash('Please login to access the admin panel.', 'error')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# --- Auto-cleanup old bookings ---
def cleanup_old_bookings():
    """Delete bookings where the travel date has passed"""
    today = datetime.now().strftime('%Y-%m-%d')
    old_bookings = Booking.query.filter(Booking.travel_date < today).all()
    for booking in old_bookings:
        db.session.delete(booking)
    if old_bookings:
        db.session.commit()
        print(f"🧹 Cleaned up {len(old_bookings)} old booking(s)")

@app.before_request
def before_request():
    """Run cleanup on each request (efficient for small apps)"""
    cleanup_old_bookings()

# --- Routes ---
@app.route('/health')
def health():
    """Health check endpoint for Render"""
    try:
        # Test database connection
        db.session.execute('SELECT 1')
        return jsonify({'status': 'healthy', 'database': 'connected'}), 200
    except Exception as e:
        return jsonify({'status': 'unhealthy', 'error': str(e)}), 500

@app.route('/')
def index():
    buses = Bus.query.all()
    reviews = Review.query.order_by(Review.date.desc()).limit(6).all()
    updates = Update.query.filter_by(is_active=True).order_by(Update.created_at.desc()).limit(5).all()
    manager_info = {
        'name': MANAGER_NAME,
        'phone1': PHONE_1,
        'phone2': PHONE_2,
        'instagram': INSTAGRAM,
        'location': LOCATION
    }
    return render_template('index.html', buses=buses, reviews=reviews, updates=updates, manager=manager_info)

@app.route('/book', methods=['GET', 'POST'])
def book():
    if request.method == 'POST':
        name = request.form.get('name')
        phone = request.form.get('phone')
        bus_number = request.form.get('bus_number')
        travel_date = request.form.get('date')
        end_date = request.form.get('end_date')
        num_days = request.form.get('num_days', 1)
        source = request.form.get('source')
        destination = request.form.get('destination')
        passengers = request.form.get('passengers', 1)
        notes = request.form.get('notes')

        new_booking = Booking(
            customer_name=name,
            phone=phone,
            bus_number=bus_number,
            travel_date=travel_date,
            end_date=end_date,
            num_days=int(num_days) if num_days else 1,
            source=source,
            destination=destination,
            passengers=int(passengers) if passengers else 1,
            notes=notes
        )
        db.session.add(new_booking)
        db.session.commit()
        
        flash('Booking request submitted successfully! We will contact you shortly.', 'success')
        return redirect(url_for('index'))
    
    buses = Bus.query.all()
    manager_info = {
        'name': MANAGER_NAME,
        'phone1': PHONE_1,
        'phone2': PHONE_2,
        'instagram': INSTAGRAM,
        'location': LOCATION
    }
    return render_template('booking.html', buses=buses, manager=manager_info)

@app.route('/review', methods=['POST'])
def submit_review():
    name = request.form.get('name')
    bus_number = request.form.get('bus_number')
    rating = request.form.get('rating')
    comment = request.form.get('comment')

    if rating:
        new_review = Review(
            customer_name=name, 
            bus_number=bus_number, 
            rating=int(rating), 
            comment=comment
        )
        db.session.add(new_review)
        db.session.commit()
        flash('Thank you for your feedback!', 'success')
    
    return redirect(url_for('index'))

# --- Admin Login Routes ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    if session.get('admin_logged_in'):
        return redirect(url_for('admin'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session['admin_logged_in'] = True
            flash('Welcome back, Admin!', 'success')
            return redirect(url_for('admin'))
        else:
            flash('Invalid username or password.', 'error')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('admin_logged_in', None)
    flash('Logged out successfully.', 'success')
    return redirect(url_for('index'))

# --- Admin Routes (Protected) ---
@app.route('/admin')
@login_required
def admin():
    buses = Bus.query.all()
    bookings = Booking.query.order_by(Booking.created_at.desc()).all()
    updates = Update.query.order_by(Update.created_at.desc()).all()
    return render_template('admin.html', buses=buses, bookings=bookings, updates=updates)

@app.route('/admin/add_bus', methods=['POST'])
@login_required
def add_bus():
    number = request.form.get('number')
    description = request.form.get('description')
    video_url = request.form.get('video_url')
    seats = request.form.get('seats', 50)
    
    # Handle main image upload
    image_url = '/static/uploads/default_bus.jpg'  # Default
    if 'main_image' in request.files:
        file = request.files['main_image']
        if file and file.filename:
            saved_path = save_uploaded_file(file)
            if saved_path:
                image_url = saved_path
    
    if number:
        existing = Bus.query.filter_by(number=number).first()
        if existing:
            flash(f'Bus {number} already exists!', 'error')
        else:
            new_bus = Bus(
                number=number, 
                description=description,
                image_url=image_url,
                video_url=video_url,
                seats=int(seats) if seats else 50
            )
            
            # Handle gallery image uploads
            gallery_paths = []
            if 'gallery_images' in request.files:
                files = request.files.getlist('gallery_images')
                for file in files:
                    if file and file.filename:
                        saved_path = save_uploaded_file(file)
                        if saved_path:
                            gallery_paths.append(saved_path)
            if gallery_paths:
                new_bus.set_gallery(gallery_paths)
            
            # Handle features
            features = request.form.getlist('features')
            custom_features = request.form.get('custom_features', '')
            if custom_features:
                custom_list = [f.strip() for f in custom_features.split(',') if f.strip()]
                features.extend(custom_list)
            if features:
                new_bus.set_features(features)
            
            db.session.add(new_bus)
            db.session.commit()
            flash(f'Bus {number} added successfully!', 'success')
    
    return redirect(url_for('admin'))

@app.route('/admin/edit_bus/<int:bus_id>', methods=['GET', 'POST'])
@login_required
def edit_bus(bus_id):
    bus = Bus.query.get_or_404(bus_id)
    
    if request.method == 'POST':
        bus.number = request.form.get('number', bus.number)
        bus.description = request.form.get('description')
        bus.video_url = request.form.get('video_url')
        bus.seats = int(request.form.get('seats', 50))
        
        # Handle main image upload
        if 'main_image' in request.files:
            file = request.files['main_image']
            if file and file.filename:
                saved_path = save_uploaded_file(file)
                if saved_path:
                    bus.image_url = saved_path
        
        # Handle new gallery image uploads
        existing_gallery = bus.get_gallery()
        if 'gallery_images' in request.files:
            files = request.files.getlist('gallery_images')
            for file in files:
                if file and file.filename:
                    saved_path = save_uploaded_file(file)
                    if saved_path:
                        existing_gallery.append(saved_path)
        
        # Handle removed gallery images
        keep_images = request.form.getlist('keep_gallery[]')
        if keep_images:
            existing_gallery = [img for img in existing_gallery if img in keep_images]
        
        bus.set_gallery(existing_gallery)
        
        # Handle features
        features = request.form.getlist('features')
        custom_features = request.form.get('custom_features', '')
        if custom_features:
            custom_list = [f.strip() for f in custom_features.split(',') if f.strip()]
            features.extend(custom_list)
        bus.set_features(features)
        
        db.session.commit()
        flash(f'Bus {bus.number} updated successfully!', 'success')
        return redirect(url_for('admin'))
    
    return render_template('edit_bus.html', bus=bus)

@app.route('/admin/delete_bus/<int:bus_id>')
@login_required
def delete_bus(bus_id):
    bus = Bus.query.get_or_404(bus_id)
    bus_number = bus.number
    db.session.delete(bus)
    db.session.commit()
    flash(f'Bus {bus_number} deleted successfully!', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/delete_booking/<int:booking_id>')
@login_required
def delete_booking(booking_id):
    booking = Booking.query.get_or_404(booking_id)
    db.session.delete(booking)
    db.session.commit()
    flash('Booking deleted successfully!', 'success')
    return redirect(url_for('admin'))

# --- Updates Management ---
@app.route('/admin/add_update', methods=['POST'])
@login_required
def add_update():
    title = request.form.get('title')
    content = request.form.get('content')
    
    if title:
        new_update = Update(title=title, content=content)
        db.session.add(new_update)
        db.session.commit()
        flash('Update posted successfully!', 'success')
    
    return redirect(url_for('admin'))

@app.route('/admin/delete_update/<int:update_id>')
@login_required
def delete_update(update_id):
    update = Update.query.get_or_404(update_id)
    db.session.delete(update)
    db.session.commit()
    flash('Update deleted successfully!', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/toggle_update/<int:update_id>')
@login_required
def toggle_update(update_id):
    update = Update.query.get_or_404(update_id)
    update.is_active = not update.is_active
    db.session.commit()
    status = "activated" if update.is_active else "deactivated"
    flash(f'Update {status} successfully!', 'success')
    return redirect(url_for('admin'))

@app.route('/init_db')
def init_db():
    with app.app_context():
        db.create_all()
        
        if not Bus.query.first():
            initial_buses = [
                {'number': '2628', 'description': 'Luxury AC Bus with Push-back Seats', 'seats': 50},
                {'number': '5599', 'description': 'Premium Tourist Bus with Entertainment System', 'seats': 45},
                {'number': '6889', 'description': 'Deluxe Bus with Comfortable Seating', 'seats': 50},
                {'number': '2896', 'description': 'AC Bus Perfect for Family Trips', 'seats': 48},
                {'number': '7999', 'description': 'Modern Bus with All Amenities', 'seats': 52},
            ]
            
            bus_images = [
                'https://images.unsplash.com/photo-1570125909232-eb263c188f7e?w=400&h=250&fit=crop',
                'https://images.unsplash.com/photo-1544620347-c4fd4a3d5957?w=400&h=250&fit=crop',
                'https://images.unsplash.com/photo-1558618666-fcd25c85cd64?w=400&h=250&fit=crop',
                'https://images.unsplash.com/photo-1557223562-6c77ef16210f?w=400&h=250&fit=crop',
                'https://images.unsplash.com/photo-1494515843206-f3117d3f51b7?w=400&h=250&fit=crop',
            ]
            
            for i, bus_data in enumerate(initial_buses):
                bus = Bus(
                    number=bus_data['number'],
                    description=bus_data['description'],
                    seats=bus_data['seats'],
                    image_url=bus_images[i]
                )
                db.session.add(bus)
            
            db.session.commit()
            
    flash('Database initialized with 5 buses!', 'success')
    return redirect(url_for('admin'))

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        
        if not Bus.query.first():
            initial_buses = [
                {'number': '2628', 'description': 'Luxury AC Bus with Push-back Seats', 'seats': 50},
                {'number': '5599', 'description': 'Premium Tourist Bus with Entertainment System', 'seats': 45},
                {'number': '6889', 'description': 'Deluxe Bus with Comfortable Seating', 'seats': 50},
                {'number': '2896', 'description': 'AC Bus Perfect for Family Trips', 'seats': 48},
                {'number': '7999', 'description': 'Modern Bus with All Amenities', 'seats': 52},
            ]
            
            bus_images = [
                'https://images.unsplash.com/photo-1570125909232-eb263c188f7e?w=400&h=250&fit=crop',
                'https://images.unsplash.com/photo-1544620347-c4fd4a3d5957?w=400&h=250&fit=crop',
                'https://images.unsplash.com/photo-1558618666-fcd25c85cd64?w=400&h=250&fit=crop',
                'https://images.unsplash.com/photo-1557223562-6c77ef16210f?w=400&h=250&fit=crop',
                'https://images.unsplash.com/photo-1494515843206-f3117d3f51b7?w=400&h=250&fit=crop',
            ]
            
            for i, bus_data in enumerate(initial_buses):
                bus = Bus(
                    number=bus_data['number'],
                    description=bus_data['description'],
                    seats=bus_data['seats'],
                    image_url=bus_images[i]
                )
                db.session.add(bus)
            
            db.session.commit()
            print("Database seeded with 5 buses!")
    
    print(f"\n{'='*50}")
    print("SHAKTHI TRAVELS - Server Starting")
    print(f"{'='*50}")
    print(f"Manager: {MANAGER_NAME}")
    print(f"Phone: {PHONE_1}, {PHONE_2}")
    print(f"Location: {LOCATION}")
    print(f"Admin Login: /login (user: {ADMIN_USERNAME})")
    print(f"{'='*50}\n")
    
    app.run(debug=True, port=5000)