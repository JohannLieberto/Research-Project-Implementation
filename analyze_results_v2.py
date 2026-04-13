# analyze_results_v2.py - Enhanced with statistical significance tests
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from scipy import stats
import os, sys

def load(path):
    df = pd.read_csv(path, parse_dates=['timestamp'])
    df['cold_start'] = df['cold_start'].map(
        {True: True, False: False, 'True': True, 'False': False,
         'true': True, 'false': False}).fillna(False)
    df = df[df['status_code'] == 200].copy()
    df['elapsed_s'] = (df['timestamp'] - df['timestamp'].iloc[0]).dt.total_seconds()
    return df

def statistical_tests(df, label):
    """Perform Welch's t-test and compute effect size (Cohen's d)."""
    cold = df[df['cold_start'] == True]['latency_ms'].values
    warm = df[df['cold_start'] == False]['latency_ms'].values
    
    if len(cold) == 0 or len(warm) == 0:
        print(f"  [{label}] Not enough cold or warm samples for stats")
        return None
    
    t_stat, p_val = stats.ttest_ind(cold, warm, equal_var=False)
    pooled_std = np.sqrt((cold.std()**2 + warm.std()**2) / 2)
    cohens_d = (cold.mean() - warm.mean()) / (pooled_std + 1e-10)
    cold_ci = stats.t.interval(0.95, len(cold)-1, 
                                loc=cold.mean(), 
                                scale=stats.sem(cold))
    warm_ci = stats.t.interval(0.95, len(warm)-1,
                                loc=warm.mean(),
                                scale=stats.sem(warm))
    
    print(f"\n  {'─'*50}")
    print(f"  STATISTICAL TESTS: {label}")
    print(f"  {'─'*50}")
    print(f"  Cold mean: {cold.mean():.2f} ms  95% CI: [{cold_ci[0]:.2f}, {cold_ci[1]:.2f}]")
    print(f"  Warm mean: {warm.mean():.2f} ms  95% CI: [{warm_ci[0]:.2f}, {warm_ci[1]:.2f}]")
    print(f"  Welch's t-test: t={t_stat:.3f}, p={p_val:.6f}")
    print(f"  Significant: {'YES' if p_val < 0.05 else 'NO'} (α=0.05)")
    print(f"  Cohen's d: {cohens_d:.3f} (effect size: {'small' if abs(cohens_d)<0.5 else 'medium' if abs(cohens_d)<0.8 else 'large'})")
    
    return {
        't_stat': t_stat, 'p_val': p_val, 'cohens_d': cohens_d,
        'cold_mean': cold.mean(), 'warm_mean': warm.mean(),
        'cold_ci': cold_ci, 'warm_ci': warm_ci
    }

def summary(df, label):
    lats = df['latency_ms']
    cold = df[df['cold_start'] == True]['latency_ms']
    warm = df[df['cold_start'] == False]['latency_ms']
    p = lambda pct: np.percentile(lats, pct)
    
    print(f"\n{'─'*50}")
    print(f"  {label}")
    print(f"{'─'*50}")
    print(f"  Requests  : {len(df)}")
    print(f"  Cold      : {len(cold)}  ({100*len(cold)/len(df):.1f}%)")
    print(f"  Warm      : {len(warm)}  ({100*len(warm)/len(df):.1f}%)")
    print(f"  Mean      : {lats.mean():.1f} ms")
    print(f"  Median    : {p(50):.1f} ms")
    print(f"  P95       : {p(95):.1f} ms")
    print(f"  P99       : {p(99):.1f} ms")
    if len(cold) > 0:
        print(f"  Cold mean : {cold.mean():.1f} ms")
    if len(warm) > 0:
        print(f"  Warm mean : {warm.mean():.1f} ms")
    
    stats_result = statistical_tests(df, label)
    
    return dict(label=label,
                total=len(df), cold=len(cold), warm=len(warm),
                cold_pct=round(100*len(cold)/len(df),1),
                mean=round(lats.mean(),1),
                p50=round(p(50),1), p95=round(p(95),1), p99=round(p(99),1),
                stats=stats_result)

