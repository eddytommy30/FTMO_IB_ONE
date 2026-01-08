"""
15m Mean Reversion Scanner (The Cash Generator)
核心邏輯：Bollinger Bands (2.5 SD) 逆勢策略
適用：15m 短線震盪盤
"""
print("DEBUG: 15m Reversion Scanner Starting...")
import sys
import os
from pathlib import Path
import pandas as pd
import numpy as np

project_root = str(Path(__file__).parent.absolute())
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from tools.download_data import download_crypto_ccxt, download_yfinance

def calculate_bollinger_bands(df, window=20, num_std=2.5):
    """計算布林通道"""
    sma = df['close'].rolling(window).mean()
    std = df['close'].rolling(window).std()
    upper = sma + (std * num_std)
    lower = sma - (std * num_std)
    return upper, lower, sma

def run_scanner():
    universe = ['BTC/USDT', 'ETH/USDT', 'GBP/USDT', 'XAU/USDT']
    print(f"Scanning Universe: {universe}...")
    
    print("\n" + "="*85)
    print(f"{'SYMBOL':<10} {'PRICE':<10} {'UPPER_BB':<10} {'LOWER_BB':<10} {'STATUS':<10} {'SIGNAL':<8}")
    print("-" * 85)
    
    for symbol in universe:
        # 下載 15m 數據
        df = download_crypto_ccxt(symbol, '15m', days=5) # 只需要最近幾天
        if df is None:
            y_symbol = symbol
            if 'XAU' in symbol: y_symbol = 'GC=F'
            elif 'GBP' in symbol: y_symbol = 'GBPUSD=X'
            df = download_yfinance(y_symbol, '15m', '5d')
            
        if df is None or len(df) < 50:
            continue
            
        # 計算指標
        upper, lower, sma = calculate_bollinger_bands(df)
        current_price = df['close'].iloc[-1]
        curr_upper = upper.iloc[-1]
        curr_lower = lower.iloc[-1]
        curr_sma = sma.iloc[-1]
        
        # 判斷狀態
        status = "NEUTRAL"
        signal = "-"
        
        # 1. 超買 (Overbought) -> 準備做空
        if current_price > curr_upper:
            status = "OVERBOUGHT"
            signal = "SHORT"
            
        # 2. 超賣 (Oversold) -> 準備做多
        elif current_price < curr_lower:
            status = "OVERSOLD"
            signal = "LONG"
            
        # 輸出
        print(f"{symbol:<10} {current_price:<10.2f} {curr_upper:<10.2f} {curr_lower:<10.2f} {status:<10} {signal:<8}")
        
        if signal != "-":
            print(f"  >>> ACTION: {signal} {symbol}")
            if signal == "LONG":
                print(f"      Entry: Market (Now)")
                print(f"      TP   : {curr_sma:.2f} (Mean Reversion)")
                print(f"      SL   : {current_price - (curr_sma - current_price):.2f} (Symmetrical Risk)")
            else:
                print(f"      Entry: Market (Now)")
                print(f"      TP   : {curr_sma:.2f} (Mean Reversion)")
                print(f"      SL   : {current_price + (current_price - curr_sma):.2f} (Symmetrical Risk)")
            print("-" * 60)

    print("="*85)
    print("\n策略邏輯：")
    print("1. 價格突破布林通道上軌 (2.5倍標準差) -> 過熱，做空回歸均線。")
    print("2. 價格跌破布林通道下軌 (2.5倍標準差) -> 超跌，做多回歸均線。")
    print("3. TP (止盈) 設在中間均線 (SMA20)。")

if __name__ == "__main__":
    run_scanner()

