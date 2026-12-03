"""
train_model.py
Trains a Random Forest classifier that predicts whether a CI/CD build
will succeed (1) or fail (0), and saves it as model.pkl.

Run on your machine (NOT inside the container):
    python train_model.py
"""
import joblib
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import train_test_split

DATA_PATH = "data/cicd_build_training_dataset.csv"
MODEL_PATH = "model.pkl"

# Input features only. build_id is just an identifier and build_status is the target.
FEATURES = [
    "changed_files",
    "build_duration",
    "previous_test_failures",
    "dependency_changes",
    "previous_build_errors",
]
TARGET = "build_status"

# 1. Load data
df = pd.read_csv(DATA_PATH)
print(f"Loaded {len(df)} rows")
print("Class balance:\n", df[TARGET].value_counts(), "\n")

X = df[FEATURES]
y = df[TARGET]

# 2. Hold out 20% of the data to check how well the model generalises
X_train, X_val, y_train, y_val = train_test_split(
    X, y, test_size=0.2, random_state=42, stratify=y
)

# 3. Train the Random Forest
model = RandomForestClassifier(n_estimators=200, max_depth=8, random_state=42)
model.fit(X_train, y_train)

# 4. Evaluate on the held-out data
y_pred = model.predict(X_val)
print(f"Validation accuracy: {accuracy_score(y_val, y_pred):.3f}")
print("Confusion matrix:\n", confusion_matrix(y_val, y_pred))
print(classification_report(y_val, y_pred, target_names=["Failure (0)", "Success (1)"]))

print("Feature importance:")
for name, imp in sorted(zip(FEATURES, model.feature_importances_), key=lambda t: -t[1]):
    print(f"  {name:<25}{imp:.3f}")

# 5. Retrain on ALL data for the final model, then save it
model.fit(X, y)
joblib.dump({"model": model, "features": FEATURES}, MODEL_PATH)
print(f"\nSaved trained model to {MODEL_PATH}")