def plot_latency_timeline(df, label, outfile):
    """Figure for paper: latency over time."""
    cold = df[df['cold_start'] == True]
    warm = df[df['cold_start'] == False]
    fig, ax = plt.subplots(figsize=(12, 4))
    ax.scatter(warm['elapsed_s'], warm['latency_ms'],
               color='#2ecc71', s=20, alpha=0.6, label='Warm start', zorder=2)
    ax.scatter(cold['elapsed_s'], cold['latency_ms'],
               color='#e74c3c', marker='^', s=60, alpha=0.9, label='Cold start', zorder=3)
    ax.set_xlabel('Time (seconds)', fontsize=12)
    ax.set_ylabel('Latency (ms)', fontsize=12)
    ax.set_title(f'Cold vs Warm Start Latency — {label}', fontsize=13, fontweight='bold')
    ax.legend(fontsize=11)
    ax.grid(True, linestyle='--', alpha=0.4)
    plt.tight_layout()
    plt.savefig(outfile, dpi=150)
    plt.close()
    print(f"  Saved: {outfile}")

def plot_comparison_bar(rows, outfile):
    """Bar chart comparing metrics across workloads."""
    labels  = [r['label'] for r in rows]
    metrics = ['Mean', 'P95', 'P99']
    values  = [[r['mean'], r['p95'], r['p99']] for r in rows]
    x   = np.arange(len(metrics))
    w   = 0.8 / len(labels)
    fig, ax = plt.subplots(figsize=(10, 5))
    
    colors = ['#3498db', '#e74c3c', '#2ecc71', '#f39c12', '#9b59b6']
    for i, (lab, vals) in enumerate(zip(labels, values)):
        ax.bar(x + i*w - w*(len(labels)-1)/2, vals, w, label=lab, alpha=0.85, color=colors[i % len(colors)])
    
    ax.set_xticks(x)
    ax.set_xticklabels(metrics, fontsize=12)
    ax.set_ylabel('Latency (ms)', fontsize=12)
    ax.set_title('Latency Percentiles Across Workloads', fontsize=13)
    ax.legend(fontsize=10)
    ax.grid(axis='y', linestyle='--', alpha=0.4)
    plt.tight_layout()
    plt.savefig(outfile, dpi=150)
    plt.close()
    print(f"  Saved: {outfile}")

def plot_cold_warm_box(df, label, outfile):
    """Box plot of cold vs warm latency distribution."""
    cold = df[df['cold_start'] == True]['latency_ms'].values
    warm = df[df['cold_start'] == False]['latency_ms'].values
    if len(cold) == 0:
        print(f"  Skipping box plot for {label}: no cold starts")
        return
    
    fig, ax = plt.subplots(figsize=(7, 5))
    bp = ax.boxplot([warm, cold], labels=['Warm Start', 'Cold Start'],
                     patch_artist=True,
                     boxprops=dict(facecolor='#aed6f1', color='navy'),
                     medianprops=dict(color='red', linewidth=2))
    ax.set_ylabel('Latency (ms)', fontsize=12)
    ax.set_title(f'Cold vs Warm Start Latency Distribution — {label}', fontsize=13)
    ax.grid(axis='y', linestyle='--', alpha=0.4)
    plt.tight_layout()
    plt.savefig(outfile, dpi=150)
    plt.close()
    print(f"  Saved: {outfile}")

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python analyze_results_v2.py <csv_file1> [csv_file2 ...]")
        sys.exit(1)
    
    rows = []
    for fpath in sys.argv[1:]:
        if not os.path.exists(fpath):
            print(f"[SKIP] {fpath} not found")
            continue
        
        label = os.path.basename(fpath).replace('experiment_', '').replace('.csv', '')
        df = load(fpath)
        rows.append(summary(df, label))
        plot_latency_timeline(df, label, f'latency_timeline_{label}.png')
        plot_cold_warm_box(df, label, f'cold_warm_box_{label}.png')

    if len(rows) > 1:
        plot_comparison_bar(rows, 'latency_comparison_all_workloads.png')

    print("\nAll analysis complete.")
