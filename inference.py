"""
inference.py
Loads model.pkl, reads CI/CD build metrics from /input/data,
predicts success/failure for each build and writes /output/predictions.csv.
"""
import glob
import os
import sys

import joblib
import pandas as pd

MODEL_PATH = os.getenv("MODEL_PATH", "/app/model.pkl")
INPUT_DIR = os.getenv("INPUT_DIR", "/input/data")
INPUT_FILE = os.getenv("INPUT_FILE", "cicd_build_test_data.csv")
OUTPUT_DIR = os.getenv("OUTPUT_DIR", "/output")
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "predictions.csv")
TARGET = "build_status"


def main():
    # 1. Load the trained model and the list of features it was trained on
    bundle = joblib.load(MODEL_PATH)
    model, features = bundle["model"], bundle["features"]
    print(f"Model loaded from {MODEL_PATH}")

    # 2. Find the test file (fall back to any CSV in the input folder)
    input_path = os.path.join(INPUT_DIR, INPUT_FILE)
    if not os.path.exists(input_path):
        csvs = sorted(glob.glob(os.path.join(INPUT_DIR, "*.csv")))
        if not csvs:
            sys.exit(f"ERROR: no CSV file found in {INPUT_DIR}")
        input_path = csvs[0]
    df = pd.read_csv(input_path)
    print(f"Read {len(df)} builds from {input_path}")

    # 3. Check columns and drop the target so it is NOT used as an input
    missing = [c for c in features if c not in df.columns]
    if missing:
        sys.exit(f"ERROR: missing feature columns: {missing}")
    X = df[features]  # selects only the 5 features -> build_status is excluded

    # 4. Predict
    preds = model.predict(X)
    proba_success = model.predict_proba(X)[:, list(model.classes_).index(1)]

    # 5. Build the results table
    out = pd.DataFrame({
        "build_id": df["build_id"] if "build_id" in df.columns else range(1, len(df) + 1),
        "predicted_build_status": preds,
        "prediction_label": ["SUCCESS" if p == 1 else "FAILURE" for p in preds],
        "success_probability": proba_success.round(4),
    })

    # Optional: if the test file still has true labels, report accuracy
    if TARGET in df.columns:
        out["actual_build_status"] = df[TARGET].values
        acc = (out["predicted_build_status"] == out["actual_build_status"]).mean()
        print(f"Accuracy on test data: {acc:.3f}")

    # 6. Save
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    out.to_csv(OUTPUT_FILE, index=False)
    print(f"Predicted {int((preds == 1).sum())} SUCCESS / {int((preds == 0).sum())} FAILURE")
    print(f"Predictions saved to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
