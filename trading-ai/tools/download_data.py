"""
Data Downloader Tool
負責下載真實歷史數據並存為 CSV，供回測系統使用。
解決 "空殼" 問題的第一步：獲取真實燃料。
"""
import sys
import os
from pathlib import Path

# Add project root to path
project_root = str(Path(__file__).parent.parent.absolute())
if project_root not in sys.path:
    sys.path.insert(0, project_root)

import pandas as pd
import yfinance as yf
import ccxt
import time

DATA_DIR = Path(project_root) / 'data' / 'storage'
DATA_DIR.mkdir(parents=True, exist_ok=True)

def download_crypto_ccxt(symbol='BTC/USDT', timeframe='15m', days=60):
    """嘗試從 Binance 下載數據 (CCXT)"""
    print(f"[CCXT] 嘗試下載 {symbol} ({timeframe})...")
    try:
        exchange = ccxt.binance()
        # 計算需要的 K 線數量
        # 15m: 96 candles/day
        limit = 1000 # Binance limit per request
        total_candles = 96 * days
        
        all_candles = []
        since = exchange.milliseconds() - (days * 24 * 60 * 60 * 1000)
        
        while len(all_candles) < total_candles:
            candles = exchange.fetch_ohlcv(symbol, timeframe, since=since, limit=limit)
            if not candles:
                break
            
            all_candles.extend(candles)
            since = candles[-1][0] + 1 # Next timestamp
            
            print(f"  已下載 {len(all_candles)} 根 K 線...")
            time.sleep(0.5) # Rate limit
            
            if len(candles) < limit:
                break
                
        if not all_candles:
            raise Exception("No data returned")
            
        df = pd.DataFrame(all_candles, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        return df
        
    except Exception as e:
        print(f"[CCXT] 下載失敗: {e}")
        return None

def download_yfinance(symbol='BTC-USD', interval='15m', period='60d'):
    """嘗試從 Yahoo Finance 下載數據"""
    print(f"[YFinance] 嘗試下載 {symbol} ({interval})...")
    try:
        ticker = yf.Ticker(symbol)
        df = ticker.history(period=period, interval=interval)
        
        if df.empty:
            raise Exception("Empty dataframe")
            
        # 格式整理
        df = df.reset_index()
        df.columns = [c.lower() for c in df.columns]
        
        # YFinance 的欄位通常是 Date, Open, High, Low, Close, Volume
        # 我們需要重新命名 Date -> timestamp
        rename_map = {'date': 'timestamp', 'datetime': 'timestamp'}
        df = df.rename(columns=rename_map)
        
        # 確保只有需要的欄位
        req_cols = ['timestamp', 'open', 'high', 'low', 'close', 'volume']
        # 有時候會有 'stock splits' 等欄位，過濾掉
        df = df[[c for c in req_cols if c in df.columns]]
        
        # 去除時區資訊 (避免後續計算問題)
        if 'timestamp' in df.columns:
             df['timestamp'] = df['timestamp'].dt.tz_localize(None)
             
        return df
        
    except Exception as e:
        print(f"[YFinance] 下載失敗: {e}")
        return None

def save_to_csv(df, filename):
    path = DATA_DIR / filename
    df.to_csv(path, index=False)
    print(f"✓ 數據已保存至: {path} (Rows: {len(df)})")
    return str(path)

if __name__ == "__main__":
    # 優先嘗試 CCXT (加密貨幣數據較準)
    df = download_crypto_ccxt('GBP/USDT', '15m', days=60)
    
    if df is None:
        # 失敗則嘗試 YFinance
        print("切換至 YFinance 備援...")
        df = download_yfinance('GBP-USD', '15m', period='60d')
        
    if df is not None and not df.empty:
        save_to_csv(df, 'GBP_USDT_15m.csv')
        print("\n下載完成！現在可以運行 main_system.py (記得修改它以讀取 CSV)")
    else:
        print("\n❌ 所有下載嘗試都失敗。請檢查網路連線。")

