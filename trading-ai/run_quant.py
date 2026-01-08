"""
Quant Portfolio Runner (Precision Fixed)
"""
print("DEBUG: Program Starting...")
import sys
import os
from pathlib import Path

project_root = str(Path(__file__).parent.absolute())
if project_root not in sys.path:
    sys.path.insert(0, project_root)

print(f"DEBUG: Working Dir: {os.getcwd()}")

try:
    import pandas as pd
except ImportError:
    sys.exit(1)

from quant_portfolio import QuantPortfolioEngine
from tools.download_data import download_crypto_ccxt, download_yfinance

def round_price(symbol, price):
    """根據商品類型調整價格精度"""
    if 'BTC' in symbol: return round(price, 1) # BTC 小數點 1 位
    if 'ETH' in symbol: return round(price, 2)
    if 'XAU' in symbol: return round(price, 2) # 黃金小數點 2 位
    if 'JPY' in symbol: return round(price, 3) # 日圓小數點 3 位
    return round(price, 5) # 其他外匯小數點 5 位

def run_quant_analysis():
    print("=== AI Quant System (Full Market Report) ===")
    
    engine = QuantPortfolioEngine()
    data_map = {}
    
    print("\n1. Fetching Market Data...")
    for symbol in engine.universe:
        print(f"  Fetching {symbol}...", end='\r')
        df = download_crypto_ccxt(symbol, '4h', days=120) 
        if df is None:
             y_symbol = symbol
             if 'XAU' in symbol: y_symbol = 'GC=F'
             elif 'GBP' in symbol: y_symbol = 'GBPUSD=X'
             elif 'EUR' in symbol: y_symbol = 'EURUSD=X'
             elif 'BTC' in symbol: y_symbol = 'BTC-USD'
             elif 'ETH' in symbol: y_symbol = 'ETH-USD'
             df = download_yfinance(y_symbol, '1h', '60d')
             
        if df is not None and not df.empty:
            data_map[symbol] = df
            print(f"  [OK] {symbol}")

    if not data_map: return

    print("\n2. Analyzing...")
    signals = engine.calculate_signals(data_map)
    
    # 輸出詳細全覽表
    print("\n" + "="*85)
    print(f"{'SYMBOL':<10} {'MOM_SCORE':<10} {'ADX':<6} {'AI_PROB':<8} {'SIGNAL':<8} {'WEIGHT':<8} {'ENTRY':<10}")
    print("-" * 85)
    
    for s in signals:
        prob_str = f"{s.pred_prob*100:.1f}%"
        sig_str = s.signal
        if s.signal != 'NONE':
            sig_str = f"* {s.signal}"
        
        # 顯示 Entry 價格 (使用修正後的精度)
        entry_val = round_price(s.symbol, s.entry_price)
        entry_str = f"{entry_val}" if s.signal != 'NONE' else "-"
            
        print(f"{s.symbol:<10} {s.momentum_score:>6.2f}     {s.adx:>4.0f}   {prob_str:<8} {sig_str:<8} {s.weight*100:>6.1f}%   {entry_str:<10}")
        
    print("="*85)
    print("\nDETAILED EXECUTION FOR SIGNALS:")
    print("-" * 60)
    has_signal = False
    for s in signals:
        if s.signal == 'NONE': continue
        has_signal = True
        
        # 精度修正
        entry_p = round_price(s.symbol, s.entry_price)
        sl_p = round_price(s.symbol, s.stop_loss)
        tp_p = round_price(s.symbol, s.take_profit)
        
        risk = abs(entry_p - sl_p)
        reward = abs(tp_p - entry_p)
        rr = reward / risk if risk > 0 else 0
        
        print(f"[{s.symbol}] {s.signal}")
        print(f"  Entry: {entry_p}")
        print(f"  SL   : {sl_p} (Risk {risk:.2f})")
        print(f"  TP   : {tp_p} (Reward {reward:.2f})")
        print(f"  R:R  : 1:{rr:.1f}")
        print("-" * 60)
        
    if not has_signal:
        print("No active signals.")

if __name__ == "__main__":
    run_quant_analysis()
