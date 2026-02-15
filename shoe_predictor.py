"""
StockX Shoe Price Prediction & Strategy Optimizer
Complete pipeline: Data collection → Processing → ML → Strategy optimization
Now includes historical price data (3m, 12m) for better predictions
"""

import requests
from bs4 import BeautifulSoup
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import time
import json
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.preprocessing import StandardScaler, LabelEncoder
from sklearn.metrics import mean_absolute_error, r2_score
import matplotlib.pyplot as plt
import seaborn as sns
import os

# ============================================================================
# PART 1: DATA COLLECTION - Multiple Methods
# ============================================================================

class DataCollector:
    """
    Unified data collection interface supporting multiple sources
    """
    
    @staticmethod
    def load_from_csv(filepath):
        """Load data from CSV file"""
        print(f"Loading data from {filepath}...")
        df = pd.read_csv(filepath)
        print(f"✓ Loaded {len(df)} shoes")
        return df
    
    @staticmethod
    def load_from_selenium_output(filepath='stockx_selenium_data.csv'):
        """Load data scraped via Selenium"""
        if os.path.exists(filepath):
            return DataCollector.load_from_csv(filepath)
        else:
            print(f"❌ File not found: {filepath}")
            print("Run the Selenium scraper first!")
            return None
    
    @staticmethod
    def generate_sample_data(n_samples=500, seed=42):
        """Generate realistic sample data for testing"""
        print(f"Generating {n_samples} sample shoes...")
        np.random.seed(seed)
        
        brands = ['Nike', 'Adidas', 'Jordan', 'New Balance']
        models = ['Dunk Low', 'Jordan 1', 'Yeezy 350', '2002R', 'Air Max']
        colorways = ['Black/White', 'Chicago', 'Bred', 'Triple White', 'Navy']
        
        df_raw = pd.DataFrame({
            'brand': np.random.choice(brands, n_samples),
            'model': [f"{np.random.choice(models)} {np.random.choice(colorways)}" for _ in range(n_samples)],
            'retail_price': np.random.uniform(80, 250, n_samples),
            'release_date': pd.date_range(end='2024-12-31', periods=n_samples),
            'total_sales': np.random.randint(100, 10000, n_samples),
            'is_collab': np.random.choice([0, 1], n_samples, p=[0.7, 0.3])
        })
        
        # Simulate realistic resale prices
        df_raw['last_sale'] = df_raw.apply(
            lambda x: x['retail_price'] * (1 + np.random.uniform(0.1, 2.0) if x['is_collab'] 
                     else np.random.uniform(-0.1, 0.5)),
            axis=1
        )
        
        # Add additional fields including historical data
        df_raw['current_ask'] = df_raw['last_sale'] * np.random.uniform(1.0, 1.1, n_samples)
        df_raw['current_bid'] = df_raw['last_sale'] * np.random.uniform(0.9, 1.0, n_samples)
        df_raw['colorway'] = [np.random.choice(colorways) for _ in range(n_samples)]
        
        # Simulate historical data (3 months and 12 months)
        df_raw['min_price_3m'] = df_raw['last_sale'] * np.random.uniform(0.7, 0.9, n_samples)
        df_raw['max_price_3m'] = df_raw['last_sale'] * np.random.uniform(1.1, 1.3, n_samples)
        df_raw['avg_price_3m'] = (df_raw['min_price_3m'] + df_raw['max_price_3m']) / 2
        df_raw['sales_3m'] = np.random.randint(50, 1000, n_samples)
        
        df_raw['min_price_12m'] = df_raw['last_sale'] * np.random.uniform(0.5, 0.8, n_samples)
        df_raw['max_price_12m'] = df_raw['last_sale'] * np.random.uniform(1.2, 1.8, n_samples)
        df_raw['volatility_pct'] = np.random.uniform(1, 50, n_samples)
        df_raw['price_premium_pct'] = ((df_raw['last_sale'] - df_raw['retail_price']) / df_raw['retail_price'] * 100)
        
        print(f"✓ Generated {len(df_raw)} shoes with historical data")
        return df_raw
    
    @staticmethod
    def auto_load_data():
        """
        Automatically load data from the best available source
        Priority: Selenium CSV > Manual CSV > Sample data
        """
        print("=== AUTO-LOADING DATA ===\n")
        
        # Try Selenium output first
        if os.path.exists('stockx_selenium_data.csv'):
            print("Found Selenium scraped data!")
            return DataCollector.load_from_selenium_output()
        
        # Try any CSV in directory
        csv_files = [f for f in os.listdir('.') if f.endswith('.csv') and 'stockx' in f.lower()]
        if csv_files:
            print(f"Found CSV file: {csv_files[0]}")
            return DataCollector.load_from_csv(csv_files[0])
        
        # Fallback to sample data
        print("No real data found. Using sample data for demonstration.")
        print("To use real data, run the Selenium scraper first!\n")
        return DataCollector.generate_sample_data()

