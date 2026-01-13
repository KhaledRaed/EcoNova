from flask import Flask, request, jsonify, render_template
import os
import pandas as pd
import numpy as np
import json
from datetime import datetime, UTC
from pymongo import MongoClient
from typing import cast, Dict, Any, List
import joblib
from werkzeug.security import generate_password_hash, check_password_hash
from bson.objectid import ObjectId  # For MongoDB ID handling in admin routes
from functools import wraps  # For the security decorator

# -----------------------------
# Configuration
# -----------------------------
UPLOAD_FOLDER = "uploads"
MODEL_DIRECTORY = "forecast_models"
# Ensure directories exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(MODEL_DIRECTORY, exist_ok=True)

LATEST_FILE = os.path.join(UPLOAD_FOLDER, "latest.csv")
REPORT_JSON = os.path.join(UPLOAD_FOLDER, "dashboard_report.json")

# Initialize Flask application
application = Flask(__name__)

# -----------------------------
# MongoDB Atlas Connection Setup
# -----------------------------
MONGODB_URI = "mongodb+srv://Qusai_DB_user:We3014JH71vrJaTN@software-econova.nqft1pf.mongodb.net/?appName=Software-EcoNova"
mongo_client = None
analysis_collection = None
users_collection = None

try:
    # Attempt connection and test
    mongo_client = MongoClient(MONGODB_URI)
    mongo_client.admin.command('ping')
    database = mongo_client['EcoNova']
    analysis_collection = database['Analysis']
    users_collection = database['Users']  # Collection for user credentials
    print("Successfully connected to MongoDB Atlas!")
except Exception as error:
    print(f"Could dissect to MongoDB Atlas: {error}")
    mongo_client = None

# -----------------------------
# Shared backend state & Model Configuration
# -----------------------------
DATA_REPORT = {}
TRAINED_MODELS = {}
TARGET_COLUMNS = ['expenses', 'income', 'co2']

# --- Forecasting Feature List (Standardized to short MA names) ---
FEATURE_COLUMNS = [
    'week_number', 'month', 'quarter',
    'expenses_lag1', 'expenses_lag2', 'expenses_lag3', 'expenses_ma2', 'expenses_ma4',
    'expenses_diff1',
    'expenses_diff2',
    'income_lag1', 'income_lag2', 'income_lag3', 'income_ma2', 'income_ma4',
    'income_diff1',
    'income_diff2',
    'co2_lag1', 'co2_lag2', 'co2_lag3',
    'co2_ma2', 'co2_ma4',
    'co2_diff1', 'co2_diff2'
]


# -----------------------------
# Security Decorator
# -----------------------------

def admin_required(f):
    """Decorator to enforce admin access using Authorization header (Bearer Token)."""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if mongo_client is None or users_collection is None:
            return jsonify({"message": "Database service unavailable."}), 503

        # 1. Get the Authorization header
        auth_header = request.headers.get('Authorization')

        if not auth_header or not auth_header.startswith('Bearer '):
            return jsonify({"message": "Authorization token is missing or invalid."}), 401

        # 2. Extract token (The token is currently a placeholder: 'auth-token-<ObjectID>')
        try:
            token_parts = auth_header.split('auth-token-')
            if len(token_parts) != 2:
                raise ValueError("Invalid token format")

            user_id_str = token_parts[1].strip()

            # Use the extracted ID to find the user
            if not ObjectId.is_valid(user_id_str):
                raise ValueError("Invalid ObjectID in token")

            user_id = ObjectId(user_id_str)

            # 3. Look up the user in the database
            user = users_collection.find_one({"_id": user_id})

            if not user:
                return jsonify({"message": "User not found or token invalid."}), 401

            # 4. Check role
            if user.get('role') != 'admin':
                return jsonify({"message": "Access denied: Admin privileges required."}), 403

        except Exception as e:
            # Handle errors during token parsing or database lookup
            print(f"Admin auth error: {e}")
            return jsonify({"message": "Authentication failed."}), 401

        return f(*args, **kwargs)

    return decorated_function


