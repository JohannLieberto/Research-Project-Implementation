#!/bin/bash
# Complete experimental pipeline - Run time: ~3.5 hours
set -e

echo "═══════════════════════════════════════════════════════════"
echo "  TPP SERVERLESS COMPLETE EXPERIMENTAL PIPELINE"
echo "  Estimated time: 3.5 hours"
echo "═══════════════════════════════════════════════════════════"

# Phase 1: Infrastructure
echo ""
echo "Phase 1: Infrastructure Setup"
docker build -f Dockerfile_v2 -t serverless-http-function:v2 .
kubectl create namespace serverless-tpp --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f k8s-deployment-v2.yaml
kubectl wait --for=condition=Ready pod -l app=http-function-v2 -n serverless-tpp --timeout=180s
echo "✓ Infrastructure ready"

# Phase 2: Workload Experiments
echo ""
echo "Phase 2: Workload Generation (5 patterns)"
python workload_generator_v2.py --mode constant --output experiment_constant.csv --duration 600 --rate 0.5
python workload_generator_v2.py --mode bursty --output experiment_bursty.csv --bursts 20 --burst-size 25 --idle 45
python workload_generator_v2.py --mode diurnal --output experiment_diurnal.csv
python workload_generator_v2.py --mode flash --output experiment_flash.csv
python workload_generator_v2.py --mode cascading --output experiment_cascading.csv
echo "✓ All workload experiments complete"

# Phase 3: Analysis
echo ""
echo "Phase 3: Baseline Analysis with Statistical Tests"
python analyze_results_v2.py experiment_*.csv
echo "✓ Baseline analysis complete"

# Phase 4: Model Training
echo ""
echo "Phase 4: Model Training"
for csv in experiment_*.csv; do
    python hawkes_model_v2.py "$csv"
    python neural_tpp_v2.py "$csv"
done
echo "✓ All models trained"

# Phase 5: Advanced Experiments
echo ""
echo "Phase 5: Advanced Analyses"
python prewarming_simulator.py experiment_bursty.csv hawkes hawkes_model_bursty.pkl
python cross_workload_test.py experiment_constant.csv experiment_bursty.csv experiment_diurnal.csv
python prediction_horizon.py experiment_bursty.csv hawkes_model_bursty.pkl
echo "✓ Advanced analyses complete"

echo ""
echo "═══════════════════════════════════════════════════════════"
echo "  ALL EXPERIMENTS COMPLETE"
echo "  Ready for Sprint 2 paper!"
echo "═══════════════════════════════════════════════════════════"