# ============================================================================
# PART 2: DATA PROCESSING & FEATURE ENGINEERING
# ============================================================================

class ShoeDataProcessor:
    """Process and engineer features from raw shoe data"""
    
    def __init__(self):
        self.brand_encoder = LabelEncoder()
        self.scaler = StandardScaler()
        
    def process_data(self, df):
        """Main processing pipeline"""
        df = df.copy()
        
        print("\nProcessing data...")
        
        # Clean data
        df = self._clean_data(df)
        print(f"  ✓ Cleaned data: {len(df)} shoes remain")
        
        # Engineer features
        df = self._engineer_features(df)
        print(f"  ✓ Engineered features")
        
        # Remove outliers
        df = self._remove_outliers(df, 'last_sale')
        print(f"  ✓ Removed outliers: {len(df)} shoes final")
        
        return df
    
    def _clean_data(self, df):
        """Clean and validate data"""
        # Drop rows with missing critical values
        df = df.dropna(subset=['retail_price', 'last_sale'])
        
        # Remove unrealistic prices
        df = df[(df['retail_price'] > 0) & (df['retail_price'] < 10000)]
        df = df[(df['last_sale'] > 0) & (df['last_sale'] < 50000)]
        
        return df
    
    def _engineer_features(self, df):
        """Create additional features from scraped data"""
        
        # Time-based features
        if 'release_date' in df.columns:
            df['release_date'] = pd.to_datetime(df['release_date'], errors='coerce')
            df['days_since_release'] = (pd.Timestamp.now() - df['release_date']).dt.days
            df['release_year'] = df['release_date'].dt.year
            df['release_month'] = df['release_date'].dt.month
            df['release_quarter'] = df['release_date'].dt.quarter
        
        # Current price features
        df['price_premium_pct'] = ((df['last_sale'] - df['retail_price']) / df['retail_price'] * 100)
        df['price_ratio'] = df['last_sale'] / df['retail_price']
        
        # Historical price trends (3 months)
        if 'min_price_3m' in df.columns and 'max_price_3m' in df.columns:
            df['price_range_3m'] = df['max_price_3m'] - df['min_price_3m']
            df['price_trend_3m'] = (df['last_sale'] - df['avg_price_3m']) / df['avg_price_3m'] * 100 if 'avg_price_3m' in df.columns else 0
            print(f"  ✓ Found 3-month historical data")
        
        # Historical price trends (12 months)
        if 'min_price_12m' in df.columns and 'max_price_12m' in df.columns:
            df['price_range_12m'] = df['max_price_12m'] - df['min_price_12m']
            df['long_term_trend'] = (df['last_sale'] - df['min_price_12m']) / (df['max_price_12m'] - df['min_price_12m'])
            print(f"  ✓ Found 12-month historical data")
        
        # Demand indicators
        if 'sales_3m' in df.columns:
            df['demand_score'] = df['sales_3m'] / df['sales_3m'].max()  # Normalized demand
            df['is_high_demand'] = (df['sales_3m'] > df['sales_3m'].quantile(0.75)).astype(int)
            print(f"  ✓ Calculated demand metrics")
        
        # Market stability
        if 'volatility_pct' in df.columns:
            df['is_stable'] = (df['volatility_pct'] < 10).astype(int)  # Low volatility = stable
            print(f"  ✓ Calculated stability metrics")
        
        # Brand features
        if 'brand' in df.columns:
            df['brand_encoded'] = self.brand_encoder.fit_transform(df['brand'].fillna('Unknown'))
            df['is_nike'] = df['brand'].str.contains('Nike', case=False, na=False).astype(int)
            df['is_jordan'] = df['brand'].str.contains('Jordan', case=False, na=False).astype(int)
            df['is_adidas'] = df['brand'].str.contains('Adidas', case=False, na=False).astype(int)
        
        # Hype features
        if 'total_sales' in df.columns:
            df['is_limited'] = (df['total_sales'] < df['total_sales'].quantile(0.25)).astype(int)
        elif 'sales_3m' in df.columns:
            df['total_sales'] = df['sales_3m'] * 4  # Estimate annual from 3-month
            df['is_limited'] = (df['total_sales'] < df['total_sales'].quantile(0.25)).astype(int)
        else:
            df['is_limited'] = 0
            df['total_sales'] = 5000
        
        # Collaboration detection
        if 'is_collab' not in df.columns and 'model' in df.columns:
            collab_keywords = ['off-white', 'travis scott', 'yeezy', 'supreme', 'union', 
                             'fragment', 'sacai', 'comme des', 'sb dunk']
            df['is_collab'] = df['model'].str.lower().apply(
                lambda x: any(kw in str(x) for kw in collab_keywords)
            ).astype(int)
        elif 'is_collab' in df.columns:
            df['is_collab'] = df['is_collab'].astype(int)
        else:
            df['is_collab'] = 0
        
        return df
    
    def _remove_outliers(self, df, column, n_std=3):
        """Remove outliers using standard deviation method"""
        mean = df[column].mean()
        std = df[column].std()
        df = df[np.abs(df[column] - mean) <= (n_std * std)]
        return df