# -----------------------------
# Model Loading Function
# -----------------------------
def load_trained_models():
    """Loads all Random Forest models from the disk."""
    global TRAINED_MODELS

    print("\n--- Loading Trained Models ---")
    for target in TARGET_COLUMNS:
        filename = f'{target}_rf_regressor.joblib'
        file_path = os.path.join(MODEL_DIRECTORY, filename)

        try:
            model = joblib.load(file_path)
            TRAINED_MODELS[target] = model
            print(f"✅ Loaded {target} model.")
        except FileNotFoundError:
            print(f"❌ ERROR: Model file not found for {target} at {file_path}")
            TRAINED_MODELS = {}
            break

    if TRAINED_MODELS:
        print("Model loading complete. Ready for forecasting.")
    else:
        print("Model loading failed. Forecasting API will not be available.")


# -----------------------------
# Feature Creation for Time Series
# -----------------------------
def create_forecast_features(data_frame: pd.DataFrame, target_columns_list: List[str]) -> pd.DataFrame:
    """Calculates all time-series features (lags, MAs, diffs) on the historical weekly data."""

    df = data_frame.copy()

    # 1. Create Time Features
    df['week_number'] = df['week'].dt.isocalendar().week.astype(int)
    df['month'] = df['week'].dt.month.astype(int)
    df['quarter'] = df['week'].dt.quarter.astype(int)

    # 2. Create Lag, MA, and Diff Features for each target column
    for column in target_columns_list:
        # Lags
        for lag in [1, 2, 3]:
            df[f'{column}_lag{lag}'] = df[column].shift(lag)

        # Moving Averages (MA) - Standardized short names
        df[f'{column}_ma2'] = df[column].rolling(window=2).mean().shift(1)
        df[f'{column}_ma4'] = df[column].rolling(window=4).mean().shift(1)

        # Differences (Diffs)
        df[f'{column}_diff1'] = df[column].diff(periods=1)
        df[f'{column}_diff2'] = df[column].diff(periods=2)

    required_lag_cols = [f'{col}_lag3' for col in target_columns_list]
    required_ma_cols = [f'{col}_ma4' for col in target_columns_list]

    return df.dropna(subset=required_lag_cols + required_ma_cols).reset_index(drop=True)


# -----------------------------
# Forecasting Core Logic (Recursive Prediction)
# -----------------------------
def forecast_next_n_weeks(
        models: dict,
        weekly_data_frame: pd.DataFrame,
        feature_columns_list: List[str],
        target_columns_list: List[str],
        number_of_weeks: int = 4
) -> pd.DataFrame:
    """Performs recursive, multi-step-ahead forecasting using the last 4 weeks of data."""

    if not models or len(weekly_data_frame) < 4:
        return pd.DataFrame()

    # Get the last 4 rows of the fully featurized historical data
    last_data_targets = weekly_data_frame[target_columns_list].iloc[-4:].copy().reset_index(drop=True)

    # The date of the last known historical week
    last_week_date = weekly_data_frame['week'].iloc[-1]

    future_predictions = []

    for i in range(number_of_weeks):
        next_week = last_week_date + pd.Timedelta(weeks=1)
        last_week_date = next_week  # Update for the next iteration's calculation

        # 1. Create the time-based features for the prediction week
        next_features = {
            'week_number': next_week.isocalendar()[1],
            'month': next_week.month,
            'quarter': next_week.quarter
        }

        # 2. Create the lag, MA, and diff features based on the last 4 calculated target values
        for column in target_columns_list:
            # Lags and Diffs
            for lag in [1, 2, 3]:
                next_features[f'{column}_lag{lag}'] = last_data_targets[column].iloc[-lag]

            next_features[f'{column}_diff1'] = last_data_targets[column].iloc[-1] - last_data_targets[column].iloc[-2]
            next_features[f'{column}_diff2'] = last_data_targets[column].iloc[-1] - last_data_targets[column].iloc[-3]

            # Moving Averages (Standardized short names)
            next_features[f'{column}_ma2'] = last_data_targets[column].iloc[-2:].mean()
            next_features[f'{column}_ma4'] = last_data_targets[column].iloc[-4:].mean()

        # Create the input DataFrame for the model prediction
        next_features_data_frame = pd.DataFrame([next_features])[feature_columns_list]

        # 3. Predict the target values
        prediction_data = {}
        next_week_prediction_data = {'week': next_week.strftime('%Y-%m-%d')}  # Start building the output row

        for target in target_columns_list:
            prediction_value = models[target].predict(next_features_data_frame)[0]
            prediction_data[target] = prediction_value
            next_week_prediction_data[target] = round(prediction_value, 2)

        future_predictions.append(next_week_prediction_data)

        # 4. Append the prediction to `last_data_targets` for the next recursive step
        prediction_data_frame = pd.DataFrame([{key: value for key, value in prediction_data.items()}])
        last_data_targets = pd.concat([last_data_targets, prediction_data_frame], ignore_index=True)
        last_data_targets = last_data_targets.iloc[-4:].reset_index(drop=True)

    return pd.DataFrame(future_predictions)


