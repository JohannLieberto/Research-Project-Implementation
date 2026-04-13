# neural_tpp_v2.py - Improved Neural TPP with better architecture
import pandas as pd
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader
import matplotlib.pyplot as plt
import sys

class TPPDataset(Dataset):
    def __init__(self, inter_arrivals, seq_len=10):
        self.seq_len = seq_len
        self.sequences = []
        self.targets = []
        
        for i in range(len(inter_arrivals) - seq_len):
            self.sequences.append(inter_arrivals[i:i+seq_len])
            self.targets.append(inter_arrivals[i+seq_len])
        
        self.sequences = torch.FloatTensor(self.sequences).unsqueeze(-1)
        self.targets = torch.FloatTensor(self.targets)
    
    def __len__(self):
        return len(self.sequences)
    
    def __getitem__(self, idx):
        return self.sequences[idx], self.targets[idx]

class NeuralTPP(nn.Module):
    def __init__(self, hidden_dim=64, num_layers=2, dropout=0.2):
        super().__init__()
        self.gru = nn.GRU(1, hidden_dim, num_layers, batch_first=True, dropout=dropout)
        self.fc1 = nn.Linear(hidden_dim, 32)
        self.relu = nn.ReLU()
        self.dropout = nn.Dropout(dropout)
        self.fc2 = nn.Linear(32, 1)
    
    def forward(self, x):
        gru_out, _ = self.gru(x)
        last_hidden = gru_out[:, -1, :]
        out = self.fc1(last_hidden)
        out = self.relu(out)
        out = self.dropout(out)
        out = self.fc2(out).squeeze(-1)
        return torch.abs(out)

def load_data(csv_path):
    df = pd.read_csv(csv_path, parse_dates=['timestamp'])
    df = df[df['status_code'] == 200].sort_values('timestamp')
    times = df['timestamp'].values
    inter_arrivals = np.diff(times).astype('timedelta64[ms]').astype(float) / 1000.0
    return inter_arrivals

def train_model(model, train_loader, val_loader, epochs=100, lr=0.001, device='cpu'):
    model = model.to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=1e-5)
    criterion = nn.MSELoss()
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, 'min', patience=10, factor=0.5)
    
    train_losses = []
    val_losses = []
    best_val_loss = float('inf')
    patience_counter = 0
    
    print(f"  Training for {epochs} epochs...")
    
    for epoch in range(epochs):
        model.train()
        train_loss = 0.0
        for X_batch, y_batch in train_loader:
            X_batch, y_batch = X_batch.to(device), y_batch.to(device)
            
            optimizer.zero_grad()
            y_pred = model(X_batch)
            loss = criterion(y_pred, y_batch)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            
            train_loss += loss.item()
        
        train_loss /= len(train_loader)
        train_losses.append(train_loss)
        
        model.eval()
        val_loss = 0.0
        with torch.no_grad():
            for X_batch, y_batch in val_loader:
                X_batch, y_batch = X_batch.to(device), y_batch.to(device)
                y_pred = model(X_batch)
                loss = criterion(y_pred, y_batch)
                val_loss += loss.item()
        
        val_loss /= len(val_loader)
        val_losses.append(val_loss)
        
        scheduler.step(val_loss)
        
        if val_loss < best_val_loss:
            best_val_loss = val_loss
            patience_counter = 0
        else:
            patience_counter += 1
        
        if (epoch + 1) % 10 == 0:
            print(f"    Epoch {epoch+1}/{epochs}: Train={train_loss:.4f}, Val={val_loss:.4f}")
        
        if patience_counter >= 20:
            print(f"  Early stopping at epoch {epoch+1}")
            break
    
    return train_losses, val_losses

def plot_training_curve(train_losses, val_losses, outfile):
    fig, ax = plt.subplots(figsize=(10, 5))
    epochs = range(1, len(train_losses) + 1)
    
    ax.plot(epochs, train_losses, 'b-', label='Train loss', linewidth=2)
    ax.plot(epochs, val_losses, 'r-', label='Val loss', linewidth=2)
    
    ax.set_xlabel('Epoch', fontsize=12)
    ax.set_ylabel('MSE Loss', fontsize=12)
    ax.set_title('Neural TPP Training Curve', fontsize=13, fontweight='bold')
    ax.legend(fontsize=11)
    ax.grid(True, linestyle='--', alpha=0.4)
    
    plt.tight_layout()
    plt.savefig(outfile, dpi=150)
    plt.close()
    print(f"  Saved: {outfile}")

