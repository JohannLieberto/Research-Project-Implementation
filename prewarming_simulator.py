# prewarming_simulator.py - Core research contribution: cold-start reduction
import pandas as pd
import numpy as np
import pickle
import matplotlib.pyplot as plt
import sys

class PrewarmingSimulator:
    def __init__(self, trace_df, model_name, model_path):
        self.trace = trace_df.copy()
        self.model_name = model_name
        self.model_path = model_path
        self.results = []
        
    def load_hawkes_model(self):
        with open(self.model_path, 'rb') as f:
            params = pickle.load(f)
        self.mu = params['mu']
        self.alpha = params['alpha']
        self.beta = params['beta']
        print(f"Loaded Hawkes: μ={self.mu:.4f}, α={self.alpha:.4f}, β={self.beta:.4f}")
    
    def predict_next_hawkes(self, history_times, current_time):
        R = sum(np.exp(-self.beta * (current_time - t)) for t in history_times if t < current_time)
        lambda_t = self.mu + self.alpha * R
        predicted_delta = 1.0 / lambda_t if lambda_t > 0 else 999999
        return current_time + predicted_delta
    
    def simulate(self, threshold_sec=5.0, cold_start_idle_threshold=30.0):
        if self.model_name == 'hawkes':
            self.load_hawkes_model()
        
        times = self.trace['elapsed_s'].values
        cold_flags = self.trace['cold_start'].values
        
        baseline_cold_starts = np.sum(cold_flags)
        
        prewarm_actions = 0
        prevented_cold_starts = 0
        wasted_prewarms = 0
        
        history = []
        last_real_request_time = times[0]
        
        for i, (t, is_cold) in enumerate(zip(times, cold_flags)):
            if len(history) > 0:
                predicted_next = self.predict_next_hawkes(np.array(history), last_real_request_time)
                time_to_next_prediction = predicted_next - last_real_request_time
                
                time_since_last = t - last_real_request_time
                would_be_cold = time_since_last > cold_start_idle_threshold
                
                if time_to_next_prediction < threshold_sec and would_be_cold:
                    prewarm_actions += 1
                    if is_cold:
                        prevented_cold_starts += 1
                    else:
                        wasted_prewarms += 1
            
            history.append(t)
            last_real_request_time = t
        
        cold_starts_with_prewarm = baseline_cold_starts - prevented_cold_starts
        reduction_pct = 100 * prevented_cold_starts / baseline_cold_starts if baseline_cold_starts > 0 else 0
        
        result = {
            'model': self.model_name,
            'threshold_sec': threshold_sec,
            'baseline_cold_starts': baseline_cold_starts,
            'prewarm_actions': prewarm_actions,
            'prevented_cold_starts': prevented_cold_starts,
            'cold_starts_with_prewarm': cold_starts_with_prewarm,
            'reduction_pct': reduction_pct,
            'wasted_prewarms': wasted_prewarms,
            'efficiency': prevented_cold_starts / prewarm_actions if prewarm_actions > 0 else 0
        }
        
        self.results.append(result)
        return result
    
    def threshold_sensitivity_analysis(self, thresholds=[1, 3, 5, 10, 15, 20]):
        results = []
        for thresh in thresholds:
            res = self.simulate(threshold_sec=thresh)
            results.append(res)
            print(f"  Threshold={thresh}s: {res['reduction_pct']:.1f}% reduction, "
                  f"{res['prewarm_actions']} pre-warms, efficiency={res['efficiency']:.2f}")
        
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4))
        
        threshs = [r['threshold_sec'] for r in results]
        reductions = [r['reduction_pct'] for r in results]
        prewarms = [r['prewarm_actions'] for r in results]
        
        ax1.plot(threshs, reductions, 'o-', color='#2ecc71', linewidth=2, markersize=8)
        ax1.set_xlabel('Pre-warm Threshold (seconds)')
        ax1.set_ylabel('Cold-start Reduction (%)')
        ax1.set_title(f'{self.model_name.capitalize()} — Threshold Sensitivity')
        ax1.grid(True, linestyle='--', alpha=0.4)
        
        ax2.plot(threshs, prewarms, 's-', color='#e74c3c', linewidth=2, markersize=8)
        ax2.set_xlabel('Pre-warm Threshold (seconds)')
        ax2.set_ylabel('Number of Pre-warm Actions')
        ax2.set_title('Resource Cost (Pre-warm Count)')
        ax2.grid(True, linestyle='--', alpha=0.4)
        
        plt.tight_layout()
        plt.savefig(f'prewarm_sensitivity_{self.model_name}.png', dpi=150)
        plt.close()
        print(f"Saved: prewarm_sensitivity_{self.model_name}.png")
        
        return results

def compare_baseline_vs_prewarm(trace_csv, model_name='hawkes', model_path='hawkes_model.pkl'):
    df = pd.read_csv(trace_csv, parse_dates=['timestamp'])
    df = df[df['status_code'] == 200].copy()
    df['elapsed_s'] = (df['timestamp'] - df['timestamp'].iloc[0]).dt.total_seconds()
    
    print(f"\n{'='*60}")
    print(f"PRE-WARMING SIMULATION — {model_name.upper()}")
    print(f"{'='*60}")
    
    sim = PrewarmingSimulator(df, model_name, model_path)
    
    print("\nThreshold Sensitivity Analysis:")
    results = sim.threshold_sensitivity_analysis()
    
    best = max(results, key=lambda r: r['reduction_pct'])
    print(f"\n{'='*60}")
    print(f"BEST CONFIGURATION:")
    print(f"  Threshold: {best['threshold_sec']}s")
    print(f"  Cold-start reduction: {best['reduction_pct']:.1f}%")
    print(f"  Pre-warm actions: {best['prewarm_actions']}")
    print(f"  Efficiency: {best['efficiency']:.2f} (prevented / total pre-warms)")
    print(f"{'='*60}")
    
    return results, best

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python prewarming_simulator.py <trace.csv> [model_name] [model_path]")
        sys.exit(1)
    
    trace_csv = sys.argv[1]
    model_name = sys.argv[2] if len(sys.argv) > 2 else 'hawkes'
    model_path = sys.argv[3] if len(sys.argv) > 3 else 'hawkes_model.pkl'
    
    compare_baseline_vs_prewarm(trace_csv, model_name, model_path)
