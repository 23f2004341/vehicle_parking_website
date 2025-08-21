
from flask import Flask, render_template, redirect, request, session, url_for, flash
from flask import current_app as app
from application.database import db
from application.models import User, ParkingLot, ParkingSpot, Reservation
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

# Home page
@app.route('/')
def home():
    return render_template('login.html')

# User registration
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        if User.query.filter_by(username=username).first():
            return "User already exists!"
        hashed_password = generate_password_hash(password)
        user = User(username=username, password=hashed_password)
        db.session.add(user)
        db.session.commit()
        return redirect(url_for('login'))
    return render_template('register.html')

# User login
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            session['user_id'] = user.id
            session['is_admin'] = user.is_admin
            if user.is_admin:
                return redirect(url_for('admin_dashboard'))
            else:
                return redirect(url_for('user_dashboard'))
        return "Invalid credentials!"
    return render_template('login.html')

# Admin dashboard
@app.route('/admin/dashboard')
def admin_dashboard():
    if not session.get('is_admin'):
        return redirect(url_for('login'))
    lots = ParkingLot.query.all()
    users = User.query.filter_by(is_admin=False).all()
    return render_template('admin_dash.html', lots=lots, users=users)

# User dashboard
@app.route('/user/dashboard')
def user_dashboard():
    if not session.get('user_id') or session.get('is_admin'):
        return redirect(url_for('login'))
    user = User.query.get(session['user_id'])
    reservations = Reservation.query.filter_by(user_id=user.id).all()
    
    # Handle search parameters
    search_location = request.args.get('location', '')
    search_pincode = request.args.get('pincode', '')
    
    # Filter parking lots based on search criteria
    lots_query = ParkingLot.query
    if search_location:
        lots_query = lots_query.filter(ParkingLot.prime_location_name.ilike(f'%{search_location}%'))
    if search_pincode:
        lots_query = lots_query.filter(ParkingLot.pin_code.ilike(f'%{search_pincode}%'))
    
    lots = lots_query.all()
    
    # Prepare booking statistics
    from collections import defaultdict
    from datetime import datetime, timedelta
    
    # Get the last 7 days of bookings
    today = datetime.now().date()
    last_week = today - timedelta(days=6)
    
    # Initialize all days in the range
    daily_bookings = {(last_week + timedelta(days=x)).strftime('%Y-%m-%d'): 0 
                     for x in range(7)}
    
    # Fill in actual booking counts
    for reservation in reservations:
        date_str = reservation.parking_timestamp.strftime('%Y-%m-%d')
        if date_str in daily_bookings:
            daily_bookings[date_str] += 1
    
    # Convert to sorted lists
    sorted_dates = sorted(daily_bookings.keys())
    booking_counts = [daily_bookings[date] for date in sorted_dates]
    
    return render_template('user_dash.html', user=user, reservations=reservations, lots=lots, 
                         search_location=search_location, search_pincode=search_pincode,
                         histogram_dates=sorted_dates, histogram_counts=booking_counts)

# Create parking lot (admin)
@app.route('/admin/create_lot', methods=['GET', 'POST'])
def create_lot():
    if not session.get('is_admin'):
        return redirect(url_for('login'))
    if request.method == 'POST':
        name = request.form['prime_location_name']
        price = float(request.form['price'])
        address = request.form['address']
        pin_code = request.form['pin_code']
        max_spots = int(request.form['maximum_number_of_spots'])
        lot = ParkingLot(prime_location_name=name, price=price, address=address, pin_code=pin_code, maximum_number_of_spots=max_spots)
        db.session.add(lot)
        db.session.commit()
        # Create parking spots
        for _ in range(max_spots):
            spot = ParkingSpot(lot_id=lot.id, status='A')
            db.session.add(spot)
        db.session.commit()
        return redirect(url_for('admin_dashboard'))
    return render_template('create_pl.html')

