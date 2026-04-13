# workload_generator_v2.py - Enhanced with 5 workload patterns
import requests, time, csv, uuid, subprocess, sys, os, math
from datetime import datetime
import numpy as np

class WorkloadGeneratorV2:
    def __init__(self, endpoint, output_file, namespace='serverless-tpp', service_name='http-function-service-v2'):
        self.endpoint = endpoint
        self.output_file = output_file
        self.namespace = namespace
        self.service_name = service_name
        self.results = []
        self.pf_process = None

    def start_port_forward(self):
        self._kill_port_forward()
        print("Starting port-forward...")
        self.pf_process = subprocess.Popen(
            ['kubectl', 'port-forward', f'service/{self.service_name}',
             '8080:8080', '-n', self.namespace],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        time.sleep(3)
        for _ in range(5):
            try:
                r = requests.get(self.endpoint, timeout=5)
                if r.status_code == 200:
                    print("Port-forward ready.\n")
                    return True
            except:
                time.sleep(2)
        return False

    def _kill_port_forward(self):
        if self.pf_process:
            try: self.pf_process.terminate()
            except: pass
        try:
            if sys.platform == 'win32':
                subprocess.run(
                    ['powershell', '-Command',
                     "Get-Process kubectl -ErrorAction SilentlyContinue | Stop-Process -Force"],
                    capture_output=True)
            else:
                subprocess.run(['pkill', '-f', 'kubectl port-forward'], capture_output=True)
        except: pass
        time.sleep(2)

    def delete_pod(self):
        print("\n[COLD START TRIGGER] Deleting pod...")
        self._kill_port_forward()
        subprocess.run(
            ['kubectl', 'delete', 'pods', '-l', 'app=http-function-v2',
             '-n', self.namespace, '--grace-period=0', '--force'],
            capture_output=True)
        print("Pod deleted. Waiting 15s for cleanup...")
        time.sleep(15)

    def wait_pod_ready(self):
        print("Waiting for pod to be Running...")
        for attempt in range(18):
            try:
                r = subprocess.run(
                    ['kubectl', 'get', 'pods', '-l', 'app=http-function-v2',
                     '-n', self.namespace,
                     '-o', 'jsonpath={.items[0].status.phase}'],
                    capture_output=True, text=True, timeout=10)
                if r.stdout.strip() == 'Running':
                    print("Pod Running — restarting port-forward...")
                    time.sleep(3)
                    if self.start_port_forward():
                        print("Ready for next burst.\n")
                        return True
            except: pass
            time.sleep(10)
        print("WARNING: pod may not be ready")
        return False

    def send_request(self, pattern='', seq=0):
        rid = str(uuid.uuid4())
        t0 = time.time()
        try:
            resp = requests.get(self.endpoint, timeout=30,
                                headers={'X-Request-ID': rid})
            latency = (time.time() - t0) * 1000
            data = resp.json()
            cold = data.get('cold_start', False)
            row = dict(timestamp=datetime.now().isoformat(),
                       pattern=pattern, sequence=seq,
                       request_id=rid,
                       latency_ms=round(latency, 2),
                       cold_start=cold,
                       status_code=resp.status_code)
        except Exception as e:
            latency = (time.time() - t0) * 1000
            row = dict(timestamp=datetime.now().isoformat(),
                       pattern=pattern, sequence=seq,
                       request_id=rid,
                       latency_ms=round(latency, 2),
                       cold_start='error', status_code=0)
        self.results.append(row)
        tag = '[COLD]' if row['cold_start'] is True else \
              '[WARM]' if row['cold_start'] is False else '[ERR ]'
        print(f"  {tag} #{seq:4d}: {row['latency_ms']:8.2f} ms  ({pattern})")
        return row

    def run_constant(self, duration_sec=600, rate=0.5):
        """Steady traffic at constant rate."""
        print(f"\n{'='*60}")
        print(f"CONSTANT WORKLOAD  {rate} req/s  {duration_sec}s")
        print(f"{'='*60}")
        self.start_port_forward()
        interval = 1.0 / rate
        start = time.time()
        n = 0
        while time.time() - start < duration_sec:
            n += 1
            self.send_request(pattern='constant', seq=n)
            time.sleep(max(0, interval - 0.01))
        self._kill_port_forward()
        self.save_results()

    def run_bursty(self, num_bursts=20, burst_size=25, idle_sec=45, burst_rate=2.0):
        """Bursts with idle periods — triggers cold starts."""
        print(f"\n{'='*60}")
        print(f"BURSTY WORKLOAD  {num_bursts} bursts x {burst_size} reqs")
        print(f"{'='*60}")
        self.start_port_forward()
        for b in range(1, num_bursts + 1):
            print(f"\n--- BURST {b}/{num_bursts} ---")
            if b > 1:
                self.delete_pod()
                self.wait_pod_ready()
            for i in range(1, burst_size + 1):
                self.send_request(pattern=f'bursty_b{b}', seq=i)
                time.sleep(1.0 / burst_rate)
            print(f"Burst {b} done. Idle {idle_sec}s...")
            if b < num_bursts:
                time.sleep(idle_sec)
        self._kill_port_forward()
        self.save_results()

    def run_diurnal(self, duration_minutes=30, peak_rate=2.0, base_rate=0.2):
        """Sine-wave pattern simulating daily cycles."""
        print(f"\n{'='*60}")
        print(f"DIURNAL WORKLOAD  {duration_minutes} min  peak={peak_rate} req/s")
        print(f"{'='*60}")
        self.start_port_forward()
        start = time.time()
        n = 0
        cycle_period = duration_minutes * 60
        
        while time.time() - start < duration_minutes * 60:
            elapsed = time.time() - start
            phase = (elapsed / cycle_period) * 2 * math.pi
            current_rate = base_rate + (peak_rate - base_rate) * (0.5 + 0.5 * math.sin(phase))
            interval = 1.0 / max(current_rate, 0.1)
            
            n += 1
            self.send_request(pattern='diurnal', seq=n)
            time.sleep(max(0, interval - 0.01))
        
        self._kill_port_forward()
        self.save_results()

    def run_flash_crowd(self, num_crowds=5, crowd_size=50, crowd_rate=5.0, idle_min=60):
        """Sudden traffic spikes with long idle periods."""
        print(f"\n{'='*60}")
        print(f"FLASH-CROWD WORKLOAD  {num_crowds} crowds x {crowd_size} reqs")
        print(f"{'='*60}")
        self.start_port_forward()
        
        for c in range(1, num_crowds + 1):
            print(f"\n--- FLASH CROWD {c}/{num_crowds} ---")
            if c > 1:
                print(f"Idle {idle_min}s (pod will scale to zero)...")
                time.sleep(idle_min)
                self.delete_pod()
                self.wait_pod_ready()
            
            for i in range(1, crowd_size + 1):
                self.send_request(pattern=f'flash_c{c}', seq=i)
                time.sleep(1.0 / crowd_rate)
            print(f"Flash crowd {c} complete.")
        
        self._kill_port_forward()
        self.save_results()

    def run_cascading(self, num_cascades=10, cascade_depth=3, cascade_fanout=3):
        """Simulates microservice cascading invocations."""
        print(f"\n{'='*60}")
        print(f"CASCADING WORKLOAD  {num_cascades} cascades  depth={cascade_depth}  fanout={cascade_fanout}")
        print(f"{'='*60}")
        self.start_port_forward()
        
        total = 0
        for c in range(1, num_cascades + 1):
            if c > 1:
                print(f"\nIdle 60s before cascade {c}...")
                time.sleep(60)
                self.delete_pod()
                self.wait_pod_ready()
            
            print(f"\n--- CASCADE {c}/{num_cascades} ---")
            queue = [(0, 1)]
            
            while queue:
                depth, count = queue.pop(0)
                if depth >= cascade_depth:
                    continue
                
                for _ in range(count):
                    total += 1
                    self.send_request(pattern=f'cascade_c{c}_d{depth}', seq=total)
                    time.sleep(0.2)
                
                if depth + 1 < cascade_depth:
                    queue.append((depth + 1, count * cascade_fanout))
        
        self._kill_port_forward()
        self.save_results()

    def save_results(self):
        if not self.results:
            print("No results."); return
        with open(self.output_file, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=self.results[0].keys())
            writer.writeheader()
            writer.writerows(self.results)
        total  = len(self.results)
        cold   = sum(1 for r in self.results if r['cold_start'] is True)
        warm   = sum(1 for r in self.results if r['cold_start'] is False)
        ok     = [r for r in self.results if r['status_code'] == 200]
        lats   = [r['latency_ms'] for r in ok]
        print(f"\n{'='*60}")
        print(f"SAVED → {self.output_file}")
        print(f"Total: {total}  Cold: {cold} ({100*cold/total:.1f}%)  Warm: {warm}")
        if lats:
            sl = sorted(lats)
            p  = lambda pct: sl[int(len(sl)*pct/100)-1]
            print(f"Mean: {sum(lats)/len(lats):.1f}ms  "
                  f"P50: {p(50):.1f}ms  P95: {p(95):.1f}ms  P99: {p(99):.1f}ms")
        print(f"{'='*60}\n")

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=['constant','bursty','diurnal','flash','cascading'], required=True)
    parser.add_argument('--output', default='experiment_results.csv')
    parser.add_argument('--endpoint', default='http://localhost:8080/')
    parser.add_argument('--namespace', default='serverless-tpp')
    parser.add_argument('--duration', type=int, default=600)
    parser.add_argument('--rate', type=float, default=0.5)
    parser.add_argument('--bursts', type=int, default=20)
    parser.add_argument('--burst-size', type=int, default=25)
    parser.add_argument('--idle', type=int, default=45)
    parser.add_argument('--burst-rate', type=float, default=2.0)
    args = parser.parse_args()

    wg = WorkloadGeneratorV2(args.endpoint, args.output, args.namespace)
    try:
        if args.mode == 'constant':
            wg.run_constant(args.duration, args.rate)
        elif args.mode == 'bursty':
            wg.run_bursty(args.bursts, args.burst_size, args.idle, args.burst_rate)
        elif args.mode == 'diurnal':
            wg.run_diurnal(duration_minutes=30, peak_rate=2.0, base_rate=0.2)
        elif args.mode == 'flash':
            wg.run_flash_crowd(num_crowds=5, crowd_size=50, crowd_rate=5.0, idle_min=60)
        elif args.mode == 'cascading':
            wg.run_cascading(num_cascades=10, cascade_depth=3, cascade_fanout=3)
    except KeyboardInterrupt:
        print("\n[INTERRUPTED] Saving partial results...")
        wg._kill_port_forward()
        wg.save_results()