# ============================================================================
# PART 3: MACHINE LEARNING MODELS
# ============================================================================

class ShoePricePredictor:
    """ML model for predicting shoe resale prices using historical data"""
    
    def __init__(self):
        self.model = None
        self.scaler = StandardScaler()
        self.feature_columns = None
        self.feature_importance = None
        
    def train(self, df, target='last_sale'):
        """Train the prediction model with all available features"""
        
        # Select features - prioritize historical data
        feature_cols = [
            # Current market data
            'retail_price', 'current_ask', 'current_bid',
            
            # Time features
            'days_since_release', 'release_year', 'release_month', 'release_quarter',
            
            # Brand features
            'brand_encoded', 'is_nike', 'is_jordan', 'is_adidas',
            
            # Hype features
            'is_limited', 'is_collab',
            
            # Demand features
            'total_sales', 'sales_3m', 'demand_score', 'is_high_demand',
            
            # Historical price features (3 months)
            'min_price_3m', 'max_price_3m', 'avg_price_3m', 'price_range_3m', 'price_trend_3m',
            
            # Historical price features (12 months)
            'min_price_12m', 'max_price_12m', 'price_range_12m', 'long_term_trend',
            
            # Stability features
            'volatility_pct', 'is_stable', 'price_premium_pct'
        ]
        
        # Filter available features
        self.feature_columns = [col for col in feature_cols if col in df.columns]
        
        print(f"\n✓ Using {len(self.feature_columns)} features for training")
        
        # Check for historical data
        historical_features = [col for col in self.feature_columns if '3m' in col or '12m' in col or 'volatility' in col]
        if historical_features:
            print(f"✓ Historical features detected: {len(historical_features)}")
        else:
            print("⚠ No historical features found - predictions may be less accurate")
        
        X = df[self.feature_columns].fillna(0)
        y = df[target]
        
        # Train-test split
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42
        )
        
        # Scale features
        X_train_scaled = self.scaler.fit_transform(X_train)
        X_test_scaled = self.scaler.transform(X_test)
        
        # Train model - using Gradient Boosting for better performance
        print("\nTraining ML model...")
        self.model = GradientBoostingRegressor(
            n_estimators=200,
            learning_rate=0.1,
            max_depth=5,
            random_state=42
        )
        
        self.model.fit(X_train_scaled, y_train)
        
        # Evaluate
        train_pred = self.model.predict(X_train_scaled)
        test_pred = self.model.predict(X_test_scaled)
        
        print("\n=== Model Performance ===")
        print(f"Train MAE: ${mean_absolute_error(y_train, train_pred):.2f}")
        print(f"Test MAE: ${mean_absolute_error(y_test, test_pred):.2f}")
        print(f"Train R²: {r2_score(y_train, train_pred):.3f}")
        print(f"Test R²: {r2_score(y_test, test_pred):.3f}")
        
        # Feature importance
        self.feature_importance = pd.DataFrame({
            'feature': self.feature_columns,
            'importance': self.model.feature_importances_
        }).sort_values('importance', ascending=False)
        
        print("\n=== Top 15 Most Important Features ===")
        print(self.feature_importance.head(15))
        
        return X_test, y_test, test_pred
    
    def predict(self, features_dict):
        """Predict price for new shoe"""
        # Create dataframe from features
        df = pd.DataFrame([features_dict])
        
        # Ensure all required features exist
        for col in self.feature_columns:
            if col not in df.columns:
                df[col] = 0
        
        X = df[self.feature_columns]
        X_scaled = self.scaler.transform(X)
        
        prediction = self.model.predict(X_scaled)[0]
        return prediction