# -----------------------------
# Forecasting Helper Functions
# -----------------------------
def get_weekly_data_for_forecast(data_frame: pd.DataFrame) -> pd.DataFrame:
    """Aggregates and prepares the DataFrame into the weekly format."""

    data_frame["Period"] = pd.to_datetime(data_frame["Period"])
    data_frame['week'] = data_frame['Period'].dt.to_period('W').apply(lambda record: record.start_time)

    weekly = data_frame.groupby('week').apply(lambda x: pd.Series({
        "expenses": x[x["Type"] == "expense"]["Amount"].sum(),
        "income": x[x["Type"] == "income"]["Amount"].sum(),
        "co2": x[x["Type"] == "expense"]["CO2 Emissions"].sum()
    })).reset_index()

    return weekly


def get_forecast_results(data_frame: pd.DataFrame) -> Dict[str, Any]:
    """Runs the forecast and structures the results for integration."""

    if not TRAINED_MODELS:
        return {"status": "error", "message": "Forecasting models failed to load."}

    # 1. Aggregate to weekly data
    weekly_data = get_weekly_data_for_forecast(data_frame)

    # 2. Create features for historical data
    featurized_data = create_forecast_features(weekly_data, TARGET_COLUMNS)

    if len(featurized_data) < 4:
        return {"status": "error",
                "message": f"Insufficient featurized historical data ({len(featurized_data)} weeks)."}

    try:
        # Pass the fully featurized historical data to the recursive function.
        future_data_frame = forecast_next_n_weeks(
            models=TRAINED_MODELS,
            weekly_data_frame=featurized_data,
            feature_columns_list=FEATURE_COLUMNS,
            target_columns_list=TARGET_COLUMNS,
            number_of_weeks=4
        )

        if future_data_frame.empty:
            return {"status": "error", "message": "Forecasting failed to produce output."}

        # Calculate projected metrics
        monthly_forecast_sum = future_data_frame[TARGET_COLUMNS].sum().round(2)
        projected_profit = monthly_forecast_sum['income'] - monthly_forecast_sum['expenses']

        return {
            "status": "success",
            "forecast_start_week": featurized_data['week'].iloc[-1].strftime('%Y-%m-%d'),
            "monthly_total": {
                "Revenue": monthly_forecast_sum['income'],
                "Expenses": monthly_forecast_sum['expenses'],
                "Profit": projected_profit,
                "CO2": monthly_forecast_sum['co2']
            },
            "weekly_predictions": future_data_frame.to_dict('records'),
        }

    except Exception as error:
        print(f"FATAL FORECASTING ERROR: {error}")
        return {"status": "error", "message": f"Forecasting failed: {str(error)}"}


# -----------------------------
# Core dashboard computation Helper Functions
# -----------------------------

def rolling_total_by_year(data_frame, value_column='Amount'):
    result = {}
    for year, group in data_frame.groupby('Year'):
        monthly = group.groupby('Month')[value_column].sum().cumsum()
        result[year] = monthly.round(2).to_dict()
    return result


