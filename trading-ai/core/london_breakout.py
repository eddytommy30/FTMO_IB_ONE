"""
London Breakout Strategy (London Daylight)
核心邏輯：
1. 定義亞洲-倫敦早盤箱型 (例如 03:00 - 07:00 London Time)
2. 等待突破 (07:00 - 09:00 之間)
3. 順勢進場，持有至倫敦收盤或止損
"""
import pandas as pd
import numpy as np
from dataclasses import dataclass
from typing import Dict, Optional, Tuple
from datetime import time

@dataclass
class MarketState:
    timestamp: pd.Timestamp
    price: float
    box_high: Optional[float]
    box_low: Optional[float]
    entry_signal: str # 'LONG', 'SHORT', 'NONE'
    reason: str

class LondonBreakoutStrategy:
    def __init__(self, config: Dict = None):
        self.config = config or {}
        
        # 時間設定 (預設 UTC，需根據資料源時區調整)
        # 假設資料源是 UTC，倫敦時間與 UTC 接近 (冬令同，夏令+1)
        # 這裡設定為參數，方便調整
        self.box_start_time = time(3, 0)  # 03:00
        self.box_end_time = time(7, 0)    # 07:00 (區間結束，開始尋找突破)
        self.entry_end_time = time(10, 0) # 10:00 (超過這時間就不進場了)
        self.exit_time = time(16, 0)      # 16:00 (強制出場)
        
    def analyze_market(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        執行策略分析
        """
        df = df.copy()
        
        # 確保有時間索引或欄位
        if not isinstance(df.index, pd.DatetimeIndex):
            if 'timestamp' in df.columns:
                df['timestamp'] = pd.to_datetime(df['timestamp'])
                df.set_index('timestamp', inplace=True)
            else:
                raise ValueError("DataFrame 必須包含時間索引或 timestamp 欄位")

        # 初始化欄位
        df['signal'] = 'NONE'
        df['box_high'] = np.nan
        df['box_low'] = np.nan
        df['reason'] = ''
        
        # 為了效能，我們按日分組處理 (但向量化較難處理跨日，這裡用簡單 Loop 或是 Groupby)
        # 簡單起見，我們用 Groupby Date 計算每日的 Box
        
        # 1. 標記時間視窗
        # 需要處理時區，這裡假設 index 已經是目標時區
        times = df.index.time
        
        # 建立每日的 Box
        # 邏輯：每天計算當天 03:00-07:00 的 High/Low
        
        # 找出在 Box 區間內的數據
        # 注意：這是向量化操作的難點，因為每天都要重算。
        # 我們可以用 resample('D') 來做，但更精確的是逐日處理
        
        unique_dates = np.unique(df.index.date)
        
        for date in unique_dates:
            # 取得當日數據
            day_data = df[df.index.date == date]
            
            # 定義 Box 區間
            box_mask = (day_data.index.time >= self.box_start_time) & (day_data.index.time < self.box_end_time)
            box_data = day_data[box_mask]
            
            if len(box_data) < 4: # 資料不足 (至少要幾根 K 線)
                continue
                
            box_high = box_data['high'].max()
            box_low = box_data['low'].min()
            
            # 將 Box 數值填入當日的所有 K 線 (或是只填入突破區間)
            # 我們填入 box_end_time 之後的 K 線
            fill_mask = (df.index.date == date) & (df.index.time >= self.box_end_time)
            df.loc[fill_mask, 'box_high'] = box_high
            df.loc[fill_mask, 'box_low'] = box_low
            
            # 2. 尋找突破 (Entry Window)
            entry_mask = (day_data.index.time >= self.box_end_time) & (day_data.index.time < self.entry_end_time)
            entry_candles = day_data[entry_mask]
            
            triggered = False # 當日只做一次
            
            for t, row in entry_candles.iterrows():
                if triggered: break
                
                # Check Long Breakout
                if row['close'] > box_high:
                    df.loc[t, 'signal'] = 'LONG'
                    df.loc[t, 'reason'] = f'Breakout High {box_high}'
                    triggered = True
                    
                # Check Short Breakout
                elif row['close'] < box_low:
                    df.loc[t, 'signal'] = 'SHORT'
                    df.loc[t, 'reason'] = f'Breakout Low {box_low}'
                    triggered = True
        
        return df

    def get_latest_state(self, df: pd.DataFrame) -> MarketState:
        """獲取最新狀態"""
        df_analyzed = self.analyze_market(df)
        last = df_analyzed.iloc[-1]
        
        return MarketState(
            timestamp=last.name,
            price=last['close'],
            box_high=last.get('box_high'),
            box_low=last.get('box_low'),
            entry_signal=last['signal'],
            reason=last['reason']
        )

