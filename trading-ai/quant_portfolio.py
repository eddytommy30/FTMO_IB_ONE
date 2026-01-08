"""
Quant Portfolio System (AI Enhanced + Precision Execution)
核心邏輯：多商品動能輪動 + ML 預測 + ATR 點位計算
"""
import pandas as pd
import numpy as np
from dataclasses import dataclass
from typing import Dict, List, Optional

try:
    from sklearn.ensemble import RandomForestClassifier
    HAS_SKLEARN = True
except ImportError:
    HAS_SKLEARN = False

@dataclass
class AssetSignal:
    symbol: str
    current_price: float
    momentum_score: float
    adx: float
    pred_prob: float 
    signal: str 
    weight: float
    # 新增：執行點位
    entry_price: float
    stop_loss: float
    take_profit: float
    atr: float

class MLPredictor:
    def __init__(self):
        self.model = RandomForestClassifier(n_estimators=100, max_depth=5, random_state=42)
        
    def prepare_features(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        # Features
        df['vol_short'] = df['close'].pct_change().rolling(5).std()
        df['vol_long'] = df['close'].pct_change().rolling(20).std()
        df['f_vol_ratio'] = df['vol_short'] / df['vol_long'].replace(0, 0.001)
        
        ma20 = df['close'].rolling(20).mean()
        # Use ATR for distance normalization
        high = df['high']
        low = df['low']
        close = df['close']
        tr = pd.concat([high-low, (high-close.shift(1)).abs(), (low-close.shift(1)).abs()], axis=1).max(axis=1)
        atr = tr.rolling(14).mean()
        
        df['f_dist_ma'] = (df['close'] - ma20) / atr.replace(0, 0.001)
        
        # RSI
        delta = df['close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
        rs = gain / loss.replace(0, 0.001)
        rsi = 100 - (100 / (1 + rs))
        df['f_rsi_vel'] = rsi.diff()
        
        df['f_ret_1'] = df['close'].pct_change()
        
        features = ['f_vol_ratio', 'f_dist_ma', 'f_rsi_vel', 'f_ret_1']
        df = df.dropna(subset=features)
        return df[features], df

    def train_and_predict(self, df: pd.DataFrame) -> float:
        if len(df) < 100: return 0.5
        X, clean_df = self.prepare_features(df)
        y = (clean_df['close'].shift(-1) > clean_df['close']).astype(int)
        
        if len(X) < 10: return 0.5
        
        X_train = X.iloc[:-1]
        y_train = y.iloc[:-1]
        X_latest = X.iloc[[-1]]
        
        try:
            self.model.fit(X_train, y_train)
            prob = self.model.predict_proba(X_latest)[0][1]
            return float(prob)
        except:
            return 0.5

class QuantPortfolioEngine:
    def __init__(self):
        self.universe = ['XAU/USDT', 'GBP/USDT', 'BTC/USDT', 'ETH/USDT', 'EUR/USDT']
        self.lookback = 20
        self.vol_target = 0.20
        # 優化：提高到 25 (只做強趨勢)
        self.adx_threshold = 25 
        self.ml_predictor = MLPredictor() if HAS_SKLEARN else None
        
    def calculate_signals(self, data_map: Dict[str, pd.DataFrame]) -> List[AssetSignal]:
        signals = []
        
        for symbol, df in data_map.items():
            if len(df) < 50: continue
            
            # Basic Indicators
            returns = df['close'].pct_change()
            mom_return = df['close'].pct_change(self.lookback)
            volatility = returns.rolling(self.lookback).std() * np.sqrt(252)
            momentum_score = mom_return / volatility.replace(0, 0.001)
            
            adx = self._calculate_adx(df)
            atr = self._calculate_atr(df)
            
            current_adx = adx.iloc[-1]
            current_score = momentum_score.iloc[-1]
            current_price = df['close'].iloc[-1]
            current_atr = atr.iloc[-1]
            
            # AI Prediction
            pred_prob = 0.5
            if self.ml_predictor:
                pred_prob = self.ml_predictor.train_and_predict(df)
            
            # Signal Logic (收緊版 High Precision)
            signal_type = 'NONE'
            if current_adx > self.adx_threshold:
                # 提高動能與 AI 門檻
                if current_score > 0.1 and pred_prob > 0.55:
                    signal_type = 'LONG'
                elif current_score < -0.1 and pred_prob < 0.45:
                    signal_type = 'SHORT'
            
            # Weighting
            current_vol = volatility.iloc[-1]
            raw_weight = 0
            if current_vol > 0:
                raw_weight = self.vol_target / current_vol
            final_weight = min(raw_weight, 0.35)
            if signal_type == 'NONE': final_weight = 0.0
            
            # --- Precision Execution (ATR-based Levels) ---
            entry = 0.0
            sl = 0.0
            tp = 0.0
            
            if signal_type == 'LONG':
                # Entry: Limit Buy at Price - 0.2 ATR (Slight pullback)
                # 如果動能極強 (MOM > 1.5)，則市價進場
                pullback = 0.0 if abs(current_score) > 1.5 else (0.2 * current_atr)
                entry = current_price - pullback
                
                # SL: Entry - 1.5 ATR
                sl = entry - (1.5 * current_atr)
                
                # TP: Entry + 3.0 ATR (RR 1:2)
                tp = entry + (3.0 * current_atr)
                
            elif signal_type == 'SHORT':
                pullback = 0.0 if abs(current_score) > 1.5 else (0.2 * current_atr)
                entry = current_price + pullback
                
                sl = entry + (1.5 * current_atr)
                tp = entry - (3.0 * current_atr)
                
            signals.append(AssetSignal(
                symbol=symbol,
                current_price=current_price,
                momentum_score=float(current_score),
                adx=float(current_adx),
                pred_prob=float(pred_prob),
                signal=signal_type,
                weight=float(final_weight),
                entry_price=float(entry),
                stop_loss=float(sl),
                take_profit=float(tp),
                atr=float(current_atr)
            ))
            
        signals.sort(key=lambda x: x.pred_prob if x.signal=='LONG' else (1-x.pred_prob), reverse=True)
        return signals

    def _calculate_adx(self, df, period=14):
        high = df['high']
        low = df['low']
        close = df['close']
        tr = pd.concat([high-low, (high-close.shift(1)).abs(), (low-close.shift(1)).abs()], axis=1).max(axis=1)
        atr = tr.rolling(period).mean()
        up = high.diff()
        down = -low.diff()
        plus_dm = np.where((up > down) & (up > 0), up, 0.0)
        minus_dm = np.where((down > up) & (down > 0), down, 0.0)
        plus_di = 100 * (pd.Series(plus_dm).rolling(period).mean() / atr)
        minus_di = 100 * (pd.Series(minus_dm).rolling(period).mean() / atr)
        dx = (abs(plus_di - minus_di) / (plus_di + minus_di).replace(0, 1)) * 100
        return dx.rolling(period).mean()
        
    def _calculate_atr(self, df, period=14):
        high = df['high']
        low = df['low']
        close = df['close']
        tr = pd.concat([high-low, (high-close.shift(1)).abs(), (low-close.shift(1)).abs()], axis=1).max(axis=1)
        return tr.rolling(period).mean()