# ============================================================================
# PART 4: SCENARIO ANALYSIS & OPTIMIZATION
# ============================================================================

class Nike2026StrategyOptimizer:
    """Optimize Nike's 2026 release strategy using ML predictions"""
    
    def __init__(self, predictor):
        self.predictor = predictor
        
    def analyze_scenario(self, scenario):
        """Analyze a single release scenario"""
        predicted_resale = self.predictor.predict(scenario)
        
        # Calculate metrics
        retail_revenue = scenario['retail_price']
        resale_value = predicted_resale
        hype_score = (resale_value - scenario['retail_price']) / scenario['retail_price']
        
        return {
            'scenario': scenario,
            'predicted_resale': resale_value,
            'retail_revenue': retail_revenue,
            'hype_score': hype_score,
            'price_premium_pct': hype_score * 100
        }
    
    def optimize_strategy(self, base_scenario, vary_params):
        """Test multiple scenarios by varying parameters"""
        results = []
        
        # Generate all combinations
        param_names = list(vary_params.keys())
        param_values = list(vary_params.values())
        
        from itertools import product
        for combo in product(*param_values):
            scenario = base_scenario.copy()
            
            # Update with current combination
            for param, value in zip(param_names, combo):
                scenario[param] = value
            
            result = self.analyze_scenario(scenario)
            results.append(result)
        
        # Convert to dataframe for analysis
        df_results = pd.DataFrame([
            {**r['scenario'], **{k: v for k, v in r.items() if k != 'scenario'}}
            for r in results
        ])
        
        return df_results
    
    def find_optimal_strategy(self, df_results, objective='hype_score'):
        """Find the best strategy based on objective"""
        optimal = df_results.loc[df_results[objective].idxmax()]
        
        print(f"\n=== Optimal Strategy (Max {objective}) ===")
        print(f"Predicted Resale Price: ${optimal['predicted_resale']:.2f}")
        print(f"Retail Price: ${optimal['retail_price']:.2f}")
        print(f"Hype Score: {optimal['hype_score']:.2f}")
        print(f"Price Premium: {optimal['price_premium_pct']:.1f}%")
        print("\nKey Parameters:")
        important_params = ['retail_price', 'is_collab', 'release_month', 'total_sales', 'volatility_pct']
        for param in important_params:
            if param in optimal.index:
                print(f"  {param}: {optimal[param]}")
        
        return optimal

# ============================================================================
# PART 5: MAIN PIPELINE
# ============================================================================

