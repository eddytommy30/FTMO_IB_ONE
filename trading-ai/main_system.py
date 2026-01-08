"""
FTMO Trading System - Main Entry Point
Strategy: London Breakout (GBP/USDT)
"""
import sys
import os
from pathlib import Path

# Add project root to path
project_root = str(Path(__file__).parent.absolute())
if project_root not in sys.path:
    sys.path.insert(0, project_root)

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import List, Dict, Optional
import traceback

# Import Modules
try:
    from indicators.indicator_engine import IndicatorEngine
    # 替換為 London Breakout
    from core.london_breakout import LondonBreakoutStrategy, MarketState
    from core.risk_manager import RiskManager, AccountStatus, TradeParams
    from data.data_fetcher import DataFetcher
except ImportError as e:
    print(f"CRITICAL ERROR: Failed to import modules. {e}")
    sys.exit(1)

class BacktestEngine:
    def __init__(self, symbol='GBP/USDT', initial_balance=100000):
        self.symbol = symbol
        self.initial_balance = initial_balance
        
        # Modules
        self.indicator_engine = IndicatorEngine()
        self.strategy = LondonBreakoutStrategy() # 使用新策略
        self.risk_manager = RiskManager()
        
        # State
        self.account = AccountStatus(
            balance=initial_balance,
            equity=initial_balance,
            daily_start_balance=initial_balance,
            daily_pnl=0.0,
            max_drawdown_pnl=0.0
        )
        self.position = None
        self.trades: List[Dict] = []
        
    def log(self, msg: str, timestamp=None):
        ts = timestamp if timestamp else "SYSTEM"
        print(f"[{ts}] {msg}")

    def run(self, days=60):
        """執行回測"""
        self.log(f"Starting London Breakout Backtest on {self.symbol}")
        
        # 1. 準備資料
        raw_df = None
        
        # 嘗試讀取本地 CSV
        csv_path = Path(project_root) / 'data' / 'storage' / 'GBP_USDT_15m.csv'
        if csv_path.exists():
            self.log(f"Loading local data from {csv_path}...")
            raw_df = pd.read_csv(csv_path)
            if 'timestamp' in raw_df.columns:
                raw_df['timestamp'] = pd.to_datetime(raw_df['timestamp'])
                raw_df.set_index('timestamp', inplace=True)
        else:
            # 嘗試下載
            try:
                self.log("Fetching live data...")
                fetcher = DataFetcher({'type': 'ccxt', 'exchange': 'binance'})
                raw_df = fetcher.fetch_ohlcv(self.symbol, '15m', limit=96*days)
            except Exception as e:
                self.log(f"Fetch failed: {e}. Generating Mock Data.")
                raw_df = self._generate_mock_data(2000)

        if raw_df is None or raw_df.empty:
            self.log("No data.")
            return

        # 2. 計算指標 (for ATR)
        df = self.indicator_engine.calculate_all(raw_df)
        
        # 3. 策略分析 (標記 Box 和 Breakout)
        self.log("Analyzing Market Structure (London Box)...")
        df = self.strategy.analyze_market(df)
        
        # 4. 逐根回測
        self.log("Running Simulation Loop...")
        
        for i in range(len(df)):
            if i < 50: continue
            
            row = df.iloc[i]
            timestamp = row.name
            current_price = row['close']
            atr = row['atr']
            
            # --- Position Management ---
            if self.position:
                self.position['bars_held'] += 1
                
                # Check Exit (SL/TP)
                should_exit, reason = self.risk_manager.check_exit(
                    self.position, current_price, self.position['bars_held'], 
                    row['high'], row['low']
                )
                
                # Time Exit (End of Day)
                # 簡單實作：如果在 16:00 之後還沒出場，強制出場
                # 需要取得時間 (假設 index 是 datetime)
                if timestamp.hour >= 16:
                    should_exit = True
                    reason = "TIME_EXIT_EOD"

                # Check Break-even
                new_sl = self.risk_manager.get_updated_sl(self.position, current_price)
                if new_sl:
                    self.position['stop_loss'] = new_sl
                
                if should_exit:
                    self._close_position(current_price, timestamp, reason)
            
            # --- Entry Logic ---
            if self.position is None:
                signal = row['signal']
                
                if signal != 'NONE':
                    # 使用 RiskManager 計算倉位
                    # 注意：這裡 SL 應該根據 Box 計算，RiskManager 目前用 ATR
                    # 我們可以覆寫 SL：Box High/Low
                    
                    params = self.risk_manager.calculate_entry(
                        self.account, current_price, atr, signal
                    )
                    
                    if params:
                        # 覆寫 SL 為 Box High/Low (反向突破點)
                        # 如果做多，SL = Box Low
                        # 如果做空，SL = Box High
                        box_h = row.get('box_high')
                        box_l = row.get('box_low')
                        
                        if pd.notna(box_h) and pd.notna(box_l):
                            if signal == 'LONG':
                                params.stop_loss = box_l
                            else:
                                params.stop_loss = box_h
                                
                            # 重新計算 Quantity based on new SL distance
                            sl_dist = abs(params.entry_price - params.stop_loss)
                            if sl_dist > 0:
                                params.quantity = params.risk_amount / sl_dist
                        
                        self._open_position(params, timestamp)

            # Daily Reset
            if i % 96 == 0:
                self.account.daily_start_balance = self.account.equity

    def _open_position(self, params: TradeParams, timestamp):
        self.position = {
            'side': params.side,
            'entry_price': params.entry_price,
            'quantity': params.quantity,
            'stop_loss': params.stop_loss,
            'take_profit': params.take_profit,
            'bars_held': 0,
            'entry_time': timestamp
        }
        self.log(f"OPEN {params.side} @ {params.entry_price:.2f} | SL: {params.stop_loss:.2f}", timestamp)

    def _close_position(self, price, timestamp, reason):
        side = self.position['side']
        entry = self.position['entry_price']
        qty = self.position['quantity']
        
        if side == 'LONG':
            pnl = (price - entry) * qty
        else:
            pnl = (entry - price) * qty
            
        self.account.balance += pnl
        self.account.equity = self.account.balance
        
        self.trades.append({'pnl': pnl, 'side': side, 'reason': reason})
        self.log(f"CLOSE {side} @ {price:.2f} | PnL: {pnl:.2f} ({reason})", timestamp)
        self.position = None

    def _generate_mock_data(self, n=2000):
        # ... (Same as before) ...
        # 這裡生成簡單的趨勢數據
        index = pd.date_range(start='2024-01-01', periods=n, freq='15min')
        data = []
        price = 1.2500
        for i in range(n):
            # 模擬倫敦時間波動變大
            hour = index[i].hour
            vol = 0.0005 if 7 <= hour <= 16 else 0.0001
            price += np.random.normal(0, vol)
            data.append([price, price+vol, price-vol, price, 1000])
        return pd.DataFrame(data, columns=['open', 'high', 'low', 'close', 'volume'], index=index)

if __name__ == "__main__":
    engine = BacktestEngine(symbol='GBP/USDT')
    engine.run()
    
    print("\n=== London Breakout Summary ===")
    print(f"Final Balance: {engine.account.balance:.2f}")
    print(f"Total Trades: {len(engine.trades)}")
    
    wins = [t for t in engine.trades if t['pnl'] > 0]
    if engine.trades:
        win_rate = len(wins) / len(engine.trades) * 100
        print(f"Win Rate: {win_rate:.1f}%")
