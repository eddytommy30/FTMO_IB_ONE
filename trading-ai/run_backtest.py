"""
Quant Strategy Backtest (Fixed 1:2 + Multi-Timeframe)
"""
print("DEBUG: Backtest Starting...")
import sys
import os
from pathlib import Path
import pandas as pd
import numpy as np

project_root = str(Path(__file__).parent.absolute())
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from quant_portfolio import QuantPortfolioEngine
from tools.download_data import download_crypto_ccxt, download_yfinance

class Backtester:
    def __init__(self):
        self.engine = QuantPortfolioEngine()
        
    def run(self):
        # 測試不同時間週期
        timeframes = ['1h', '4h', '1d']
        
        for tf in timeframes:
            print(f"\n\n========================================")
            print(f"   STARTING BACKTEST FOR TIMEFRAME: {tf}")
            print(f"========================================")
            self.run_timeframe(tf)

    def run_timeframe(self, tf):
        print(f"1. 準備 {tf} 數據...")
        data_map = {}
        # 根據 timeframe 調整下載天數
        days = 60 if tf == '1h' else (180 if tf == '4h' else 365)
        
        for symbol in self.engine.universe:
            df = download_crypto_ccxt(symbol, tf, days=days)
            if df is None:
                y_symbol = symbol
                if 'XAU' in symbol: y_symbol = 'GC=F'
                elif 'GBP' in symbol: y_symbol = 'GBPUSD=X'
                elif 'EUR' in symbol: y_symbol = 'EURUSD=X'
                elif 'BTC' in symbol: y_symbol = 'BTC-USD'
                elif 'ETH' in symbol: y_symbol = 'ETH-USD'
                df = download_yfinance(y_symbol, '1h' if tf=='1h' else '1d', '60d' if tf=='1h' else '1y')
                
            if df is not None and len(df) > 100:
                data_map[symbol] = df
                print(f"  [OK] {symbol}: {len(df)} bars")

        if not data_map: return

        print(f"\n2. 執行回測 ({tf})...")
        self.run_portfolio_backtest(data_map, tf)

    def run_portfolio_backtest(self, data_map, tf):
        min_len = min([len(df) for df in data_map.values()])
        start_idx = int(min_len * 0.5)
        
        total_pnl = 0
        win_count = 0
        loss_count = 0
        
        for symbol, df in data_map.items():
            df_test = df.iloc[start_idx:].reset_index(drop=True)
            
            position = None 
            entry_price = 0
            sl = 0
            tp = 0
            
            for i in range(50, len(df_test)):
                current_window = df_test.iloc[:i+1]
                current_price = current_window['close'].iloc[-1]
                
                # Check Exit (Fixed 1:2)
                if position:
                    pnl = 0
                    closed = False
                    
                    low = current_window['low'].iloc[-1]
                    high = current_window['high'].iloc[-1]
                    
                    if position == 'LONG':
                        if low <= sl:
                            pnl = sl - entry_price # Loss
                            closed = True
                        elif high >= tp:
                            pnl = tp - entry_price # Win
                            closed = True
                    elif position == 'SHORT':
                        if high >= sl:
                            pnl = entry_price - sl
                            closed = True
                        elif low <= tp:
                            pnl = entry_price - tp
                            closed = True
                            
                    if closed:
                        total_pnl += pnl
                        if pnl > 0: win_count += 1
                        else: loss_count += 1
                        position = None
                        continue
                
                # Check Entry
                if position is None:
                    if i % 5 == 0:
                        signals = self.engine.calculate_signals({symbol: current_window})
                        if not signals: continue
                        sig = signals[0]
                        
                        if sig.signal == 'LONG':
                            position = 'LONG'
                            entry_price = current_price
                            atr = sig.atr
                            sl = entry_price - (1.5 * atr)
                            tp = entry_price + (3.0 * atr)
                            
                        elif sig.signal == 'SHORT':
                            position = 'SHORT'
                            entry_price = current_price
                            atr = sig.atr
                            sl = entry_price + (1.5 * atr)
                            tp = entry_price - (3.0 * atr)

        print(f"\n=== 結果匯總 ({tf}) ===")
        total_trades = win_count + loss_count
        print(f"總交易次數: {total_trades}")
        if total_trades > 0:
            win_rate = win_count / total_trades * 100
            print(f"勝率 (Win Rate): {win_rate:.2f}%")
            print(f"總盈虧點數: {total_pnl:.2f}")
            if total_pnl > 0:
                print(f">> [獲利] 效率: {total_pnl/total_trades:.2f} 點/單")
            else:
                print(">> [虧損]")

if __name__ == "__main__":
    bt = Backtester()
    bt.run()