def evaluate(model, test_loader, device='cpu'):
    model.eval()
    predictions = []
    actuals = []
    
    with torch.no_grad():
        for X_batch, y_batch in test_loader:
            X_batch = X_batch.to(device)
            y_pred = model(X_batch)
            predictions.extend(y_pred.cpu().numpy())
            actuals.extend(y_batch.numpy())
    
    predictions = np.array(predictions)
    actuals = np.array(actuals)
    
    mae = np.mean(np.abs(predictions - actuals))
    rmse = np.sqrt(np.mean((predictions - actuals)**2))
    
    print(f"  Test MAE:  {mae:.4f} s")
    print(f"  Test RMSE: {rmse:.4f} s")
    
    return {'mae': mae, 'rmse': rmse, 'predictions': predictions, 'actuals': actuals}

def plot_predictions(predictions, actuals, outfile, n_show=50):
    n = min(n_show, len(predictions))
    indices = range(n)
    
    fig, ax = plt.subplots(figsize=(12, 5))
    ax.plot(indices, actuals[:n], 'g-', label='Actual', linewidth=2, marker='o', markersize=4)
    ax.plot(indices, predictions[:n], 'r--', label='Predicted', linewidth=2, marker='s', markersize=4)
    
    ax.set_xlabel('Request index', fontsize=12)
    ax.set_ylabel('Inter-arrival time (s)', fontsize=12)
    ax.set_title('Neural TPP — Predicted vs Actual Inter-Arrival Times', fontsize=13, fontweight='bold')
    ax.legend(fontsize=11)
    ax.grid(True, linestyle='--', alpha=0.4)
    
    plt.tight_layout()
    plt.savefig(outfile, dpi=150)
    plt.close()
    print(f"  Saved: {outfile}")

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python neural_tpp_v2.py <trace.csv>")
        sys.exit(1)
    
    csv_path = sys.argv[1]
    label = csv_path.replace('experiment_', '').replace('.csv', '')
    
    print(f"\n{'='*60}")
    print(f"NEURAL TPP TRAINING — {label}")
    print(f"{'='*60}")
    
    inter_arrivals = load_data(csv_path)
    print(f"  Loaded {len(inter_arrivals)} inter-arrival times")
    print(f"  Mean: {inter_arrivals.mean():.3f}s, Std: {inter_arrivals.std():.3f}s")
    
    seq_len = 10
    dataset = TPPDataset(inter_arrivals, seq_len=seq_len)
    
    train_size = int(0.7 * len(dataset))
    val_size = int(0.15 * len(dataset))
    test_size = len(dataset) - train_size - val_size
    
    train_data, val_data, test_data = torch.utils.data.random_split(
        dataset, [train_size, val_size, test_size], 
        generator=torch.Generator().manual_seed(42)
    )
    
    train_loader = DataLoader(train_data, batch_size=32, shuffle=True)
    val_loader = DataLoader(val_data, batch_size=32, shuffle=False)
    test_loader = DataLoader(test_data, batch_size=32, shuffle=False)
    
    print(f"  Train: {len(train_data)}, Val: {len(val_data)}, Test: {len(test_data)}")
    
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    model = NeuralTPP(hidden_dim=64, num_layers=2, dropout=0.2)
    print(f"  Model: {sum(p.numel() for p in model.parameters())} parameters on {device}")
    
    train_losses, val_losses = train_model(model, train_loader, val_loader, 
                                            epochs=100, lr=0.001, device=device)
    
    plot_training_curve(train_losses, val_losses, f'neural_tpp_training_curve_{label}.png')
    
    metrics = evaluate(model, test_loader, device=device)
    
    plot_predictions(metrics['predictions'], metrics['actuals'], 
                     f'neural_tpp_predictions_{label}.png', n_show=50)
    
    model_file = f'neural_tpp_model_{label}.pt'
    torch.save(model.state_dict(), model_file)
    print(f"  Saved: {model_file}")
    
    print(f"{'='*60}\n")