def month_over_month_change_by_year(data_frame, value_column='Amount'):
    result = {}
    for year, group in data_frame.groupby('Year'):
        monthly = group.groupby('Month')[value_column].sum()
        percentage_change = monthly.pct_change().fillna(0).mul(100).round(2)
        result[year] = percentage_change.to_dict()
    return result


def detect_percent_spikes_all_years(month_over_month_income, month_over_month_expenses, month_over_month_profit,
                                    month_over_month_co2_change):
    months = ["January", "February", "March", "April", "May", "June",
              "July", "August", "September", "October", "November", "December"]
    anomalies = {}
    count = 1
    for year in month_over_month_income:
        data_map = {
            "Income": month_over_month_income[year],
            "Expenses": month_over_month_expenses.get(year, {}),
            "Profit": month_over_month_profit.get(year, {}),
            "CO2": month_over_month_co2_change.get(year, {})
        }
        for category, values in data_map.items():
            for month_index, value in values.items():
                if value > 30 or value < -30:  # Threshold for anomaly detection
                    anomalies[f"anomaly{count}"] = {
                        "Year": year,
                        "Type": category,
                        "Percent": f"{'+' if value > 0 else ''}{value}%",
                        "Month": months[month_index - 1]
                    }
                    count += 1
    return anomalies


# -----------------------------
# Core dashboard computation Function
# -----------------------------

