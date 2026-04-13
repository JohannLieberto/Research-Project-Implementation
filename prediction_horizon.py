# prediction_horizon.py - Multi-step prediction accuracy analysis
import pandas as pd
import numpy as np
import pickle
import matplotlib.pyplot as plt
import sys

def load_data(csv_path):
    df = pd.read_csv(csv_path, parse_dates=['timestamp'])
    df = df[df['status_code'] == 200].sort_values('timestamp')
    t0 = df['timestamp'].iloc[0].timestamp()
    times = np.array([ts.timestamp() - t0 for ts in df['timestamp']])
    return times

def load_hawkes_model(model_path):
    with open(model_path, 'rb') as f:
        params = pickle.load(f)
    return params['mu'], params['alpha'], params['beta']

def predict_multi_step(mu, alpha, beta, history_times, max_steps=20):
    predictions = []
    t_current = history_times[-1]
    hist = list(history_times)
    
    for _ in range(max_steps):
        R = sum(np.exp(-beta * (t_current - ti)) for ti in hist if ti < t_current)
        lam = mu + alpha * R
        pred_delta = 1.0 / lam if lam > 0 else 1.0
        t_next = t_current + pred_delta
        predictions.append(pred_delta)
        hist.append(t_next)
        t_current = t_next
    
    return np.array(predictions)

def analyze_prediction_horizon(csv_path, model_path, max_horizon=20):
    print(f"\n{'='*60}")
    print(f"PREDICTION HORIZON ANALYSIS")
    print(f"{'='*60}")
    
    times = load_data(csv_path)
    actual_ia = np.diff(times)
    
    mu, alpha, beta = load_hawkes_model(model_path)
    print(f"Model: μ={mu:.4f}, α={alpha:.4f}, β={beta:.4f}")
    
    split = int(len(times) * 0.7)
    train_times = times[:split]
    test_times = times[split:]
    test_ia = np.diff(test_times)
    
    horizons = range(1, min(max_horizon + 1, len(test_ia)))
    mae_by_horizon = []
    rmse_by_horizon = []
    
    print(f"\nEvaluating prediction accuracy up to {max_horizon} steps ahead...")
    
    for h in horizons:
        errors = []
        
        for i in range(len(test_ia) - h):
            history = test_times[:split + i]
            predictions = predict_multi_step(mu, alpha, beta, history, max_steps=h)
            
            if len(predictions) >= h:
                actual = test_ia[i + h - 1]
                pred = predictions[h - 1]
                errors.append(abs(actual - pred))
        
        if errors:
            mae = np.mean(errors)
            rmse = np.sqrt(np.mean(np.array(errors)**2))
            mae_by_horizon.append(mae)
            rmse_by_horizon.append(rmse)
            
            if h % 5 == 0 or h == 1:
                print(f"  {h:2d} steps ahead: MAE={mae:.4f}s, RMSE={rmse:.4f}s")
        else:
            mae_by_horizon.append(np.nan)
            rmse_by_horizon.append(np.nan)
    
    fig, ax = plt.subplots(figsize=(10, 5))
    
    ax.plot(horizons, mae_by_horizon, 'o-', color='#3498db', label='MAE', linewidth=2, markersize=6)
    ax.plot(horizons, rmse_by_horizon, 's-', color='#e74c3c', label='RMSE', linewidth=2, markersize=6)
    
    ax.set_xlabel('Prediction Horizon (steps ahead)', fontsize=12)
    ax.set_ylabel('Error (seconds)', fontsize=12)
    ax.set_title('Prediction Accuracy vs Horizon — Error Degradation', fontsize=13, fontweight='bold')
    ax.legend(fontsize=11)
    ax.grid(True, linestyle='--', alpha=0.4)
    
    ax.axvline(x=5, color='gray', linestyle='--', alpha=0.5, label='Practical limit')
    ax.text(5.5, max(mae_by_horizon) * 0.9, 'Practical\nlimit', fontsize=10, color='gray')
    
    plt.tight_layout()
    plt.savefig('prediction_horizon_analysis.png', dpi=150)
    plt.close()
    print(f"\nSaved: prediction_horizon_analysis.png")
    
    practical_limit = 5
    if len(mae_by_horizon) >= practical_limit:
        mae_1step = mae_by_horizon[0]
        mae_5step = mae_by_horizon[4]
        degradation = ((mae_5step - mae_1step) / mae_1step) * 100
        
        print(f"\n{'='*60}")
        print(f"FINDINGS:")
        print(f"  1-step MAE:  {mae_1step:.4f}s")
        print(f"  5-step MAE:  {mae_5step:.4f}s")
        print(f"  Degradation: {degradation:.1f}%")
        print(f"  Practical prediction window: ~{practical_limit} events")
        print(f"{'='*60}")
    
    return mae_by_horizon, rmse_by_horizon

if __name__ == '__main__':
    if len(sys.argv) < 3:
        print("Usage: python prediction_horizon.py <trace.csv> <model.pkl>")
        sys.exit(1)
    
    csv_path = sys.argv[1]
    model_path = sys.argv[2]
    
    analyze_prediction_horizon(csv_path, model_path, max_horizon=20)
