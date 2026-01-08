"""
V5.1 Strategy Simulation Backtest
模擬 US100 IB Breakout + Retracement 策略
資金: $10,000
風險: 0.5% ($50 per trade)
R:R: 1:2
期間: 最近 60 天 (模擬兩個月的樣本)
"""

import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

def run_simulation():
    # 1. 獲取數據 (Nasdaq 100 Index)
    print("正在下載 US100 (^NDX) 歷史數據...")
    # 抓取 60天 15分K
    df = yf.download(tickers="^NDX", interval="15m", period="60d", progress=False)
    
    # 處理 MultiIndex columns (yfinance 新版特性)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
        
    df.index = df.index.tz_convert('America/New_York') # 轉為美東時間
    
    print(f"數據獲取完成: {len(df)} 根 K 線")
    print("-" * 50)

    # 初始設定
    balance = 10000.0
    risk_per_trade = 0.005 # 0.5%
    rr_ratio = 2.0
    
    trades = []
    daily_stats = {}
    
    # 按日期分組
    grouped = df.groupby(df.index.date)
    
    for date, day_data in grouped:
        # 排除假日或數據不足的天數
        if len(day_data) < 10: continue
        
        # 定義 IB 時間 (NY Time 09:30 - 10:30)
        # 對應 MT5 的 16:30 - 17:30
        ib_start = day_data.index[0].replace(hour=9, minute=30, second=0)
        ib_end = ib_start + timedelta(hours=1)
        
        ib_data = day_data[(day_data.index >= ib_start) & (day_data.index < ib_end)]
        
        if len(ib_data) < 4: continue # 確保有 4 根 15m
        
        ib_high = ib_data['High'].max()
        ib_low = ib_data['Low'].min()
        ib_range = ib_high - ib_low
        mid_point = (ib_high + ib_low) / 2
        
        # 1. 判斷突破 (Breakout)
        # 看 IB 之後的 K 線
        session_data = day_data[day_data.index >= ib_end]
        if len(session_data) == 0: continue
        
        bias = None
        
        # 檢查哪一邊先發生「收盤價突破」
        for i in range(len(session_data)):
            bar = session_data.iloc[i]
            if bar['Close'] > ib_high:
                bias = 'LONG'
                break
            elif bar['Close'] < ib_low:
                bias = 'SHORT'
                break
        
        if not bias:
            trades.append({'date': date, 'result': 'NO_BREAKOUT', 'pnl': 0, 'balance': balance})
            continue
            
        # 2. 模擬掛單 (Retracement Entry)
        # 假設我們在突破確認後，立即掛單
        # 實際上 V5 是突破後掛 Limit，等待價格回來
        
        entry_price = 0
        sl = mid_point
        tp = 0
        
        if bias == 'LONG':
            entry_price = ib_high - (ib_range * 0.25)
            risk_dist = entry_price - sl
            tp = entry_price + (risk_dist * rr_ratio)
        else: # SHORT
            entry_price = ib_low + (ib_range * 0.25)
            risk_dist = sl - entry_price
            tp = entry_price - (risk_dist * rr_ratio)
            
        # 檢查是否觸發掛單 & 盈虧
        # 我們遍歷突破之後的 K 線
        
        trade_status = 'PENDING'
        pnl = 0
        
        # 計算手數風險金額
        risk_amt = balance * risk_per_trade
        
        for i in range(len(session_data)):
            bar = session_data.iloc[i]
            
            # 狀態 1: 等待成交 (Filling)
            if trade_status == 'PENDING':
                if bias == 'LONG':
                    if bar['Low'] <= entry_price: # 價格回落，成交
                        trade_status = 'OPEN'
                else: # SHORT
                    if bar['High'] >= entry_price: # 價格反彈，成交
                        trade_status = 'OPEN'
            
            # 狀態 2: 持倉中 (Checking SL/TP)
            if trade_status == 'OPEN':
                if bias == 'LONG':
                    if bar['Low'] <= sl: # 止損
                        pnl = -risk_amt
                        trade_status = 'CLOSED_SL'
                        break
                    elif bar['High'] >= tp: # 止盈
                        pnl = risk_amt * rr_ratio
                        trade_status = 'CLOSED_TP'
                        break
                else: # SHORT
                    if bar['High'] >= sl: # 止損
                        pnl = -risk_amt
                        trade_status = 'CLOSED_SL'
                        break
                    elif bar['Low'] <= tp: # 止盈
                        pnl = risk_amt * rr_ratio
                        trade_status = 'CLOSED_TP'
                        break
        
        # 結算當日
        if trade_status == 'PENDING':
            res = 'MISSED_ENTRY' # 價格直接噴出，沒回調
        elif trade_status == 'OPEN':
            # 收盤強制平倉 (Time Exit)
            last_close = session_data.iloc[-1]['Close']
            if bias == 'LONG':
                raw_pnl_pts = last_close - entry_price
                risk_pts = entry_price - sl
            else:
                raw_pnl_pts = entry_price - last_close
                risk_pts = sl - entry_price
            
            # 比例計算 PnL
            ratio = raw_pnl_pts / risk_pts
            pnl = risk_amt * ratio
            res = 'TIME_EXIT'
        elif trade_status == 'CLOSED_TP':
            res = 'WIN'
        elif trade_status == 'CLOSED_SL':
            res = 'LOSS'
            
        balance += pnl
        trades.append({
            'date': date, 
            'type': bias, 
            'result': res, 
            'pnl': round(pnl, 2), 
            'balance': round(balance, 2)
        })

    # 生成報告
    df_res = pd.DataFrame(trades)
    if len(df_res) == 0:
        print("沒有交易紀錄")
        return

    print("\n" + "="*60)
    print("V5.1 策略回測報告 (US100, 最近60天數據)")
    print("="*60)
    print(f"初始本金: $10,000")
    print(f"最終權益: ${balance:.2f}")
    print(f"總盈虧  : ${balance - 10000:.2f} ({(balance-10000)/100:.2f}%)")
    print("-" * 60)
    
    total_trades = len(df_res[df_res['result'].isin(['WIN', 'LOSS', 'TIME_EXIT'])])
    wins = len(df_res[df_res['result'] == 'WIN'])
    losses = len(df_res[df_res['result'] == 'LOSS'])
    missed = len(df_res[df_res['result'] == 'MISSED_ENTRY'])
    
    win_rate = (wins / total_trades * 100) if total_trades > 0 else 0
    
    print(f"交易總數: {total_trades} (已成交)")
    print(f"勝場數  : {wins}")
    print(f"敗場數  : {losses}")
    print(f"未成交  : {missed} (踏空/Missed Entry)")
    print(f"勝率    : {win_rate:.2f}%")
    print("-" * 60)
    print("最近 10 筆交易紀錄:")
    print(df_res[['date', 'type', 'result', 'pnl', 'balance']].tail(10).to_string(index=False))
    print("="*60)
    
    # FTMO 評估
    max_dd = 0
    peak = 10000
    for bal in df_res['balance']:
        if bal > peak: peak = bal
        dd = (peak - bal) / peak * 100
        if dd > max_dd: max_dd = dd
        
    print(f"最大回撤 (Drawdown): {max_dd:.2f}% (FTMO Limit: 10%)")
    if max_dd < 10 and balance > 10000:
        print(">> FTMO 狀態: PASS / 安全 (持續獲利中)")
    elif max_dd >= 10:
        print(">> FTMO 狀態: FAIL (觸發最大虧損)")
    else:
        print(">> FTMO 狀態: 持平/小虧 (未爆倉)")

if __name__ == "__main__":
    run_simulation()