# Edit parking lot (admin)
@app.route('/admin/edit_lot/<int:lot_id>', methods=['GET', 'POST'])
def edit_lot(lot_id):
    if not session.get('is_admin'):
        return redirect(url_for('login'))
    
    lot = ParkingLot.query.get_or_404(lot_id)
    
    if request.method == 'POST':
        try:
            lot.prime_location_name = request.form['prime_location_name']
            lot.price = float(request.form['price'])
            lot.address = request.form['address']
            lot.pin_code = request.form['pin_code']
            
            # Handle spot count changes
            new_max_spots = int(request.form['maximum_number_of_spots'])
            current_spots = len(lot.spots)
            
            # Count spots with active reservations (status = 'O')
            occupied_spots = db.session.query(ParkingSpot)\
                .filter(ParkingSpot.lot_id == lot_id)\
                .filter(ParkingSpot.status == 'O')\
                .count()

            if new_max_spots < occupied_spots:
                flash(f'Cannot reduce spots below number of occupied spots. Current occupied spots: {occupied_spots}', 'error')
                return redirect(url_for('admin_dashboard'))
            
            if new_max_spots > current_spots:
                # Add new spots
                for _ in range(new_max_spots - current_spots):
                    spot = ParkingSpot(lot_id=lot.id, status='A')
                    db.session.add(spot)
            elif new_max_spots < current_spots:
                # Calculate how many spots we can safely remove
                available_spots = db.session.query(ParkingSpot)\
                    .filter(ParkingSpot.lot_id == lot_id)\
                    .filter(ParkingSpot.status == 'A')\
                    .all()
                
                spots_to_remove = current_spots - new_max_spots
                
                if len(available_spots) < spots_to_remove:
                    available_count = len(available_spots)
                    flash(f'Cannot remove {spots_to_remove} spots. Only {available_count} spots are available for removal.', 'error')
                    return redirect(url_for('admin_dashboard'))
                
                # Remove only available spots
                for spot in available_spots[:spots_to_remove]:
                    # Check one last time if spot is still available
                    if spot.status == 'A':
                        db.session.delete(spot)
            
            lot.maximum_number_of_spots = new_max_spots
            db.session.commit()
            flash('Parking lot updated successfully', 'success')
            return redirect(url_for('admin_dashboard'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Error updating parking lot: {str(e)}', 'error')
            return redirect(url_for('admin_dashboard'))
    
    return render_template('edit_lot.html', lot=lot)

# Delete parking lot (admin)
@app.route('/admin/delete_lot/<int:lot_id>', methods=['GET', 'POST'])
def admin_delete_lot(lot_id):
    if not session.get('is_admin'):
        return redirect(url_for('login'))
    
    lot = ParkingLot.query.get_or_404(lot_id)
    
    if request.method == 'GET':
        return render_template('confirm_delete.html', lot=lot)
    
    try:
        # Check if there are any active reservations
        active_spots = ParkingSpot.query.filter_by(lot_id=lot_id, status='O').first()
        if active_spots:
            flash('Cannot delete lot with active reservations', 'error')
            return redirect(url_for('admin_dashboard'))
        
        # First delete all reservations associated with this lot's spots
        for spot in lot.spots:
            Reservation.query.filter_by(spot_id=spot.id).delete()
        
        # Delete all spots
        ParkingSpot.query.filter_by(lot_id=lot_id).delete()
        
        # Finally delete the lot
        db.session.delete(lot)
        db.session.commit()
        flash('Parking lot deleted successfully', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error deleting parking lot: {str(e)}', 'error')
    
    return redirect(url_for('admin_dashboard'))

# Book parking spot (user)
@app.route('/user/book/<int:lot_id>', methods=['POST'])
def book_spot(lot_id):
    if not session.get('user_id') or session.get('is_admin'):
        return redirect(url_for('login'))
    lot = ParkingLot.query.get(lot_id)
    spot = ParkingSpot.query.filter_by(lot_id=lot_id, status='A').first()
    if not spot:
        return "No available spots!"
    spot.status = 'O'
    reservation = Reservation(spot_id=spot.id, user_id=session['user_id'], parking_timestamp=datetime.now(), parking_cost=lot.price)
    db.session.add(reservation)
    db.session.commit()
    return redirect(url_for('user_dashboard'))

# Release parking spot (user)
@app.route('/user/release/<int:reservation_id>', methods=['POST'])
def release_spot(reservation_id):
    reservation = Reservation.query.get(reservation_id)
    if reservation and reservation.user_id == session.get('user_id'):
        reservation.leaving_timestamp = datetime.now()
        spot = ParkingSpot.query.get(reservation.spot_id)
        spot.status = 'A'
        db.session.commit()
    return redirect(url_for('user_dashboard'))

@app.route('/logout')
def logout():
    session.clear()  # Clear all session data
    return redirect(url_for('login'))