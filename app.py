from flask import Flask, render_template, request, redirect, url_for, flash, send_file
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func, extract, or_
from datetime import datetime, date, timedelta
import pandas as pd
import io

app = Flask(__name__)

# --- Configuration ---
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///trucks.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = 'your_secret_key' # Needed for flashing messages

db = SQLAlchemy(app)

# --- Database Models ---

class Truck(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    truck_number = db.Column(db.String(20), unique=True, nullable=False)
    driver_name = db.Column(db.String(100))
    # Order relationships to show newest records first
    expenses = db.relationship('Expense', backref='truck', lazy=True, order_by="desc(Expense.date)")
    fuel_logs = db.relationship('FuelLog', backref='truck', lazy=True, order_by="desc(FuelLog.date)")
    revenues = db.relationship('Revenue', backref='truck', lazy=True, order_by="desc(Revenue.date)")

class Expense(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    truck_id = db.Column(db.Integer, db.ForeignKey('truck.id'), nullable=False)
    expense_type = db.Column(db.String(50), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    date = db.Column(db.Date, nullable=False)
    description = db.Column(db.String(200))

class FuelLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    truck_id = db.Column(db.Integer, db.ForeignKey('truck.id'), nullable=False)
    amount_given = db.Column(db.Float, nullable=False)
    fuel_litres = db.Column(db.Float)
    odometer_start = db.Column(db.Float)
    odometer_end = db.Column(db.Float)
    date = db.Column(db.Date, nullable=False)
    given_by = db.Column(db.String(50))
    bank_name = db.Column(db.String(100))

    @property
    def distance_covered(self):
        if self.odometer_end and self.odometer_start is not None:
            return self.odometer_end - self.odometer_start
        return None

class Revenue(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    truck_id = db.Column(db.Integer, db.ForeignKey('truck.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    date = db.Column(db.Date, nullable=False)
    source = db.Column(db.String(100))

# --- Routes ---

@app.route('/')
def dashboard():
    today = datetime.utcnow()
    current_month = today.month
    current_year = today.year

    total_trucks = db.session.query(func.count(Truck.id)).scalar()
    
    monthly_expenses_sum = db.session.query(func.sum(Expense.amount)).filter(
        extract('month', Expense.date) == current_month,
        extract('year', Expense.date) == current_year
    ).scalar() or 0
    
    monthly_fuel_sum = db.session.query(func.sum(FuelLog.amount_given)).filter(
        extract('month', FuelLog.date) == current_month,
        extract('year', FuelLog.date) == current_year
    ).scalar() or 0

    total_expenses = monthly_expenses_sum + monthly_fuel_sum

    total_revenue = db.session.query(func.sum(Revenue.amount)).filter(
        extract('month', Revenue.date) == current_month,
        extract('year', Revenue.date) == current_year
    ).scalar() or 0

    stats = {
        'total_trucks': total_trucks,
        'total_expenses': total_expenses,
        'total_revenue': total_revenue,
    }
    return render_template('index.html', stats=stats)

@app.route('/trucks', methods=['GET', 'POST'])
def manage_trucks():
    if request.method == 'POST':
        truck_number = request.form.get('truck_number')
        driver_name = request.form.get('driver_name')
        
        if truck_number:
            # Check if truck already exists
            existing_truck = Truck.query.filter_by(truck_number=truck_number).first()
            if not existing_truck:
                new_truck = Truck(truck_number=truck_number, driver_name=driver_name)
                db.session.add(new_truck)
                db.session.commit()
            return redirect(url_for('manage_trucks'))

    search_query = request.args.get('search')
    if search_query:
        trucks = Truck.query.filter(
            or_(
                Truck.truck_number.ilike(f'%{search_query}%'),
                Truck.driver_name.ilike(f'%{search_query}%')
            )
        ).order_by(Truck.truck_number).all()
    else:
        trucks = Truck.query.order_by(Truck.truck_number).all()
        
    return render_template('trucks.html', trucks=trucks)

@app.route('/truck/<int:truck_id>')
def truck_detail(truck_id):
    truck = Truck.query.get_or_404(truck_id)
    today = date.today()
    return render_template('truck_detail.html', truck=truck, today=today)

def get_date_from_form(date_string):
    """Helper to convert form date string to date object."""
    if date_string:
        return datetime.strptime(date_string, '%Y-%m-%d').date()
    return date.today()

@app.route('/truck/<int:truck_id>/add_fuel', methods=['POST'])
def add_fuel(truck_id):
    truck = Truck.query.get_or_404(truck_id)
    
    amount_given = request.form.get('amount_given')

    # Check if amount is valid
    if not amount_given or float(amount_given) <= 0:
        flash('A valid amount is required.', 'danger')
        return redirect(url_for('truck_detail', truck_id=truck_id))

    # Save log to database
    log_date = get_date_from_form(request.form.get('date'))
    new_log = FuelLog(
        truck_id=truck.id,
        date=log_date,
        amount_given=float(amount_given),
        fuel_litres=float(request.form.get('fuel_litres')) if request.form.get('fuel_litres') else None,
        odometer_start=float(request.form.get('odometer_start')) if request.form.get('odometer_start') else None,
        odometer_end=float(request.form.get('odometer_end')) if request.form.get('odometer_end') else None,
        given_by=request.form.get('given_by'),
        bank_name=request.form.get('bank_name')
    )
    db.session.add(new_log)
    db.session.commit()
    flash('Fuel log added successfully!', 'success')

    return redirect(url_for('truck_detail', truck_id=truck_id))



@app.route('/truck/<int:truck_id>/add_expense', methods=['POST'])
def add_expense(truck_id):
    truck = Truck.query.get_or_404(truck_id)
    log_date = get_date_from_form(request.form.get('date'))

    new_expense = Expense(
        truck_id=truck.id,
        date=log_date,
        expense_type=request.form.get('expense_type'),
        amount=float(request.form.get('amount', 0)),
        description=request.form.get('description')
    )
    db.session.add(new_expense)
    db.session.commit()
    return redirect(url_for('truck_detail', truck_id=truck_id))

@app.route('/truck/<int:truck_id>/add_revenue', methods=['POST'])
def add_revenue(truck_id):
    truck = Truck.query.get_or_404(truck_id)
    log_date = get_date_from_form(request.form.get('date'))

    new_revenue = Revenue(
        truck_id=truck.id,
        date=log_date,
        amount=float(request.form.get('amount', 0)),
        source=request.form.get('source')
    )
    db.session.add(new_revenue)
    db.session.commit()
    return redirect(url_for('truck_detail', truck_id=truck_id))

def get_date_range():
    period = request.args.get('period', 'all')
    today = date.today()
    start_date, end_date = None, None

    if period == 'daily':
        date_str = request.args.get('date', today.strftime('%Y-%m-%d'))
        start_date = end_date = datetime.strptime(date_str, '%Y-%m-%d').date()
    elif period == 'monthly':
        month = int(request.args.get('month', today.month))
        year = int(request.args.get('year_month', today.year))
        start_date = date(year, month, 1)
        # Find last day of month
        next_month = start_date.replace(day=28) + timedelta(days=4)
        end_date = next_month - timedelta(days=next_month.day)
    elif period == 'yearly':
        year = int(request.args.get('year', today.year))
        start_date = date(year, 1, 1)
        end_date = date(year, 12, 31)
    elif period == 'custom':
        start_date_str = request.args.get('start_date')
        end_date_str = request.args.get('end_date')
        start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date() if start_date_str else None
        end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date() if end_date_str else None

    return start_date, end_date, period

@app.route('/reports')
def reports():
    today = date.today()
    start_date, end_date, period = get_date_range()
    
    # a_date is used in the template for month names
    a_date = date(2000, 1, 1)

    trucks_query = Truck.query.order_by(Truck.truck_number).all()
    report_data = []
    
    total_fleet_revenue = 0
    total_fleet_investment = 0
    total_fleet_profit = 0
    
    chart_labels = []
    chart_data = []

    for truck in trucks_query:
        rev_query = db.session.query(func.sum(Revenue.amount)).filter(Revenue.truck_id == truck.id)
        fuel_query = db.session.query(func.sum(FuelLog.amount_given)).filter(FuelLog.truck_id == truck.id)
        exp_query = db.session.query(func.sum(Expense.amount)).filter(Expense.truck_id == truck.id)

        if start_date and end_date:
            rev_query = rev_query.filter(Revenue.date.between(start_date, end_date))
            fuel_query = fuel_query.filter(FuelLog.date.between(start_date, end_date))
            exp_query = exp_query.filter(Expense.date.between(start_date, end_date))

        total_revenue = rev_query.scalar() or 0
        total_fuel_expenses = fuel_query.scalar() or 0
        total_other_expenses = exp_query.scalar() or 0
        
        total_investment = total_fuel_expenses + total_other_expenses
        profit = total_revenue - total_investment
        
        report_data.append({
            'truck_id': truck.id,
            'truck_number': truck.truck_number,
            'driver_name': truck.driver_name,
            'total_revenue': total_revenue,
            'total_investment': total_investment,
            'profit': profit,
            'loss': total_investment - total_revenue if total_investment > total_revenue else 0
        })
        
        chart_labels.append(truck.truck_number)
        chart_data.append(profit)

        total_fleet_revenue += total_revenue
        total_fleet_investment += total_investment
        total_fleet_profit += profit

    fleet_summary = {
        'total_revenue': total_fleet_revenue,
        'total_investment': total_fleet_investment,
        'total_profit': total_fleet_profit,
        'total_loss': total_fleet_investment - total_fleet_revenue if total_fleet_investment > total_fleet_revenue else 0
    }
    
    return render_template('reports.html', 
                           report_data=report_data, 
                           fleet_summary=fleet_summary,
                           chart_labels=chart_labels,
                           chart_data=chart_data,
                           start_date=start_date,
                           end_date=end_date,
                           period=period,
                           today=today,
                           a_date=a_date)

@app.route('/report/download')
def download_report():
    start_date, end_date, period = get_date_range()

    # --- Create Summary Sheet ---
    trucks_query = Truck.query.order_by(Truck.truck_number).all()
    summary_data = []
    for truck in trucks_query:
        rev_query = db.session.query(func.sum(Revenue.amount)).filter(Revenue.truck_id == truck.id)
        fuel_query = db.session.query(func.sum(FuelLog.amount_given)).filter(FuelLog.truck_id == truck.id)
        exp_query = db.session.query(func.sum(Expense.amount)).filter(Expense.truck_id == truck.id)

        if start_date and end_date:
            rev_query = rev_query.filter(Revenue.date.between(start_date, end_date))
            fuel_query = fuel_query.filter(FuelLog.date.between(start_date, end_date))
            exp_query = exp_query.filter(Expense.date.between(start_date, end_date))

        total_revenue = rev_query.scalar() or 0
        total_fuel = fuel_query.scalar() or 0
        total_expense = exp_query.scalar() or 0
        total_investment = total_fuel + total_expense
        profit = total_revenue - total_investment

        summary_data.append({
            'Truck Number': truck.truck_number,
            'Driver Name': truck.driver_name,
            'Total Revenue': total_revenue,
            'Total Investment': total_investment,
            'Profit/Loss': profit
        })
    summary_df = pd.DataFrame(summary_data)

    # --- Create All Transactions Sheet ---
    # Base query for each type
    rev_q = db.session.query(Truck.truck_number, Revenue.date, Revenue.source.label('description'), Revenue.amount).join(Truck).filter(Revenue.truck_id == Truck.id)
    exp_q = db.session.query(Truck.truck_number, Expense.date, Expense.description, Expense.amount).join(Truck).filter(Expense.truck_id == Truck.id)
    fuel_q = db.session.query(Truck.truck_number, FuelLog.date, FuelLog.given_by.label('description'), FuelLog.amount_given.label('amount')).join(Truck).filter(FuelLog.truck_id == Truck.id)

    # Apply date filters if they exist
    if start_date and end_date:
        rev_q = rev_q.filter(Revenue.date.between(start_date, end_date))
        exp_q = exp_q.filter(Expense.date.between(start_date, end_date))
        fuel_q = fuel_q.filter(FuelLog.date.between(start_date, end_date))
    
    # Fetch data and add transaction type
    rev_df = pd.read_sql(rev_q.statement, db.engine)
    rev_df['type'] = 'Revenue'
    exp_df = pd.read_sql(exp_q.statement, db.engine)
    exp_df['type'] = 'Expense'
    fuel_df = pd.read_sql(fuel_q.statement, db.engine)
    fuel_df['type'] = 'Fuel'
    
    # Combine into one DataFrame
    all_transactions_df = pd.concat([rev_df, exp_df, fuel_df], ignore_index=True)
    all_transactions_df = all_transactions_df.sort_values(by='date', ascending=False)
    
    # Reorder and rename columns
    all_transactions_df = all_transactions_df[['date', 'truck_number', 'type', 'description', 'amount']]
    all_transactions_df.rename(columns={'date': 'Date', 'truck_number': 'Truck Number', 'type': 'Type', 'description': 'Description/Source', 'amount': 'Amount'}, inplace=True)


    # --- Write to Excel in Memory ---
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        summary_df.to_excel(writer, sheet_name='Summary', index=False)
        all_transactions_df.to_excel(writer, sheet_name='All Transactions', index=False)
        
    output.seek(0)
    
    filename = f"financial_report_{period}_{date.today()}.xlsx"
    return send_file(output, download_name=filename, as_attachment=True)


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)