def compute_dashboard(data_frame, upload_time):
    """Computes all the standard analytics for the dashboard."""

    if 'Type' in data_frame.columns:
        data_frame['Type'] = data_frame['Type'].str.lower()

    data_frame['Amount'] = pd.to_numeric(data_frame['Amount'], errors='coerce')
    data_frame.dropna(subset=['Amount'], inplace=True)

    try:
        data_frame['Period'] = pd.to_datetime(data_frame['Period'], errors='coerce')
        data_frame.dropna(subset=['Period'], inplace=True)
    except Exception as e:
        raise ValueError(f"Date conversion failed for 'Period' column: {e}")

    data_frame['Year'] = data_frame['Period'].dt.year.astype(int)
    data_frame['Month'] = data_frame['Period'].dt.month.astype(int)
    data_frame['Quarter'] = data_frame['Period'].dt.quarter.astype(int)

    new_departments = {
        'Category': {
            'Food & Drink': 'Business Meals & Hospitality',
            'Utilities': 'Energy & Utilities',
            'Rent': 'Facilities & Real Estate',
            'Investment': 'Capital Investment',
            'Shopping': 'Procurement & Supplies',
            'Other': 'General & Miscellaneous Operations',
            'Entertainment': 'Marketing & Corporate Events',
            'Health & Fitness': 'Employee Wellbeing & Benefits',
            'Salary': 'Payroll & Human Resources',
            'Travel': 'Business Travel & Logistics'
        }
    }
    data_frame = data_frame.replace(new_departments).copy()

    coefficients = {
        "Energy & Utilities": 0.00023,
        "Facilities & Real Estate": 0.00015,
        "Business Travel & Logistics": 0.00045,
        "Procurement & Supplies": 0.00030,
        "Business Meals & Hospitality": 0.00020,
        "Marketing & Corporate Events": 0.00025,
        "Employee Wellbeing & Benefits": 0.00005,
        "General & Miscellaneous Operations": 0.0,
        "Capital Investment": 0.0,
        "Payroll & Human Resources": 0.0
    }
    data_frame['CO2 Emissions'] = data_frame['Category'].map(coefficients) * data_frame['Amount']

    income_data_frame = data_frame[data_frame['Type'] == "income"].copy()
    expense_data_frame = data_frame[data_frame['Type'] == "expense"].copy()

    total_expenses = expense_data_frame['Amount'].sum()
    total_income = income_data_frame['Amount'].sum()
    total_profit = total_income - total_expenses
    total_co2 = expense_data_frame['CO2 Emissions'].sum()

    department_expense_percentage = expense_data_frame.groupby('Category')['Amount'].sum().sort_values(
        ascending=False).to_dict()

    expense_per_year = expense_data_frame.groupby('Year')['Amount'].sum().to_dict()
    income_per_year = income_data_frame.groupby('Year')['Amount'].sum().to_dict()

    expense_rolling_total = rolling_total_by_year(expense_data_frame)
    income_rolling_total = rolling_total_by_year(income_data_frame)
    co2_rolling_total = rolling_total_by_year(expense_data_frame, 'CO2 Emissions')

    co2_emissions_per_month = expense_data_frame.groupby(['Year', 'Month'])['CO2 Emissions'].sum().unstack(
        fill_value=0).to_dict()

    month_over_month_expense_change = month_over_month_change_by_year(expense_data_frame)
    month_over_month_income_change = month_over_month_change_by_year(income_data_frame)

    month_over_month_profit_change = {}
    for year in month_over_month_income_change:
        if year in month_over_month_expense_change:
            all_months = set(month_over_month_income_change[year].keys()) | set(
                month_over_month_expense_change[year].keys())
            month_over_month_profit_change[year] = {
                month: month_over_month_income_change[year].get(month, 0) - month_over_month_expense_change[year].get(
                    month, 0)
                for month in all_months
            }

    co2_change = month_over_month_change_by_year(expense_data_frame, 'CO2 Emissions')

    detected_anomalies = detect_percent_spikes_all_years(month_over_month_income_change,
                                                         month_over_month_expense_change,
                                                         month_over_month_profit_change,
                                                         co2_change)

    top_expenses = dict(
        list(expense_data_frame.groupby('Category')['Amount'].sum().sort_values(ascending=False).head(3).items()))
    top_co2 = dict(
        list(expense_data_frame.groupby('Category')['CO2 Emissions'].sum().sort_values(ascending=False).head(
            3).items()))

    report_json = {
        "UploadTime": upload_time,
        "Total": {
            "Revenue": total_income,
            "Expenses": total_expenses,
            "Profit": total_profit,
            "CO2": total_co2
        },
        "DepartmentExpensePercentage": department_expense_percentage,
        "ExpensePerYear": expense_per_year,
        "IncomePerYear": income_per_year,
        "ExpenseRollingTotal": expense_rolling_total,
        "IncomeRollingTotal": income_rolling_total,
        "CO2_RollingTotal": co2_rolling_total,
        "CO2EmissionsPerMonth": co2_emissions_per_month,
        "MonthOverMonthChanges": {
            "Income": month_over_month_income_change,
            "Expenses": month_over_month_expense_change,
            "Profit": month_over_month_profit_change,
            "CO2_Change": co2_change
        },
        "Anomalies": detected_anomalies,
        "TopDepartments": {
            "Expenses": top_expenses,
            "CO2_Emissions": top_co2
        },
        "StartTime": str(data_frame['Period'].min()),
        "EndTime": str(data_frame['Period'].max()),
    }

    return report_json, data_frame


# -----------------------------
# HTML Page Routes (Chart Navigation)
# -----------------------------

@application.route("/", endpoint='index')
def index(): return render_template("index.html")


@application.route("/login.html")
def login_page(): return render_template("login.html")


@application.route("/admin")
def admin_page(): return render_template("Admin.html")


@application.route("/upload", endpoint='upload_page')
def upload_page(): return render_template("upload.html")


@application.route("/categories", endpoint='categories_page')
def categories_page(): return render_template("Prediction.html")


@application.route("/contact", endpoint='contact_page')
def contact_page(): return render_template("Contact.html")


@application.route("/income.html")
def income_page(): return render_template("Income.html")


@application.route("/anomalies.html")
def anomalies_page(): return render_template("Anomalies.html")


@application.route("/income/barchart")
def income_bar_chart(): return render_template("BarChart.html")


@application.route("/income/barline")
def income_bar_line(): return render_template("BarLine.html")


@application.route("/income/linechart1")
def income_line_chart1(): return render_template("LineChart1.html")


@application.route("/expense/linechart")
def expense_line_chart(): return render_template("LineChart.html")


@application.route('/predictions/co2', endpoint='co2_prediction_page')
def co2_prediction_page(): return render_template('Co2Pred.html')


