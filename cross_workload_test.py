# cross_workload_test.py - Cross-workload generalization analysis
import pandas as pd
import numpy as np
import pickle
import sys
from scipy.optimize import minimize
import matplotlib.pyplot as plt

def load_inter_arrivals(csv_path):
    df = pd.read_csv(csv_path, parse_dates=['timestamp'])
    df = df[df['status_code'] == 200].sort_values('timestamp')
    t0 = df['timestamp'].iloc[0].timestamp()
    times = np.array([ts.timestamp() - t0 for ts in df['timestamp']])
    ia = np.diff(times)
    return ia, times

def hawkes_log_likelihood(params, times, T):
    mu, alpha, beta = params
    if mu <= 0 or alpha <= 0 or beta <= 0 or alpha >= beta:
        return 1e10
    n = len(times)
    R = np.zeros(n)
    for i in range(1, n):
        R[i] = np.exp(-beta * (times[i] - times[i-1])) * (1 + R[i-1])
    intensities = mu + alpha * R
    ll = np.sum(np.log(np.maximum(intensities, 1e-10)))
    comp = mu * T + (alpha / beta) * np.sum(1 - np.exp(-beta * (T - times)))
    return -(ll - comp)

def fit_hawkes(times, T=None):
    if T is None:
        T = times[-1]
    best_ll, best_params = np.inf, None
    for _ in range(10):
        mu0 = np.random.uniform(0.01, 1.0)
        alpha0 = np.random.uniform(0.01, 0.5)
        beta0 = np.random.uniform(alpha0 + 0.01, 2.0)
        res = minimize(hawkes_log_likelihood, x0=[mu0, alpha0, beta0], args=(times, T),
                       method='L-BFGS-B', bounds=[(1e-4, None), (1e-4, None), (1e-4, None)])
        if res.fun < best_ll:
            best_ll = res.fun
            best_params = res.x
    return best_params

def predict_inter_arrivals_hawkes(mu, alpha, beta, history_times, n_ahead):
    predictions = []
    t_current = history_times[-1]
    hist = list(history_times)
    
    for _ in range(n_ahead):
        R = sum(np.exp(-beta * (t_current - ti)) for ti in hist if ti <= t_current)
        lam = mu + alpha * R
        pred_delta = 1.0 / lam if lam > 0 else 1.0
        t_next = t_current + pred_delta
        predictions.append(pred_delta)
        hist.append(t_next)
        t_current = t_next
    
    return np.array(predictions)

def evaluate_cross_workload(train_csv, test_csv):
    print(f"\nTrain: {train_csv}")
    print(f"Test:  {test_csv}")
    
    train_ia, train_times = load_inter_arrivals(train_csv)
    test_ia, test_times = load_inter_arrivals(test_csv)
    
    mu, alpha, beta = fit_hawkes(train_times, T=train_times[-1])
    print(f"  Fitted Hawkes: μ={mu:.4f}, α={alpha:.4f}, β={beta:.4f}")
    
    split = int(len(test_times) * 0.8)
    test_history = test_times[:split]
    test_actual_ia = test_ia[split:]
    
    n_pred = len(test_actual_ia)
    test_pred_ia = predict_inter_arrivals_hawkes(mu, alpha, beta, test_history, n_pred)
    
    mae = np.mean(np.abs(test_actual_ia - test_pred_ia))
    rmse = np.sqrt(np.mean((test_actual_ia - test_pred_ia)**2))
    
    print(f"  Test MAE:  {mae:.4f} s")
    print(f"  Test RMSE: {rmse:.4f} s")
    
    return {'train': train_csv, 'test': test_csv, 'mae': mae, 'rmse': rmse}

def cross_workload_matrix(csv_files):
    labels = [f.replace('experiment_', '').replace('.csv', '') for f in csv_files]
    n = len(csv_files)
    mae_matrix = np.zeros((n, n))
    
    print(f"\n{'='*60}")
    print("CROSS-WORKLOAD GENERALIZATION MATRIX")
    print(f"{'='*60}")
    
    for i, train_csv in enumerate(csv_files):
        for j, test_csv in enumerate(csv_files):
            if i == j:
                res = evaluate_cross_workload(train_csv, train_csv)
            else:
                res = evaluate_cross_workload(train_csv, test_csv)
            mae_matrix[i, j] = res['mae']
    
    fig, ax = plt.subplots(figsize=(8, 7))
    im = ax.imshow(mae_matrix, cmap='RdYlGn_r', aspect='auto')
    
    ax.set_xticks(np.arange(n))
    ax.set_yticks(np.arange(n))
    ax.set_xticklabels(labels, rotation=45, ha='right')
    ax.set_yticklabels(labels)
    
    for i in range(n):
        for j in range(n):
            text = ax.text(j, i, f'{mae_matrix[i, j]:.2f}',
                           ha='center', va='center', color='black', fontsize=10)
    
    ax.set_title('Cross-Workload MAE (seconds)\nTrain (rows) → Test (cols)', fontsize=13)
    ax.set_xlabel('Test Workload', fontsize=12)
    ax.set_ylabel('Train Workload', fontsize=12)
    
    cbar = plt.colorbar(im, ax=ax)
    cbar.set_label('MAE (seconds)', rotation=270, labelpad=20)
    
    plt.tight_layout()
    plt.savefig('cross_workload_generalization_matrix.png', dpi=150)
    plt.close()
    print(f"\nSaved: cross_workload_generalization_matrix.png")
    
    print(f"\n{'='*60}")
    print("INTERPRETATION:")
    diag_mae = np.mean([mae_matrix[i,i] for i in range(n)])
    off_diag_mae = np.mean([mae_matrix[i,j] for i in range(n) for j in range(n) if i != j])
    print(f"  In-distribution (same workload): {diag_mae:.3f}s MAE")
    print(f"  Cross-distribution (different):  {off_diag_mae:.3f}s MAE")
    print(f"  Generalization gap: {off_diag_mae - diag_mae:.3f}s")
    print(f"{'='*60}")
    
    return mae_matrix

if __name__ == '__main__':
    if len(sys.argv) < 3:
        print("Usage: python cross_workload_test.py <csv1> <csv2> [csv3 ...]")
        sys.exit(1)
    
    csv_files = sys.argv[1:]
    cross_workload_matrix(csv_files)
