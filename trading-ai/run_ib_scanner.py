"""
US100 Initial Balance (IB) Scanner
專用：Nasdaq 100 (US100 / NQ)
時間：請在美股開盤 1 小時後執行 (夏令 22:30+, 冬令 23:30+)
功能：自動計算 IB 區間、判斷突破方向、生成掛單計畫
"""
print("DEBUG: IB Scanner Starting...")
import sys
import os
from pathlib import Path
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

project_root = str(Path(__file__).parent.absolute())
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from tools.download_data import download_yfinance

def run_ib_scanner():
    symbol = '^NDX' # Nasdaq 100
    display_name = "US100 (Nasdaq)"
    
    print(f"正在獲取 {display_name} 數據...")
    # 下載最近 5 天的 15m 數據，確保能抓到今天的
    df = download_yfinance(symbol, '15m', '5d')
    
    if df is None or len(df) < 10:
        print("[Error] 無法獲取數據，請檢查網路或市場是否休市。")
        return

    # 確保 datetime
    # Yahoo Finance 默認 index 就是 datetime，先檢查
    if not isinstance(df.index, pd.DatetimeIndex):
        # 嘗試從 column 恢復
        if 'datetime' in df.columns:
            df['datetime'] = pd.to_datetime(df['datetime'])
            df.set_index('datetime', inplace=True)
        elif 'timestamp' in df.columns:
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            df.set_index('timestamp', inplace=True)
        elif 'Date' in df.columns:
            df['Date'] = pd.to_datetime(df['Date'])
            df.set_index('Date', inplace=True)
            
    # 如果還是不行，最後嘗試 reset_index 再設
    if not isinstance(df.index, pd.DatetimeIndex):
        print("[Warning] Index is not DatetimeIndex, attempting to fix...")
        df = df.reset_index()
        if 'Datetime' in df.columns:
             df['Datetime'] = pd.to_datetime(df['Datetime'])
             df.set_index('Datetime', inplace=True)
        elif 'Date' in df.columns:
             df['Date'] = pd.to_datetime(df['Date'])
             df.set_index('Date', inplace=True)
             
    if not isinstance(df.index, pd.DatetimeIndex):
         print("[Error] 無法識別時間索引，請檢查數據格式。")
         return
            
    # 轉換為紐約時間 (如果是 UTC)
    # yfinance 默認通常是當底時間，這裡我們簡單判斷最後一根K線的時間
    last_dt = df.index[-1]
    print(f"最新數據時間: {last_dt}")
    
    # 抓取「今天」的 K 線
    # 判斷依據：最後一根 K 線的日期
    target_date = last_dt.date()
    today_data = df[df.index.date == target_date]
    
    if len(today_data) < 4:
        print(f"[Info] 今日 ({target_date}) 數據不足 4 根 (1小時)。")
        print("IB 尚未形成，請稍後再試。")
        return
        
    # 取前 4 根 K 線 (1小時) 計算 IB
    ib_bars = today_data.iloc[:4]
    ib_high = ib_bars['high'].max()
    ib_low = ib_bars['low'].min()
    ib_range = ib_high - ib_low
    
    # 計算關鍵點位
    mid_point = (ib_high + ib_low) / 2
    buy_entry = ib_high - (ib_range * 0.25)
    sell_entry = ib_low + (ib_range * 0.25)
    
    # 判斷目前價格位置
    current_price = today_data['close'].iloc[-1]
    
    # 判斷突破方向 (Bias)
    # 檢查開盤後至今的所有 K 線 (包含 IB 期之後的)
    bias = "NEUTRAL"
    breakout_status = "WAITING"
    
    # 檢查是否有任何一根 K 線收盤突破
    high_break = today_data[today_data['close'] > ib_high]
    low_break = today_data[today_data['close'] < ib_low]
    
    if len(high_break) > 0 and len(low_break) == 0:
        bias = "BULLISH (只做多)"
        breakout_status = "UPSIDE BREAKOUT CONFIRMED"
    elif len(low_break) > 0 and len(high_break) == 0:
        bias = "BEARISH (只做空)"
        breakout_status = "DOWNSIDE BREAKOUT CONFIRMED"
    elif len(high_break) > 0 and len(low_break) > 0:
        bias = "CHOPPY (震盪)"
        breakout_status = "BOTH SIDES BROKEN (觀望)"
    else:
        bias = "NEUTRAL"
        breakout_status = "INSIDE RANGE (等待突破)"

    print("\n" + "="*60)
    print(f"  US100 IB STRATEGY REPORT  [{target_date}]")
    print("="*60)
    print(f"IB High (壓力) : {ib_high:.2f}")
    print(f"IB Low  (支撐) : {ib_low:.2f}")
    print(f"IB Range (波動): {ib_range:.2f}")
    print(f"IB Mid   (中線): {mid_point:.2f}")
    print("-" * 60)
    print(f"目前價格       : {current_price:.2f}")
    print(f"市場狀態       : {breakout_status}")
    print(f"交易偏見       : {bias}")
    print("="*60)
    
        # 計算 Lot Size 建議
        # 針對使用者特定帳戶: $9,557 本金, 剩餘 5% 額度
        # 建議風險降至 0.5% (約 $47 USD) 以確保生存
        account_balance = 9557
        risk_percent = 0.005 # 0.5%
        risk_amount = account_balance * risk_percent
        
        print(">>> 執行計畫: LONG (做多)")
        print(f"  1. 掛單進場 (Limit Buy) : {buy_entry:.2f} (回調 25%)")
        print(f"  2. 止損設定 (Stop Loss) : {sl:.2f} (IB 中線)")
        print(f"  3. 止盈目標 (TP 1:2)    : {tp1:.2f} (最佳化參數)")
        print(f"  * 止損距離 (Risk Pts)   : {risk:.2f} 點")
        print("-" * 60)
        print(f"  [保命風控計算機 - 本金 ${account_balance}]")
        print(f"  * 單筆風險設定: 0.5% (${risk_amount:.2f})")
        print(f"  -------------------------------------------")
        print(f"  - CFD (1點=$1) 下單量   : {risk_amount/risk:.2f} Lots")
        print(f"  - Future (1點=$20) 口數 : {risk_amount/(risk*20):.2f} Contracts")
        print(f"  - Micro (1點=$2) 口數   : {risk_amount/(risk*2):.2f} Contracts")
        print(f"  -------------------------------------------")
        print(f"  注意：您只剩 5% 額度，請嚴格遵守 0.5% 風險！")
        
    elif "BEARISH" in bias:
        sl = mid_point
        risk = sl - sell_entry
        tp1 = sell_entry - risk * 2
        
        # 針對使用者特定帳戶
        account_balance = 9557
        risk_percent = 0.005 # 0.5%
        risk_amount = account_balance * risk_percent
        
        print(">>> 執行計畫: SHORT (做空)")
        print(f"  1. 掛單進場 (Limit Sell): {sell_entry:.2f} (反彈 25%)")
        print(f"  2. 止損設定 (Stop Loss) : {sl:.2f} (IB 中線)")
        print(f"  3. 止盈目標 (TP 1:2)    : {tp1:.2f} (最佳化參數)")
        print(f"  * 止損距離 (Risk Pts)   : {risk:.2f} 點")
        print("-" * 60)
        print(f"  [保命風控計算機 - 本金 ${account_balance}]")
        print(f"  * 單筆風險設定: 0.5% (${risk_amount:.2f})")
        print(f"  -------------------------------------------")
        print(f"  - CFD (1點=$1) 下單量   : {risk_amount/risk:.2f} Lots")
        print(f"  - Future (1點=$20) 口數 : {risk_amount/(risk*20):.2f} Contracts")
        print(f"  - Micro (1點=$2) 口數   : {risk_amount/(risk*2):.2f} Contracts")
        print(f"  -------------------------------------------")
        print(f"  注意：您只剩 5% 額度，請嚴格遵守 0.5% 風險！")
        
    elif "CHOPPY" in bias:
        print(">>> 警告: 上下皆破，今日市場混亂，建議停止交易 (No Trade)。")
        
    else:
        print(">>> 等待中: 尚未突破 IB 區間，請持續監控。")
        print(f"    - 等待收盤價 > {ib_high:.2f} -> 轉多")
        print(f"    - 等待收盤價 < {ib_low:.2f} -> 轉空")

    print("="*60)

if __name__ == "__main__":
    run_ib_scanner()