@application.route('/predictions/expenses', endpoint='expenses_prediction_page')
def expenses_prediction_page(): return render_template('ExpensesPred.html')


@application.route('/predictions/income', endpoint='income_prediction_page')
def income_prediction_page(): return render_template('IncomePred.html')


@application.route("/anomalies/expenses_heatmap")
def expenses_heatmap_page(): return render_template("Expenses_heatmap.html")


@application.route("/anomalies/income_heatmap")
def income_heatmap_page(): return render_template("Income_heatmap.html")


@application.route("/charts/<chart_name>")
def chart_page(chart_name):
    template_name = chart_name if chart_name.lower().endswith('.html') else f"{chart_name.lower()}.html"
    return render_template(template_name)


# -----------------------------
# API Routes for Authentication
# -----------------------------
@application.route("/api/signup", methods=["POST"])
def api_signup():
    if mongo_client is None or users_collection is None:
        return jsonify({"message": "Database service unavailable."}), 503
    try:
        data = request.get_json()
        email = data.get('signupEmail')
        password = data.get('signupPassword')
        if users_collection.find_one({"email": email}):
            return jsonify({"message": "Email already registered."}), 409
        hashed_password = generate_password_hash(password, method='pbkdf2:sha256')
        new_user = {
            "email": email,
            "username": email.split('@')[0],
            "first_name": data.get('firstName'),
            "last_name": data.get('lastName'),
            "password_hash": hashed_password,
            "role": "user",
            "created_at": datetime.now(UTC)
        }
        users_collection.insert_one(new_user)
        return jsonify({"message": "Account created successfully."}), 201
    except Exception as error:
        return jsonify({"message": "An internal error occurred."}), 500


@application.route("/api/login", methods=["POST"])
def api_login():
    if mongo_client is None or users_collection is None:
        return jsonify({"message": "Database service unavailable."}), 503
    try:
        data = request.get_json()
        username_or_email = data.get('username')
        password = data.get('password')
        user = users_collection.find_one({"$or": [{"username": username_or_email}, {"email": username_or_email}]})
        if user and check_password_hash(str(user.get('password_hash')), password):
            token = f"auth-token-{user['_id']}"
            return jsonify({"token": token, "role": user.get('role', 'user'), "message": "Login successful"}), 200
        return jsonify({"message": "Invalid credentials."}), 401
    except Exception as error:
        return jsonify({"message": "An internal error occurred."}), 500


# -----------------------------
# API Routes for Admin Management
# -----------------------------

@application.route("/api/admin/users", methods=["GET"])
@admin_required
def get_all_users():
    if mongo_client is None or users_collection is None:
        return jsonify({"message": "Database service unavailable."}), 503
    try:
        users_cursor = users_collection.find({}, {"password_hash": 0})
        users_list = []
        for user in users_cursor:
            users_list.append({
                "id": str(user.pop('_id')),
                "email": user.get('email'),
                "first_name": user.get('first_name', ''),
                "last_name": user.get('last_name', ''),
                "role": user.get('role', 'user')
            })
        return jsonify(users_list), 200
    except Exception:
        return jsonify({"message": "An internal error occurred."}), 500


@application.route("/api/admin/users/<user_id>/role", methods=["PATCH"])
@admin_required
def update_user_role(user_id):
    try:
        data = request.get_json()
        new_role = data.get('role')
        if new_role not in ['user', 'admin', 'data_analyst']:
            return jsonify({"message": "Invalid role value."}), 400
        result = users_collection.update_one({"_id": ObjectId(user_id)}, {"$set": {"role": new_role}})
        if result.modified_count == 0:
            return jsonify({"message": "User not found or role unchanged."}), 404
        return jsonify({"message": "User role updated successfully."}), 200
    except Exception:
        return jsonify({"message": "An internal error occurred."}), 500


