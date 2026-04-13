# app_v2.py - Flask HTTP function with REALISTIC cold-start latency injection
from flask import Flask, jsonify, request
import time
import os
import random

app = Flask(__name__)

# Container lifecycle tracking
CONTAINER_START_TIME = time.time()
COLD_START_WINDOW = float(os.environ.get('COLD_START_WINDOW', '30'))

# Realistic cold-start penalty (milliseconds)
COLD_START_PENALTY_BASE = float(os.environ.get('COLD_START_PENALTY_MS', '800'))
COLD_START_PENALTY_VARIANCE = float(os.environ.get('COLD_START_PENALTY_VAR_MS', '200'))

@app.route('/', methods=['GET'])
def handle_request():
    request_start = time.time()
    now = request_start
    container_age = now - CONTAINER_START_TIME
    is_cold_start = container_age < COLD_START_WINDOW

    if is_cold_start:
        # Simulate realistic cold-start components:
        # - Image pull (or cache check): 200-400ms
        # - Runtime initialization: 150-300ms  
        # - Application startup: 300-500ms
        # Total: ~800ms ± 200ms variance
        penalty = (COLD_START_PENALTY_BASE + 
                   random.uniform(-COLD_START_PENALTY_VARIANCE, COLD_START_PENALTY_VARIANCE))
        time.sleep(penalty / 1000.0)

    # Minimal application work
    result = sum(range(1000))
    
    total_latency_ms = (time.time() - request_start) * 1000

    return jsonify({
        'status': 'ok',
        'cold_start': is_cold_start,
        'container_age_s': round(container_age, 2),
        'latency_ms': round(total_latency_ms, 2),
        'result': result,
        'timestamp': now
    })

@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'healthy'}), 200

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080)
