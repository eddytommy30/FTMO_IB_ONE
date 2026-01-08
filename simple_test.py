"""
Simple Test Script (Standalone)
不需要任何外部依賴 (除了 pandas/numpy)，直接驗證策略邏輯。
"""
import pandas as pd
import numpy as np
import random

def generate_data(days=60):
    """生成 60 天的 15m 模擬數據 (帶有趨勢和波動)"""
    print("正在生成模擬市場數據...")
    dates = pd.date_range(start='2024-01-01', periods=96*days, freq='15min')
    price = 1000.0
    data = []
    
    for i in range(len(dates)):
        # 模擬隨機漫步 + 日內波動
        hour = dates[i].hour
        volatility = 2.0 if 8 <= hour <= 16 else 0.5 # 白天波動大
        change = np.random.normal(0, volatility)
        price += change
        
        open_p = price
        high = price + abs(np.random.normal(0, volatility/2))
        low = price - abs(np.random.normal(0, volatility/2))
        close = price + np.random.normal(0, volatility/4)
        
        data.append([open_p, high, low, close])
        
    df = pd.DataFrame(data, columns=['open', 'high', 'low', 'close'], index=dates)
    return df

def run_strategy(df):
    """執行簡單突破策略"""
    print("正在執行策略回測...")
    balance = 100000
    position = 0 # 0: None, 1: Long, -1: Short
    entry_price = 0.0
    trades = []
    
    # 策略參數
    lookback = 20
    
    # 計算指標
    df['high_roll'] = df['high'].rolling(lookback).max().shift(1)
    df['low_roll'] = df['low'].rolling(lookback).min().shift(1)
    
    for i in range(lookback, len(df)):
        price = df['close'].iloc[i]
        high_break = df['high_roll'].iloc[i]
        low_break = df['low_roll'].iloc[i]
        timestamp = df.index[i]
        
        # 進場邏輯
        if position == 0:
            if price > high_break:
                position = 1
                entry_price = price
                print(f"[{timestamp}] LONG  @ {price:.2f}")
            elif price < low_break:
                position = -1
                entry_price = price
                print(f"[{timestamp}] SHORT @ {price:.2f}")
                
        # 出場邏輯 (簡單的固定點數止損止盈)
        elif position == 1:
            # Long Exit
            sl = entry_price - 10 # 10點止損
            tp = entry_price + 20 # 20點止盈
            if price <= sl or price >= tp:
                pnl = (price - entry_price) * 10 # 假設 10單位
                balance += pnl
                trades.append(pnl)
                print(f"[{timestamp}] CLOSE LONG @ {price:.2f} | PnL: {pnl:.2f}")
                position = 0
                
        elif position == -1:
            # Short Exit
            sl = entry_price + 10
            tp = entry_price - 20
            if price >= sl or price <= tp:
                pnl = (entry_price - price) * 10
                balance += pnl
                trades.append(pnl)
                print(f"[{timestamp}] CLOSE SHORT @ {price:.2f} | PnL: {pnl:.2f}")
                position = 0
                
    return balance, trades

if __name__ == "__main__":
    df = generate_data()
    final_balance, trades = run_strategy(df)
    
    print("\n" + "="*30)
    print(f"初始資金: 100000")
    print(f"最終資金: {final_balance:.2f}")
    print(f"總交易數: {len(trades)}")
    if trades:
        wins = [t for t in trades if t > 0]
        print(f"勝率: {len(wins)/len(trades)*100:.1f}%")
    print("="*30)

