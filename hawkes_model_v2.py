# hawkes_model_v2.py - Improved Hawkes MLE fitting
import pandas as pd
import numpy as np
from scipy.optimize import minimize
import matplotlib.pyplot as plt
import pickle
import sys

def load_event_times(csv_path):
    df = pd.read_csv(csv_path, parse_dates=['timestamp'])
    df = df[df['status_code'] == 200].sort_values('timestamp')
    t0 = df['timestamp'].iloc[0].timestamp()
    times = np.array([ts.timestamp() - t0 for ts in df['timestamp']])
    return times

def hawkes_log_likelihood(params, times, T):
    mu, alpha, beta = params
    if mu <= 0 or alpha <= 0 or beta <= 0 or alpha >= beta:
        return 1e10
    
    n = len(times)
    R = np.zeros(n)
    for i in range(1, n):
        R[i] = np.exp(-beta * (times[i] - times[i-1])) * (1 + R[i-1])
    
    intensities = mu + alpha * R
    log_intensity_sum = np.sum(np.log(np.maximum(intensities, 1e-10)))
    mu_term = mu * T
    alpha_term = (alpha / beta) * np.sum(1 - np.exp(-beta * (T - times)))
    compensator = mu_term + alpha_term
    log_likelihood = log_intensity_sum - compensator
    return -log_likelihood

def fit_hawkes(times, T=None, n_restarts=20):
    if T is None:
        T = times[-1]
    
    best_nll = np.inf
    best_params = None
    
    print(f"  Fitting Hawkes process ({n_restarts} restarts)...")
    
    for attempt in range(n_restarts):
        mu_init = np.random.uniform(0.01, 2.0)
        alpha_init = np.random.uniform(0.01, 0.8)
        beta_init = np.random.uniform(alpha_init + 0.05, 3.0)
        
        try:
            result = minimize(
                hawkes_log_likelihood,
                x0=[mu_init, alpha_init, beta_init],
                args=(times, T),
                method='L-BFGS-B',
                bounds=[(1e-4, None), (1e-4, None), (1e-4, None)]
            )
            
            if result.fun < best_nll:
                best_nll = result.fun
                best_params = result.x
        except:
            continue
    
    if best_params is None:
        print("  WARNING: Fitting failed, using default parameters")
        return np.array([0.1, 0.3, 0.5]), np.inf
    
    mu, alpha, beta = best_params
    print(f"  ✓ Fitted: μ={mu:.4f}, α={alpha:.4f}, β={beta:.4f}")
    print(f"  Branching ratio: {alpha/beta:.4f} ({'subcritical' if alpha < beta else 'CRITICAL'})")
    
    return best_params, best_nll

def compute_intensity(mu, alpha, beta, times, t_eval):
    intensities = []
    for t in t_eval:
        R = np.sum(np.exp(-beta * (t - times[times < t])))
        lam_t = mu + alpha * R
        intensities.append(lam_t)
    return np.array(intensities)

def plot_intensity(mu, alpha, beta, times, outfile='hawkes_intensity.png'):
    T = times[-1]
    t_eval = np.linspace(0, T, 2000)
    intensities = compute_intensity(mu, alpha, beta, times, t_eval)
    
    fig, ax = plt.subplots(figsize=(14, 4))
    ax.plot(t_eval, intensities, 'b-', linewidth=1.5, alpha=0.8, label='λ(t)')
    ax.axhline(y=mu, color='gray', linestyle='--', linewidth=1.5, label=f'μ = {mu:.3f}')
    
    for t in times:
        ax.axvline(x=t, color='salmon', alpha=0.3, linewidth=0.8)
    
    ax.set_xlabel('Time (s)', fontsize=12)
    ax.set_ylabel('Conditional Intensity λ(t)', fontsize=12)
    ax.set_title('Hawkes Process — Conditional Intensity Function', fontsize=13, fontweight='bold')
    ax.legend(fontsize=11)
    ax.grid(True, linestyle='--', alpha=0.3)
    
    plt.tight_layout()
    plt.savefig(outfile, dpi=150)
    plt.close()
    print(f"  Saved: {outfile}")

def predict_inter_arrivals(mu, alpha, beta, history_times, n_ahead=50):
    predictions = []
    t_current = history_times[-1]
    hist = list(history_times)
    
    for _ in range(n_ahead):
        R = np.sum(np.exp(-beta * (t_current - np.array([ti for ti in hist if ti < t_current]))))
        lam_t = mu + alpha * R
        predicted_delta = 1.0 / lam_t if lam_t > 0 else 1.0
        t_next = t_current + predicted_delta
        predictions.append(predicted_delta)
        hist.append(t_next)
        t_current = t_next
    
    return np.array(predictions)

def evaluate(mu, alpha, beta, times, split_ratio=0.8):
    split = int(len(times) * split_ratio)
    train_times = times[:split]
    test_times = times[split:]
    test_ia = np.diff(test_times)
    
    pred_ia = predict_inter_arrivals(mu, alpha, beta, train_times, n_ahead=len(test_ia))
    pred_ia = pred_ia[:len(test_ia)]
    
    mae = np.mean(np.abs(test_ia - pred_ia))
    rmse = np.sqrt(np.mean((test_ia - pred_ia)**2))
    
    print(f"  Test MAE:  {mae:.4f} s")
    print(f"  Test RMSE: {rmse:.4f} s")
    
    return {'mae': mae, 'rmse': rmse}

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python hawkes_model_v2.py <trace.csv>")
        sys.exit(1)
    
    csv_path = sys.argv[1]
    label = csv_path.replace('experiment_', '').replace('.csv', '')
    
    print(f"\n{'='*60}")
    print(f"HAWKES PROCESS FITTING — {label}")
    print(f"{'='*60}")
    
    times = load_event_times(csv_path)
    print(f"  Loaded {len(times)} events over {times[-1]:.1f} seconds")
    
    params, nll = fit_hawkes(times)
    mu, alpha, beta = params
    
    metrics = evaluate(mu, alpha, beta, times)
    
    model_file = f'hawkes_model_{label}.pkl'
    with open(model_file, 'wb') as f:
        pickle.dump({'mu': mu, 'alpha': alpha, 'beta': beta, 'nll': nll, 'metrics': metrics}, f)
    print(f"  Saved: {model_file}")
    
    plot_intensity(mu, alpha, beta, times, outfile=f'hawkes_intensity_{label}.png')
    
    print(f"{'='*60}\n")
