"""
Market Analysis Tool
量化分析工具：用於統計最佳參數分佈
"""
import sys
import os
from pathlib import Path

# Add project root to path
project_root = str(Path(__file__).parent.parent.absolute())
if project_root not in sys.path:
    sys.path.insert(0, project_root)

import pandas as pd
import numpy as np
from data.data_fetcher import DataFetcher
from indicators.indicator_engine import IndicatorEngine

def analyze_market_stats(symbol='BTC/USDT', interval='15m', lookback_days=60):
    print(f"=== 開始量化分析: {symbol} ({interval}) ===")
    
    # 1. 獲取數據
    print("1. 獲取歷史數據...")
    fetcher = DataFetcher({'type': 'ccxt', 'exchange': 'binance'})
    try:
        # 15m K線，一天 96 根，60 天約 5760 根
        limit = 96 * lookback_days
        df = fetcher.fetch_ohlcv(symbol, interval, limit=limit)
    except Exception as e:
        print(f"無法獲取真實數據 ({e})，使用模擬數據進行演示...")
        df = _generate_mock_data(2000)

    # 2. 計算指標
    print("2. 計算基礎指標...")
    engine = IndicatorEngine()
    df = engine.calculate_all(df)
    
    # 補充 Z-score 和 Return
    df['next_return'] = df['close'].shift(-1) / df['close'] - 1
    # 標記是否反轉 (Mean Reversion Success)
    # 如果 Z-score > 0 (超買)，希望下根跌 (Return < 0)
    # 如果 Z-score < 0 (超賣)，希望下根漲 (Return > 0)
    
    # 3. 統計分析：Z-Score 與 反轉機率
    print("\n--- 統計結果 1: Z-Score 進場閾值分析 ---")
    thresholds = [2.0, 2.5, 3.0, 3.5, 4.0]
    
    for th in thresholds:
        # 分析做空 (超買)
        overbought = df[df['z_score'] > th]
        if len(overbought) > 0:
            win_rate = (overbought['next_return'] < 0).mean() * 100
            print(f"Z-Score > {th}: 樣本數 {len(overbought)}, 下根反轉機率(做空): {win_rate:.2f}%")
        
        # 分析做多 (超賣)
        oversold = df[df['z_score'] < -th]
        if len(oversold) > 0:
            win_rate = (oversold['next_return'] > 0).mean() * 100
            print(f"Z-Score < -{th}: 樣本數 {len(oversold)}, 下根反轉機率(做多): {win_rate:.2f}%")

    # 4. 統計分析：最佳 ATR Stop Loss
    # 假設我們在 Z-Score < -3.0 時做多，統計隨後 12 根 K 棒的最大回撤 (MAE - Maximum Adverse Excursion)
    print("\n--- 統計結果 2: 最佳 Stop Loss (MAE 分析) ---")
    entry_th = 3.0
    entries = df[df['z_score'] < -entry_th].index
    
    mae_values = []
    
    for idx in entries:
        # 取得進場後 12 根 K 棒
        loc = df.index.get_loc(idx)
        if loc + 12 >= len(df): continue
        
        future_window = df.iloc[loc+1:loc+13]
        entry_price = df.loc[idx, 'close']
        min_price = future_window['low'].min()
        atr = df.loc[idx, 'atr']
        
        # 計算最大回撤是多少 ATR
        if atr > 0:
            drawdown_atr = (entry_price - min_price) / atr
            mae_values.append(drawdown_atr)
            
    if mae_values:
        mae_series = pd.Series(mae_values)
        print(f"當 Z-Score < -{entry_th} 進場做多後:")
        print(f"平均回撤: {mae_series.mean():.2f} ATR")
        print(f"90% 的交易回撤不超過: {mae_series.quantile(0.90):.2f} ATR (建議 SL 設定值)")
        print(f"95% 的交易回撤不超過: {mae_series.quantile(0.95):.2f} ATR")
        print(f"最大回撤: {mae_series.max():.2f} ATR")
    else:
        print("樣本不足，無法統計 MAE")

def _generate_mock_data(n):
    index = pd.date_range(start='2024-01-01', periods=n, freq='15min')
    data = []
    price = 50000
    for _ in range(n):
        price += np.random.normal(0, 50)
        high = price + 20
        low = price - 20
        data.append([price, high, low, price, 1000])
    return pd.DataFrame(data, columns=['open', 'high', 'low', 'close', 'volume'], index=index)

if __name__ == "__main__":
    analyze_market_stats()