def main():
    """Complete pipeline from data collection to optimization"""
    
    print("=" * 70)
    print("SHOE PRICE PREDICTION & STRATEGY OPTIMIZER")
    print("With Historical Data Analysis (3m & 12m)")
    print("=" * 70)
    
    # STEP 1: Load data from best available source
    print("\n[STEP 1] DATA COLLECTION")
    print("-" * 70)
    
    df_raw = DataCollector.auto_load_data()
    
    if df_raw is None or len(df_raw) == 0:
        print("❌ No data available. Exiting.")
        return
    
    print(f"\nData preview:")
    print(df_raw.head())
    print(f"\nColumns available: {list(df_raw.columns)}")
    
    # STEP 2: Process data
    print("\n[STEP 2] DATA PROCESSING")
    print("-" * 70)
    
    processor = ShoeDataProcessor()
    df_processed = processor.process_data(df_raw)
    
    # STEP 3: Train model
    print("\n[STEP 3] MODEL TRAINING")
    print("-" * 70)
    
    predictor = ShoePricePredictor()
    X_test, y_test, y_pred = predictor.train(df_processed)
    
    # STEP 4: Strategy optimization
    print("\n" + "=" * 70)
    print("[STEP 4] NIKE 2026 STRATEGY OPTIMIZATION")
    print("=" * 70)
    
    optimizer = Nike2026StrategyOptimizer(predictor)
    
    # Base scenario for Nike 2026 release - include historical expectations
    base_scenario = {
        'retail_price': 180,
        'current_ask': 200,
        'current_bid': 170,
        'days_since_release': 0,
        'release_year': 2026,
        'release_month': 6,
        'release_quarter': 2,
        'brand_encoded': 0,
        'is_nike': 1,
        'is_jordan': 0,
        'is_adidas': 0,
        'is_limited': 0,
        'is_collab': 1,
        'total_sales': 5000,
        'sales_3m': 400,
        'demand_score': 0.5,
        'is_high_demand': 0,
        # Historical data expectations (based on similar releases)
        'min_price_3m': 150,
        'max_price_3m': 250,
        'avg_price_3m': 180,
        'price_range_3m': 100,
        'price_trend_3m': 0,
        'min_price_12m': 120,
        'max_price_12m': 300,
        'price_range_12m': 180,
        'long_term_trend': 0.5,
        'volatility_pct': 15,
        'is_stable': 0,
        'price_premium_pct': 0
    }
    
    # Test different strategies
    print("\nTesting different release strategies...\n")
    
    strategies = optimizer.optimize_strategy(
        base_scenario,
        vary_params={
            'retail_price': [150, 180, 220, 250],
            'is_collab': [0, 1],
            'release_month': [3, 6, 9, 12],
            'total_sales': [1000, 5000, 10000],
            'volatility_pct': [5, 15, 30]  # Expected market stability
        }
    )
    
    # Find optimal strategy
    optimal = optimizer.find_optimal_strategy(strategies, objective='hype_score')
    
    # Additional analysis
    print("\n" + "=" * 70)
    print("STRATEGY INSIGHTS")
    print("=" * 70)
    
    print(f"\nAverage predicted resale: ${strategies['predicted_resale'].mean():.2f}")
    print(f"Best case resale: ${strategies['predicted_resale'].max():.2f}")
    print(f"Worst case resale: ${strategies['predicted_resale'].min():.2f}")
    
    print("\n=== KEY RECOMMENDATIONS ===")
    
    print("\n1. Collaboration Impact:")
    collab_boost = strategies[strategies['is_collab']==1]['hype_score'].mean() - \
                   strategies[strategies['is_collab']==0]['hype_score'].mean()
    print(f"   Collaborations add +{collab_boost*100:.1f}% hype score")
    print(f"   Average resale with collab: ${strategies[strategies['is_collab']==1]['predicted_resale'].mean():.2f}")
    print(f"   Average resale without collab: ${strategies[strategies['is_collab']==0]['predicted_resale'].mean():.2f}")
    
    print("\n2. Best Release Timing:")
    monthly_avg = strategies.groupby('release_month')['hype_score'].mean()
    best_month = monthly_avg.idxmax()
    months = {3: 'March (Q1)', 6: 'June (Q2)', 9: 'September (Q3)', 12: 'December (Q4)'}
    print(f"   Optimal month: {months.get(best_month, best_month)}")
    print(f"   Hype score: {monthly_avg[best_month]:.2f}")
    
    print("\n3. Scarcity Strategy:")
    scarcity_analysis = strategies.groupby('total_sales').agg({
        'hype_score': 'mean',
        'predicted_resale': 'mean'
    })
    print(scarcity_analysis)
    
    print("\n4. Market Volatility Impact:")
    if 'volatility_pct' in strategies.columns:
        volatility_analysis = strategies.groupby('volatility_pct').agg({
            'hype_score': 'mean',
            'predicted_resale': 'mean'
        })
        print(volatility_analysis)
    
    print("\n5. Price Point Analysis:")
    price_analysis = strategies.groupby('retail_price').agg({
        'hype_score': 'mean',
        'predicted_resale': 'mean'
    })
    print(price_analysis)
    
    # Save results
    strategies.to_csv('nike_2026_strategies.csv', index=False)
    print("\n✓ Full strategy analysis saved to: nike_2026_strategies.csv")
    
    print("\n" + "=" * 70)
    print("ANALYSIS COMPLETE!")
    print("=" * 70)
    print("\nNext steps:")
    print("1. Review nike_2026_strategies.csv for detailed scenarios")
    print("2. Run Selenium scraper for more real data")
    print("3. Refine strategy based on market insights")

if __name__ == "__main__":
    main()