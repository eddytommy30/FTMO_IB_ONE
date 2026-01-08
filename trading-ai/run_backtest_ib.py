"""
Initial Balance (IB) Strategy Backtest
策略邏輯：
1. 定義 IB：開盤後 1 小時 (1h K線第一根) 的高低點。
2. 突破偵測：確認突破方向。
3. 回調進場：在 IB 區間的 25% 處掛單。
4. 風控：SL 設在 IB 中線 (50%)，TP 設在 1:2。

適用：美股指數 (US100, US500)。
"""
print("DEBUG: IB Strategy Backtest Starting...")
import sys
import os
from pathlib import Path
import pandas as pd
import numpy as np
from datetime import datetime, time

project_root = str(Path(__file__).parent.absolute())
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from tools.download_data import download_crypto_ccxt, download_yfinance

class BacktesterIB:
    def __init__(self):
        # 測試目標：鎖定美股指數 (Yahoo Finance Ticker)
        # 測試變更：只做 US100
        self.universe = ['^NDX']
        self.open_hour = 13 # UTC 13:30 (冬令 14:30)
        
    def run(self):
        print("1. 準備數據 (1h, 365天)...")
        data_map = {}
        for symbol in self.universe:
            # 嘗試下載 1h 數據 (可回測 730 天)
            print(f"[YFinance] 下載 {symbol} (1h)...")
            df = download_yfinance(symbol, '1h', '365d') 
            
            if df is not None and len(df) > 100:
                # 確保 datetime 索引 (處理各種可能的列名)
                if not isinstance(df.index, pd.DatetimeIndex):
                    if 'datetime' in df.columns:
                        df['datetime'] = pd.to_datetime(df['datetime'])
                        df.set_index('datetime', inplace=True)
                    elif 'timestamp' in df.columns:
                        df['timestamp'] = pd.to_datetime(df['timestamp'])
                        df.set_index('timestamp', inplace=True)
                    elif 'Date' in df.columns:
                        df['Date'] = pd.to_datetime(df['Date'])
                        df.set_index('Date', inplace=True)
                        
                # 再次檢查並嘗試修復 (如果 index 仍然不是 DatetimeIndex)
                if not isinstance(df.index, pd.DatetimeIndex):
                    df = df.reset_index()
                    if 'Datetime' in df.columns:
                        df['Datetime'] = pd.to_datetime(df['Datetime'])
                        df.set_index('Datetime', inplace=True)
                    elif 'Date' in df.columns:
                        df['Date'] = pd.to_datetime(df['Date'])
                        df.set_index('Date', inplace=True)
                
                # 移除時區以便處理
                if df.index.tz is not None:
                    df.index = df.index.tz_localize(None)
                    
                data_map[symbol] = df
                print(f"  [OK] {symbol}: {len(df)} bars")

        if not data_map: return

        print("\n\n=== TEST: IB STRATEGY (Initial Balance) ===")
        self.run_ib_strategy(data_map)

    def run_ib_strategy(self, data_map):
        total_pnl = 0
        total_trades = 0
        win_count = 0
        
        for symbol, df in data_map.items():
            # 美股開盤時間: 09:30 NY Time
            # 使用 1h 數據時，每天的第一根 K 線通常包含 09:30 的開盤
            
            pnl_symbol = 0
            trades_symbol = 0
            wins_symbol = 0
            
            # 每天重置變數
            current_date = None
            ib_high = -1
            ib_low = 99999999
            ib_ready = False
            bias = None # 'LONG' or 'SHORT'
            position = None
            entry_price = 0
            sl = 0
            tp = 0
            
            # 遍歷每一根 K 線
            for i in range(len(df)):
                row = df.iloc[i]
                dt = row.name
                
                # 1. 新的一天偵測
                # 如果這根K線的日期與上一根不同，就是新的一天
                if current_date != dt.date():
                    current_date = dt.date()
                    ib_high = -1
                    ib_low = 99999999
                    ib_ready = False
                    bias = None
                    position = None 
                
                # 2. 定義 IB (開盤前 1 小時)
                # 使用 1h 數據時，每天的第一根 K 線 (09:30-10:30) 就是 IB
                
                day_bars = df[df.index.date == current_date]
                
                # 只要當天有數據，且是第一根
                if len(day_bars) > 0:
                    first_bar = day_bars.iloc[0]
                    # 簡單邏輯：當天的第一根 K 線即視為 IB
                    # 確保這是當天的第一根，且我們正在處理它
                    if dt == first_bar.name:
                        ib_high = first_bar['high']
                        ib_low = first_bar['low']
                        
                        ib_ready = True
                        ib_range = ib_high - ib_low
                        buy_entry = ib_high - (ib_range * 0.25)
                        sell_entry = ib_low + (ib_range * 0.25)
                        mid_point = (ib_high + ib_low) / 2

                # 3. 策略執行
                # 注意：因為我們用 1h K 線，當天第一根是 IB，所以從第二根開始交易
                # 我們必須確保 dt 不是第一根 K 線
                if ib_ready and position is None and len(day_bars) > 0 and dt != day_bars.index[0]:
                    # 偵測突破確立 Bias
                    if bias is None:
                        if row['close'] > ib_high:
                            bias = 'LONG'
                        elif row['close'] < ib_low:
                            bias = 'SHORT'
                    
                    # 偵測回調進場
                    if bias == 'LONG':
                        # 掛單在 buy_entry，如果最低價碰到就成交
                        if row['low'] <= buy_entry:
                            position = 'LONG'
                            entry_price = buy_entry
                            # 回歸正常策略 SL = 50% (中線)
                            sl = (ib_high + ib_low) / 2
                            
                            risk = entry_price - sl
                            tp = entry_price + (risk * 1.0) # 測試 1:1 RR
                            
                    elif bias == 'SHORT':
                        if row['high'] >= sell_entry:
                            position = 'SHORT'
                            entry_price = sell_entry
                            sl = (ib_high + ib_low) / 2
                            
                            risk = sl - entry_price
                            tp = entry_price - (risk * 1.0) # 測試 1:1 RR
                            
                # 4. 部位管理 (如果有持倉)
                if position:
                    closed = False
                    pnl = 0
                    
                    if position == 'LONG':
                        if row['low'] <= sl: # 止損
                            pnl = sl - entry_price
                            closed = True
                        elif row['high'] >= tp: # 止盈
                            pnl = tp - entry_price
                            closed = True
                    elif position == 'SHORT':
                        if row['high'] >= sl:
                            pnl = entry_price - sl
                            closed = True
                        elif row['low'] <= tp:
                            pnl = entry_price - tp
                            closed = True
                            
                    # 日內強制平倉 (Session End) - 假設收盤前
                    # 1h K線的最後一根通常是 15:30 (收盤 16:00)
                    if dt.hour == 15:
                        closed = True
                        if position == 'LONG': pnl = row['close'] - entry_price
                        else: pnl = entry_price - row['close']
                        
                    if closed:
                        pnl_symbol += pnl
                        trades_symbol += 1
                        if pnl > 0: wins_symbol += 1
                        position = None
                        bias = None # 一天只做一次或重置
                        ib_ready = False # 結束當天交易

            print(f"  {symbol:<10}: {trades_symbol} trades, PnL: {pnl_symbol:.2f} (Win: {wins_symbol})")
            total_pnl += pnl_symbol
            total_trades += trades_symbol
            win_count += wins_symbol
            
        print("-" * 30)
        win_rate = (win_count / total_trades * 100) if total_trades > 0 else 0
        print(f"總計: {total_trades} 筆交易")
        print(f"勝率: {win_rate:.2f}%")
        print(f"總盈虧: {total_pnl:.2f}")

if __name__ == "__main__":
    bt = BacktesterIB()
    bt.run()
