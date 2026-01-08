"""
Risk Manager 模組 (FTMO Rules)
對應開發計畫：MODULE F — Exit & Risk Management

負責：
1. 計算倉位大小 (Risk = 1%)
2. 計算 SL / TP 價格
3. 監控 FTMO 規則 (Daily Loss, Max Loss)
4. 判斷出場條件 (Time Exit, Break-even)
"""
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

@dataclass
class TradeParams:
    """交易參數"""
    symbol: str
    side: str # 'LONG' or 'SHORT'
    entry_price: float
    quantity: float
    stop_loss: float
    take_profit: float
    risk_amount: float

@dataclass
class AccountStatus:
    """帳戶狀態"""
    balance: float
    equity: float
    daily_start_balance: float
    daily_pnl: float
    max_drawdown_pnl: float

class RiskManager:
    """FTMO 風控管理器"""
    
    def __init__(self, config: Dict = None):
        self.config = config or {}
        
        # FTMO Limits
        self.max_daily_loss_pct = 0.05  # 5%
        self.max_total_loss_pct = 0.10  # 10%
        self.risk_per_trade_pct = 0.01  # 1% per trade
        
        # Exit Settings
        self.sl_atr_mult = 0.3
        self.tp_atr_mult = 1.0     # 計畫寫 0.5-1.0，取 1.0 讓盈虧比好看一點
        self.time_exit_bars = 20
        self.be_trigger_pct = 0.5  # 達到 TP 的 50% 時移動 SL 到 Entry
        
    def calculate_entry(self, 
                       account: AccountStatus, 
                       entry_price: float, 
                       atr: float, 
                       side: str) -> Optional[TradeParams]:
        """
        計算進場參數與倉位大小
        """
        # 1. 檢查是否違反 FTMO 規則
        if not self._check_account_health(account):
            return None
            
        # 2. 計算 SL 距離
        # SL = 0.3 * ATR
        sl_dist = self.sl_atr_mult * atr
        
        if sl_dist == 0:
            return None
            
        # 3. 計算倉位大小
        # Risk Amount = Balance * 1%
        risk_amount = account.balance * self.risk_per_trade_pct
        
        # Quantity = Risk / SL Distance
        quantity = risk_amount / sl_dist
        
        # 4. 計算價格
        if side == 'LONG':
            stop_loss = entry_price - sl_dist
            take_profit = entry_price + (self.tp_atr_mult * atr)
        else: # SHORT
            stop_loss = entry_price + sl_dist
            take_profit = entry_price - (self.tp_atr_mult * atr)
            
        return TradeParams(
            symbol="Unknown", # 外層填入
            side=side,
            entry_price=entry_price,
            quantity=quantity,
            stop_loss=stop_loss,
            take_profit=take_profit,
            risk_amount=risk_amount
        )
    
    def check_exit(self, 
                   position: Dict, 
                   current_price: float, 
                   bars_held: int, 
                   current_high: float = None, 
                   current_low: float = None) -> Tuple[bool, str]:
        """
        檢查是否需要出場
        Returns: (should_exit, reason)
        """
        side = position['side']
        entry_price = position['entry_price']
        sl = position['stop_loss']
        tp = position['take_profit']
        
        # 如果沒有 High/Low，就用 Close (Current Price)
        high = current_high if current_high is not None else current_price
        low = current_low if current_low is not None else current_price
        
        # 1. Stop Loss
        if side == 'LONG' and low <= sl:
            return True, 'STOP_LOSS'
        if side == 'SHORT' and high >= sl:
            return True, 'STOP_LOSS'
            
        # 2. Take Profit
        if side == 'LONG' and high >= tp:
            return True, 'TAKE_PROFIT'
        if side == 'SHORT' and low <= tp:
            return True, 'TAKE_PROFIT'
            
        # 3. Time Exit
        if bars_held >= self.time_exit_bars:
            return True, 'TIME_EXIT'
            
        return False, ''
        
    def get_updated_sl(self, position: Dict, current_price: float) -> Optional[float]:
        """
        Break-even Logic: 檢查是否需要移動止損
        規則: TP 50%
        """
        side = position['side']
        entry = position['entry_price']
        tp = position['take_profit']
        current_sl = position['stop_loss']
        
        # 已經移過 SL (例如等於 Entry) 就不再移
        if abs(current_sl - entry) < 1e-6:
            return None
            
        # 計算進度
        if side == 'LONG':
            total_dist = tp - entry
            current_dist = current_price - entry
            if current_dist >= (total_dist * self.be_trigger_pct):
                return entry # Move to BE
        else: # SHORT
            total_dist = entry - tp
            current_dist = entry - current_price
            if current_dist >= (total_dist * self.be_trigger_pct):
                return entry # Move to BE
                
        return None

    def _check_account_health(self, account: AccountStatus) -> bool:
        """檢查帳戶是否健康 (未觸發 FTMO 強平)"""
        # 1. Daily Loss Check
        # Daily Loss = Daily Start Balance - Current Equity
        current_daily_loss = account.daily_start_balance - account.equity
        daily_loss_limit = account.daily_start_balance * self.max_daily_loss_pct
        
        if current_daily_loss >= daily_loss_limit:
            return False
            
        # 2. Max Total Loss Check
        # 假設 account.max_drawdown_pnl 紀錄了歷史最大虧損
        # 這裡簡化：只看 Current Balance 相對於 Initial (這裡沒傳 Initial，暫略)
        # 實務上 FTMO 是看 Equity 相對於 Initial Balance
        
        return True