@application.route("/api/admin/users/<user_id>", methods=["DELETE"])
@admin_required
def delete_user(user_id):
    try:
        result = users_collection.delete_one({"_id": ObjectId(user_id)})
        if result.deleted_count == 0:
            return jsonify({"message": "User not found."}), 404
        return jsonify({"message": "User deleted successfully."}), 200
    except Exception:
        return jsonify({"message": "An internal error occurred."}), 500


# -----------------------------
# Data Processing and API Routes
# -----------------------------

@application.route("/upload-csv", methods=["POST"])
def upload_json():
    """Processes data and INSERTS A NEW document into MongoDB (History)."""
    global DATA_REPORT

    payload = request.get_json(silent=True)
    if not payload or 'rows' not in payload:
        return jsonify({"error": "Invalid payload"}), 400

    rows = payload['rows']
    try:
        data_frame = pd.DataFrame(rows)
        data_frame['Amount'] = pd.to_numeric(data_frame['Amount'], errors='coerce')
        data_frame.dropna(subset=['Amount'], inplace=True)

        data_frame.to_csv(LATEST_FILE, index=False)
        upload_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # 2. Compute Dashboard & Forecast
        DATA_REPORT_JSON, cleaned_data_frame = compute_dashboard(data_frame.copy(), upload_time=upload_time)
        DATA_REPORT = DATA_REPORT_JSON
        forecast_results = get_forecast_results(cleaned_data_frame)
        DATA_REPORT["Forecast"] = forecast_results

        # 3. Save JSON report locally
        with open(REPORT_JSON, "w") as file:
            json.dump(DATA_REPORT, file, indent=4)

        # 4. MONGODB INSERT (Fix: No hardcoded _id, use insert_one)
        if mongo_client is not None and analysis_collection is not None:
            mongo_document = json.loads(json.dumps(DATA_REPORT))
            analysis_collection.insert_one(mongo_document)

        return jsonify({"status": "success", "rows_received": len(cleaned_data_frame), "upload_time": upload_time})

    except Exception as error:
        print(f"FATAL PROCESSING ERROR: {error}")
        return jsonify({"error": str(error)}), 500


@application.route("/api/chart-data", methods=["GET"])
def get_chart_data():
    """Returns the LATEST dashboard report from MongoDB or memory."""
    global DATA_REPORT
    report = None

    # Load from MongoDB - SORT BY LATEST UPLOAD
    if mongo_client is not None and analysis_collection is not None:
        try:
            # Sort by UploadTime descending to get the most recent report
            mongo_document_raw = analysis_collection.find_one(sort=[("UploadTime", -1)])
            if mongo_document_raw:
                report = cast(Dict[str, Any], mongo_document_raw)
                report.pop('_id', None)
                DATA_REPORT = report
        except Exception as mongo_error:
            print(f"Error fetching from MongoDB Atlas: {mongo_error}")

    # Fallback to global/file
    if not report:
        report = DATA_REPORT

    if not report and os.path.exists(REPORT_JSON):
        with open(REPORT_JSON, "r") as file:
            report = json.load(file)

    if not report:
        return jsonify({"error": "No analytics data report found."}), 404

    requested_type = request.args.get('type')
    if requested_type == 'expenses_heatmap':
        heatmap_data = report.get('MonthOverMonthChanges', {}).get('Expenses')
        return jsonify({"expenses_heatmap": heatmap_data})

    return jsonify(report)


@application.route("/api/forecast", methods=["GET"])
def get_forecast():
    """Returns the forecast from the LATEST report in the database."""
    report = None
    if mongo_client is not None and analysis_collection is not None:
        mongo_document_raw = analysis_collection.find_one(sort=[("UploadTime", -1)])
        if mongo_document_raw:
            report = mongo_document_raw

    if not report:
        return jsonify({"error": "No forecast data found."}), 404

    forecast_data = report.get("Forecast")
    if forecast_data and forecast_data.get("status") == "error":
        return jsonify({"error": forecast_data.get("message")}), 400

    return jsonify(forecast_data)


# -----------------------------
# Main Execution
# -----------------------------
if __name__ == "__main__":
    load_trained_models()
    port = int(os.environ.get("PORT", 5000))
    application.run(host='0.0.0.0', port=port, debug=True)