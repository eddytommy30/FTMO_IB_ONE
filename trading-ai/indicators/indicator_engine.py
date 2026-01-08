"""
Indicator Engine 模組 (重構版 v2.0)
對應開發計畫：MODULE A — Market Data Layer

負責計算：
1. ATR(14): 波動基準
2. EMA50: 趨勢
3. VWAP (session): 偏離基準
4. SMA50 / STD50: Z-score 計算用
"""
import pandas as pd
import numpy as np
from typing import Dict

class IndicatorEngine:
    """技術指標計算引擎 - 專為均值回歸系統優化"""
    
    def __init__(self):
        pass
    
    def calculate_all(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        計算所有必要的技術指標
        
        Args:
            df: OHLCV DataFrame (必須包含 time, open, high, low, close, volume)
        """
        df = df.copy()
        
        # 1. 基礎指標
        df = self._calculate_atr(df, period=14)
        df = self._calculate_ema(df, period=50)
        df = self._calculate_sma_std(df, period=50) # 用於 Z-score
        
        # 2. VWAP (Session Based)
        # 假設資料已有 datetime index 或 time 欄位
        df = self._calculate_session_vwap(df)
        
        # 3. 衍生指標 (Z-score)
        # Z-score = (Close - SMA50) / STD50
        df['z_score'] = (df['close'] - df['sma50']) / df['std50']
        
        # 4. 輔助指標 (K棒大小等，用於 Module B/D)
        df['body_size'] = (df['close'] - df['open']).abs()
        df['upper_wick'] = df['high'] - df[['open', 'close']].max(axis=1)
        df['lower_wick'] = df[['open', 'close']].min(axis=1) - df['low']
        
        return df
    
    def _calculate_atr(self, df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
        """計算 ATR (Average True Range)"""
        high = df['high']
        low = df['low']
        close = df['close']
        
        # TR = Max(H-L, |H-Cp|, |L-Cp|)
        tr1 = high - low
        tr2 = (high - close.shift(1)).abs()
        tr3 = (low - close.shift(1)).abs()
        
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        # 使用 Wilder's Smoothing
        df['atr'] = tr.ewm(alpha=1/period, adjust=False).mean()
        
        return df

    def _calculate_ema(self, df: pd.DataFrame, period: int = 50) -> pd.DataFrame:
        """計算 EMA"""
        df[f'ema{period}'] = df['close'].ewm(span=period, adjust=False).mean()
        return df
    
    def _calculate_sma_std(self, df: pd.DataFrame, period: int = 50) -> pd.DataFrame:
        """計算 SMA 和 Rolling STD (用於 Z-score)"""
        df[f'sma{period}'] = df['close'].rolling(window=period).mean()
        df[f'std{period}'] = df['close'].rolling(window=period).std()
        return df

    def _calculate_session_vwap(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        計算 Session VWAP
        邏輯：每天 (或是特定 Session) 重置一次 VWAP
        """
        # 確保有時間資訊
        if not pd.api.types.is_datetime64_any_dtype(df.index):
            try:
                # 嘗試將 'time' 欄位轉為 index
                if 'time' in df.columns:
                    df['time'] = pd.to_datetime(df['time'])
                    df.set_index('time', inplace=False) # 這裡不取代原 df，僅供計算參考
                else:
                    # 如果真的沒有時間，退而求其次用 Rolling VWAP 代替 (雖不符合 Session 定義)
                    # 或是假設整段資料為一個 Session
                    pass
            except:
                pass

        # 簡單實作：每日重置 (Daily VWAP)
        # Cumulative (Volume * Price) / Cumulative Volume
        # 需要根據日期分組
        
        # 為了計算方便，先建立輔助欄位
        df['pv'] = df['close'] * df['volume']
        
        # 判斷是否為新的一天 (或是新的 Session)
        # 這裡預設以 index (datetime) 的日期變化為重置點
        # 如果 index 不是 datetime，則無法正確重置
        
        if pd.api.types.is_datetime64_any_dtype(df.index):
             # 依照日期分組計算 cumsum
            try:
                # 兼容不同 pandas 版本的 date 存取
                dates = df.index.date
                df['cum_pv'] = df.groupby(dates)['pv'].cumsum()
                df['cum_vol'] = df.groupby(dates)['volume'].cumsum()
            except Exception:
                # Fallback if grouping fails
                df['cum_pv'] = df['pv'].cumsum()
                df['cum_vol'] = df['volume'].cumsum()
        else:
            # 如果沒有時間索引，使用全局累積 (不推薦，但作為 fallback)
            df['cum_pv'] = df['pv'].cumsum()
            df['cum_vol'] = df['volume'].cumsum()
            
        df['vwap'] = df['cum_pv'] / df['cum_vol']
        
        # 清理暫存欄位
        df.drop(columns=['pv', 'cum_pv', 'cum_vol'], inplace=True)
        
        return df
