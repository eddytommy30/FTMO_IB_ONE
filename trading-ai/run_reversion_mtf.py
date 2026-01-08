"""
15m Mean Reversion Scanner (MTF Confluence Version)
核心邏輯：順大勢 (4H)，逆小勢 (15m)
勝率優化版：只做符合大趨勢方向的逆勢單
"""
print("DEBUG: MTF Reversion Scanner Starting...")
import sys
import os
from pathlib import Path
import pandas as pd
import numpy as np

project_root = str(Path(__file__).parent.absolute())
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from tools.download_data import download_crypto_ccxt, download_yfinance

def get_trend_bias(symbol):
    """獲取 4H 大趨勢方向"""
    # 下載 4H 數據
    df = download_crypto_ccxt(symbol, '4h', days=30)
    if df is None:
        y_symbol = symbol
        if 'XAU' in symbol: y_symbol = 'GC=F'
        elif 'GBP' in symbol: y_symbol = 'GBPUSD=X'
        df = download_yfinance(y_symbol, '1h', '60d') # Yahoo fallback to 1h
        
    if df is None or len(df) < 50: return "NEUTRAL"
    
    # 計算 EMA50 (趨勢線)
    ema50 = df['close'].ewm(span=50).mean()
    current_price = df['close'].iloc[-1]
    current_ema = ema50.iloc[-1]
    
    # 判斷趨勢
    if current_price > current_ema:
        return "BULLISH" # 只做多
    elif current_price < current_ema:
        return "BEARISH" # 只做空
    return "NEUTRAL"

def calculate_bollinger_bands(df, window=20, num_std=2.5):
    sma = df['close'].rolling(window).mean()
    std = df['close'].rolling(window).std()
    upper = sma + (std * num_std)
    lower = sma - (std * num_std)
    return upper, lower, sma

def run_scanner():
    universe = ['BTC/USDT', 'ETH/USDT', 'GBP/USDT', 'XAU/USDT']
    
    print("\n" + "="*95)
    print(f"{'SYMBOL':<10} {'HTF_TREND':<10} {'PRICE':<10} {'UPPER_BB':<10} {'LOWER_BB':<10} {'STATUS':<10} {'SIGNAL':<8}")
    print("-" * 95)
    
    for symbol in universe:
        # 1. 取得大趨勢 (HTF Bias)
        trend = get_trend_bias(symbol)
        
        # 2. 取得 15m 數據
        df = download_crypto_ccxt(symbol, '15m', days=5)
        if df is None:
            y_symbol = symbol
            if 'XAU' in symbol: y_symbol = 'GC=F'
            elif 'GBP' in symbol: y_symbol = 'GBPUSD=X'
            df = download_yfinance(y_symbol, '15m', '5d')
            
        if df is None or len(df) < 50: continue
            
        # 3. 計算 15m 指標
        upper, lower, sma = calculate_bollinger_bands(df)
        current_price = df['close'].iloc[-1]
        curr_upper = upper.iloc[-1]
        curr_lower = lower.iloc[-1]
        curr_sma = sma.iloc[-1]
        
        # 4. 判斷訊號 (MTF Filtered)
        status = "NEUTRAL"
        signal = "-"
        
        # 原始訊號
        raw_signal = "-"
        if current_price > curr_upper:
            status = "OVERBOUGHT"
            raw_signal = "SHORT"
        elif current_price < curr_lower:
            status = "OVERSOLD"
            raw_signal = "LONG"
            
        # 濾網過濾
        if raw_signal == "LONG" and trend == "BULLISH":
            signal = "LONG" # 順大勢做多
        elif raw_signal == "SHORT" and trend == "BEARISH":
            signal = "SHORT" # 順大勢做空
        elif raw_signal != "-":
            signal = "(FILTERED)" # 逆大勢，過濾掉
            
        print(f"{symbol:<10} {trend:<10} {current_price:<10.2f} {curr_upper:<10.2f} {curr_lower:<10.2f} {status:<10} {signal:<8}")
        
        if signal == "LONG" or signal == "SHORT":
            print(f"  >>> ACTION: {signal} {symbol} (Confluence Confirmed)")
            if signal == "LONG":
                print(f"      Entry: Market")
                print(f"      TP   : {curr_sma:.2f}")
                print(f"      SL   : {current_price - (curr_sma - current_price):.2f}")
            else:
                print(f"      Entry: Market")
                print(f"      TP   : {curr_sma:.2f}")
                print(f"      SL   : {current_price + (current_price - curr_sma):.2f}")
            print("-" * 70)

    print("="*95)
    print("MTF 邏輯說明：")
    print("1. HTF_TREND: 基於 4H EMA50 判斷大趨勢。")
    print("2. SIGNAL: 只有當 15m 逆勢訊號 與 HTF 趨勢方向一致時，才允許進場。")
    print("3. (FILTERED): 代表 15m 有訊號，但逆大勢，為了安全過濾掉。")

if __name__ == "__main__":
    run_scanner()

