"""
Mean Reversion Strategy 核心模組
對應開發計畫：
- MODULE B: Market Regime Filter
- MODULE C: Event Detection
- MODULE D: Pause / Exhaustion Detection
- MODULE E: Entry Logic
"""
import pandas as pd
import numpy as np
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

@dataclass
class MarketState:
    """單一時間點的市場狀態（用於實盤/日誌）"""
    timestamp: pd.Timestamp
    price: float
    atr: float
    market_ok: bool
    event_active: bool
    pause_flag: bool
    entry_signal: str # 'LONG', 'SHORT', 'NONE'
    reason: str

class MeanReversionStrategy:
    """
    均值回歸策略邏輯核心
    原則：Deterministic, 風控優先, 避免趨勢起點
    """
    
    def __init__(self, config: Dict = None):
        self.config = config or {}
        # 參數設定 (從 config 讀取或使用預設)
        strat_params = self.config.get('strategy_params', {})
        self.ema_slope_threshold = strat_params.get('ema_slope_threshold', 0.5)
        self.z_score_threshold = strat_params.get('z_score_threshold', 3.5)
        self.large_k_body_atr_mult = strat_params.get('large_k_body_atr_mult', 1.5)
        self.event_atr_mult = strat_params.get('event_atr_mult', 2.0)
        self.entry_buffer_atr = strat_params.get('entry_buffer_atr', 0.3)
        self.rsi_divergence_period = strat_params.get('rsi_divergence_period', 10)
        
    def analyze_market(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        執行完整的市場分析流程 (向量化計算)
        
        Returns:
            DataFrame: 包含所有中間計算欄位與最終訊號
        """
        df = df.copy()
        
        # 預先檢查必要欄位 (由 IndicatorEngine 產生)
        # RSI 現在是必須的
        required_cols = ['atr', 'ema50', 'sma50', 'std50', 'z_score', 'vwap', 'RSI14']
        for col in required_cols:
            if col not in df.columns:
                # 嘗試找其他 RSI 欄位
                if col == 'RSI14':
                    rsi_cols = [c for c in df.columns if 'RSI' in c]
                    if rsi_cols:
                        df['RSI14'] = df[rsi_cols[0]]
                    else:
                        raise ValueError(f"缺少必要指標: {col}")
                else:
                    raise ValueError(f"缺少必要指標: {col}")

        # --- MODULE B: Market Regime Filter ---
        df = self._calculate_regime(df)
        
        # --- MODULE C: Event Detection ---
        df = self._detect_events(df)
        
        # --- MODULE D: Pause / Exhaustion ---
        df = self._detect_pause(df)
        
        # --- MODULE E: Entry Logic ---
        df = self._check_entry(df)
        
        return df

    def _calculate_regime(self, df: pd.DataFrame) -> pd.DataFrame:
        """IF 1: Market Regime Filter"""
        # 1. EMA Slope: (EMA50 - EMA50[1]) / ATR
        df['ema_diff'] = df['ema50'].diff()
        df['ema_slope'] = (df['ema_diff'] / df['atr']).abs()
        
        # 2. Large K: 定義為實體 > 1.5 * ATR
        df['body'] = (df['close'] - df['open']).abs()
        df['is_large_k'] = df['body'] > (self.large_k_body_atr_mult * df['atr'])
        
        # 3. Large K Count
        df['large_k_count'] = df['is_large_k'].astype(int).rolling(window=5).sum()
        
        # 4. Market OK
        condition_slope = df['ema_slope'] < self.ema_slope_threshold
        condition_z = df['z_score'].abs() < self.z_score_threshold
        condition_k = df['large_k_count'] <= 1
        
        df['market_ok'] = condition_slope & condition_z & condition_k
        
        return df

    def _detect_events(self, df: pd.DataFrame) -> pd.DataFrame:
        """Module C: Event Detection"""
        cond_body = df['body'] >= (self.event_atr_mult * df['atr'])
        cond_vwap = (df['close'] - df['vwap']).abs() >= (self.event_atr_mult * df['atr'])
        
        df['is_event'] = cond_body & cond_vwap & df['market_ok']
        
        df['event_high'] = np.where(df['is_event'], df['high'], np.nan)
        df['event_low'] = np.where(df['is_event'], df['low'], np.nan)
        
        df['last_event_high'] = df['event_high'].ffill()
        df['last_event_low'] = df['event_low'].ffill()
        
        df['event_active'] = df['last_event_high'].notna()
        
        return df

    def _detect_pause(self, df: pd.DataFrame) -> pd.DataFrame:
        """Module D: Pause / Exhaustion (IF 2)"""
        cond_small = df['body'] < (0.5 * df['atr'])
        cond_inside = (df['high'] <= df['high'].shift(1)) & (df['low'] >= df['low'].shift(1))
        cond_no_extreme = (df['high'] <= df['high'].rolling(2).max().shift(1)) & \
                          (df['low'] >= df['low'].rolling(2).min().shift(1))

        upper_wick = df['high'] - df[['open', 'close']].max(axis=1)
        lower_wick = df[['open', 'close']].min(axis=1) - df['low']
        safe_body = df['body'].replace(0, 0.00001)
        
        cond_wick_upper = (upper_wick / safe_body) > 1.5
        cond_wick_lower = (lower_wick / safe_body) > 1.5
        cond_wick = cond_wick_upper | cond_wick_lower
        
        df['pause_flag'] = cond_small | cond_inside | cond_no_extreme | cond_wick
        
        return df

    def _check_rsi_divergence(self, df: pd.DataFrame) -> Tuple[pd.Series, pd.Series]:
        """
        計算量化 RSI 背離
        Bullish Div: Price Low < Prev Low (in N) AND RSI > Prev Min RSI (in N)
        Bearish Div: Price High > Prev High (in N) AND RSI < Prev Max RSI (in N)
        """
        N = self.rsi_divergence_period
        
        # Price Extremes
        low_min = df['low'].rolling(window=N).min()
        high_max = df['high'].rolling(window=N).max()
        
        # RSI Extremes
        rsi = df['RSI14']
        rsi_min = rsi.rolling(window=N).min()
        rsi_max = rsi.rolling(window=N).max()
        
        # Logic: Current is local extreme, but momentum is weaker
        # Bullish: Current Low is new low, but Current RSI is NOT new low
        # 這裡簡化：只要當前價格接近 N 週期低點，但 RSI 顯著高於 N 週期最低 RSI
        
        is_price_low = df['low'] <= low_min * 1.001 # 允許一點誤差
        is_rsi_higher = rsi > rsi_min + 5 # RSI 至少高出 5 點
        
        bull_div = is_price_low & is_rsi_higher
        
        is_price_high = df['high'] >= high_max * 0.999
        is_rsi_lower = rsi < rsi_max - 5
        
        bear_div = is_price_high & is_rsi_lower
        
        return bull_div, bear_div

    def _check_entry(self, df: pd.DataFrame) -> pd.DataFrame:
        """Module E: Entry Logic (IF 3)"""
        df['signal'] = 'NONE'
        
        target_buy_price = df['last_event_low'] + (self.entry_buffer_atr * df['atr'])
        target_sell_price = df['last_event_high'] - (self.entry_buffer_atr * df['atr'])
        
        # 計算 RSI 背離
        bull_div, bear_div = self._check_rsi_divergence(df)
        
        # --- Long Logic ---
        long_cond = (
            df['market_ok'] &
            df['event_active'] & 
            df['pause_flag'] &
            bull_div &  # 新增：必須有量化背離
            (df['close'] <= target_buy_price)
        )
        
        # --- Short Logic ---
        short_cond = (
            df['market_ok'] & 
            df['event_active'] &
            df['pause_flag'] &
            bear_div & # 新增：必須有量化背離
            (df['close'] >= target_sell_price)
        )
        
        df.loc[long_cond, 'signal'] = 'LONG'
        df.loc[short_cond, 'signal'] = 'SHORT'
        
        return df

    def get_latest_state(self, df: pd.DataFrame) -> MarketState:
        """獲取最新的市場狀態 (用於實盤 Loop)"""
        processed_df = self.analyze_market(df)
        last = processed_df.iloc[-1]
        
        return MarketState(
            timestamp=last.name if isinstance(last.name, pd.Timestamp) else pd.Timestamp.now(),
            price=last['close'],
            atr=last['atr'],
            market_ok=bool(last['market_ok']),
            event_active=bool(last['event_active']),
            pause_flag=bool(last['pause_flag']),
            entry_signal=last['signal'],
            reason="Signal Generated" if last['signal'] != 'NONE' else "Wait"
        )
