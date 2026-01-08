"""
Quant Strategy Backtest (15m MTF Stress Test)
測試 15m 週期下的三種策略邏輯：
1. Momentum (順勢)
2. Mean Reversion (純逆勢)
3. MTF Mean Reversion (4H 順勢 + 15m 逆勢)
"""
print("DEBUG: 15m Backtest Starting...")
import sys
import os
from pathlib import Path
import pandas as pd
import numpy as np

project_root = str(Path(__file__).parent.absolute())
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from tools.download_data import download_crypto_ccxt, download_yfinance

class Backtester15m:
    def __init__(self):
        self.universe = ['BTC/USDT', 'ETH/USDT', 'GBP/USDT', 'XAU/USDT']
        
    def run(self):
        print("1. 準備數據...")
        data_map_15m = {}
        data_map_4h = {} # 用於 MTF 趨勢判斷
        
        for symbol in self.universe:
            # 15m data
            df_15 = download_crypto_ccxt(symbol, '15m', days=60)
            if df_15 is None:
                y_symbol = symbol
                if 'XAU' in symbol: y_symbol = 'GC=F'
                elif 'GBP' in symbol: y_symbol = 'GBPUSD=X'
                df_15 = download_yfinance(y_symbol, '15m', '60d')
            
            # 4h data (for trend filter)
            df_4 = download_crypto_ccxt(symbol, '4h', days=60)
            if df_4 is None:
                y_symbol = symbol
                if 'XAU' in symbol: y_symbol = 'GC=F'
                elif 'GBP' in symbol: y_symbol = 'GBPUSD=X'
                df_4 = download_yfinance(y_symbol, '1h', '60d') # Yahoo fallback 1h -> resample 4h later
                
            if df_15 is not None and len(df_15) > 1000:
                data_map_15m[symbol] = df_15
                # 簡單處理：如果沒有 4h，就用 15m resample 模擬
                if df_4 is None or len(df_4) < 100:
                    data_map_4h[symbol] = df_15.resample('4h').agg({
                        'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last'
                    }).dropna()
                else:
                    data_map_4h[symbol] = df_4
                    
                print(f"  [OK] {symbol}: 15m({len(df_15)}), 4h({len(data_map_4h[symbol])})")

        if not data_map_15m: return

        # print("\n\n=== TEST 2: 15m MEAN REVERSION (純逆勢) ===")
        # self.run_strategy(data_map_15m, data_map_4h, strategy_type='MEAN_REV')
        
        print("\n\n=== TEST 3: 15m MTF REVERSION (順大勢 + 逆小勢) ===")
        self.run_strategy(data_map_15m, data_map_4h, strategy_type='MTF_REV')

    def run_strategy(self, data_map_15m, data_map_4h, strategy_type):
        total_pnl = 0
        total_trades = 0
        win_count = 0
        
        for symbol, df in data_map_15m.items():
            df_4h = data_map_4h.get(symbol)
            
            # 計算 15m 指標
            df['ma'] = df['close'].rolling(20).mean()
            df['std'] = df['close'].rolling(20).std()
            df['atr'] = (df['high'] - df['low']).rolling(14).mean()
            
            # 計算 4h 趨勢 (Pre-calculate for speed)
            # 這裡需要對齊時間，為了回測簡單，我們用 reindex/ffill 把 4h 趨勢映射到 15m
            if df_4h is not None:
                df_4h['ema50'] = df_4h['close'].ewm(span=50).mean()
                df_4h['trend'] = np.where(df_4h['close'] > df_4h['ema50'], 1, -1)
                
                # Merge trend to 15m df
                
                # Force reset index and ensure datetime
                if 'timestamp' in df.columns:
                    df['datetime_idx'] = pd.to_datetime(df['timestamp'])
                elif 'datetime' in df.columns:
                    df['datetime_idx'] = pd.to_datetime(df['datetime'])
                else:
                    # If existing index might be datetime
                    df['datetime_idx'] = pd.to_datetime(df.index)
                
                if 'timestamp' in df_4h.columns:
                    df_4h['datetime_idx'] = pd.to_datetime(df_4h['timestamp'])
                elif 'datetime' in df_4h.columns:
                    df_4h['datetime_idx'] = pd.to_datetime(df_4h['datetime'])
                else:
                    df_4h['datetime_idx'] = pd.to_datetime(df_4h.index)

                # Set new index and sort
                df = df.set_index('datetime_idx').sort_index()
                df_4h = df_4h.set_index('datetime_idx').sort_index()

                # Normalize timezone
                if df.index.tz is not None: df.index = df.index.tz_localize(None)
                if df_4h.index.tz is not None: df_4h.index = df_4h.index.tz_localize(None)
                
                # 使用 asof join (找最近的過去時間點)
                df_trend = df_4h[['trend']].reindex(df.index, method='ffill')
                df['trend_4h'] = df_trend['trend']
            else:
                df['trend_4h'] = 0 # No trend info
            
            pnl_symbol = 0
            trades_symbol = 0
            wins_symbol = 0
            
            position = None
            entry_price = 0
            sl = 0
            tp = 0
            
            for i in range(50, len(df)):
                row = df.iloc[i]
                prev = df.iloc[i-1]
                
                # Check Exit
                if position:
                    closed = False
                    pnl = 0
                    if position == 'LONG':
                        if row['low'] <= sl:
                            pnl = sl - entry_price
                            closed = True
                        elif row['high'] >= tp:
                            pnl = tp - entry_price
                            closed = True
                    elif position == 'SHORT':
                        if row['high'] >= sl:
                            pnl = entry_price - sl
                            closed = True
                        elif row['low'] <= tp:
                            pnl = entry_price - tp
                            closed = True
                            
                    if closed:
                        pnl_symbol += pnl
                        trades_symbol += 1
                        if pnl > 0: wins_symbol += 1
                        position = None
                        continue
                        
                # Check Entry
                if position is None:
                    atr = prev['atr']
                    trend = row['trend_4h'] # 1=Bull, -1=Bear
                    
                    if strategy_type == 'MEAN_REV': # 舊邏輯 (不管趨勢)
                        if row['close'] < prev['ma'] - (2.5 * prev['std']):
                            position = 'LONG'
                            entry_price = row['close']
                            sl = entry_price - (2.0 * atr)
                            tp = prev['ma']
                        elif row['close'] > prev['ma'] + (2.5 * prev['std']):
                            position = 'SHORT'
                            entry_price = row['close']
                            sl = entry_price + (2.0 * atr)
                            tp = prev['ma']
                            
                    elif strategy_type == 'MTF_REV': # 新邏輯 (看趨勢)
                        # Long Condition: 15m Oversold AND 4h Bullish
                        if row['close'] < prev['ma'] - (2.5 * prev['std']) and trend == 1:
                            position = 'LONG'
                            entry_price = row['close']
                            sl = entry_price - (2.0 * atr)
                            tp = prev['ma']
                            
                        # Short Condition: 15m Overbought AND 4h Bearish
                        elif row['close'] > prev['ma'] + (2.5 * prev['std']) and trend == -1:
                            position = 'SHORT'
                            entry_price = row['close']
                            sl = entry_price + (2.0 * atr)
                            tp = prev['ma']

            print(f"  {symbol:<10}: {trades_symbol} trades, PnL: {pnl_symbol:.2f}")
            total_pnl += pnl_symbol
            total_trades += trades_symbol
            win_count += wins_symbol
            
        print("-" * 30)
        win_rate = (win_count / total_trades * 100) if total_trades > 0 else 0
        print(f"總計: {total_trades} 筆交易")
        print(f"勝率: {win_rate:.2f}%")
        print(f"總盈虧: {total_pnl:.2f}")

if __name__ == "__main__":
    bt = Backtester15m()
    bt.run()
