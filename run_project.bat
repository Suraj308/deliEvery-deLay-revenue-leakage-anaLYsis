@echo off
setlocal

echo Step 1: Install Python dependencies
python -m pip install -r requirements.txt

if not exist data\raw\olist_orders_dataset.csv (
  echo.
  echo Missing raw Olist CSVs. Download the 9 files from:
  echo https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce
  echo Place them in data\raw\ and run this script again.
  exit /b 1
)

echo Step 2: Build dashboard/model datasets
python python\pipeline.py --data-dir data\raw --output-dir outputs

if errorlevel 1 exit /b 1

echo Step 3: Train late-delivery risk models
python python\train_risk_model.py --input outputs\model\order_risk_features.csv --output-dir outputs\model

if errorlevel 1 exit /b 1

echo Step 4: Run seller intervention simulation
python python\revenue_recovery_simulation.py --analysis outputs\dashboard\analysis_bundle.pkl --output-dir outputs\dashboard

echo.
echo Project run complete. Open dashboard\power_bi_build_guide.md for Power BI.
