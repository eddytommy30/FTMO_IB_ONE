"""
Trade Executor 模組
執行交易操作（Paper mode / Live mode）
"""
from typing import Dict, Any, Optional
from datetime import datetime
import json


class TradeExecutor:
    """交易執行器"""
    
    def __init__(self, strategy_config: Any, data_fetcher: Any):
        """
        初始化交易執行器
        
        Args:
            strategy_config: 策略配置物件
            data_fetcher: 資料獲取器（用於獲取當前價格）
        """
        self.strategy_config = strategy_config
        self.data_fetcher = data_fetcher
        self.mode = strategy_config.mode
        
        # Paper mode 狀態
        self.balance = 10000.0  # 初始餘額（模擬）
        self.position = {
            'side': 'NONE',  # LONG, SHORT, NONE
            'size': 0.0,
            'entry_price': 0.0,
            'entry_time': None,
            'stop_loss': None,
            'take_profit': None
        }
        self.daily_pnl = 0.0
        self.last_trade_time = None
        
        # Live mode 會在未來實作
        if self.mode == 'live':
            raise NotImplementedError("Live mode 尚未實作，請使用 paper mode")
    
    def execute_decision(self, decision: Dict[str, Any], current_price: float) -> Dict[str, Any]:
        """
        執行交易決策
        
        Args:
            decision: LLM 產生的決策
            current_price: 當前市場價格
        
        Returns:
            執行結果字典
        """
        action = decision['action']
        size_pct = decision['size_pct']
        
        # 檢查冷卻時間
        if not self._check_cooldown():
            return {
                'success': False,
                'reason': '冷卻時間未到，跳過本次交易',
                'action': action
            }
        
        # 檢查單日虧損限制
        if not self._check_daily_loss_limit():
            return {
                'success': False,
                'reason': '已達到單日最大虧損限制',
                'action': action
            }
        
        if action == 'BUY':
            return self._execute_buy(size_pct, current_price, decision)
        elif action == 'SELL':
            return self._execute_sell(size_pct, current_price, decision)
        elif action == 'HOLD':
            return {
                'success': True,
                'action': 'HOLD',
                'reason': decision.get('reason', '保持觀望')
            }
        else:
            return {
                'success': False,
                'reason': f'未知的 action: {action}',
                'action': action
            }
    
    def _execute_buy(self, size_pct: float, price: float, decision: Dict[str, Any]) -> Dict[str, Any]:
        """執行買入操作"""
        # 如果已有持倉，先平倉
        if self.position['side'] != 'NONE':
            self._close_position(price)
        
        # 計算下單金額
        order_amount = self.balance * (size_pct / 100.0)
        
        # 計算可買數量（假設是現貨交易）
        quantity = order_amount / price
        
        # 更新倉位
        self.position = {
            'side': 'LONG',
            'size': quantity,
            'entry_price': price,
            'entry_time': datetime.now(),
            'stop_loss': decision.get('stop_loss'),
            'take_profit': decision.get('take_profit')
        }
        
        # 更新餘額（模擬）
        self.balance -= order_amount
        self.last_trade_time = datetime.now()
        
        return {
            'success': True,
            'action': 'BUY',
            'size_pct': size_pct,
            'quantity': quantity,
            'price': price,
            'amount': order_amount,
            'stop_loss': decision.get('stop_loss'),
            'take_profit': decision.get('take_profit'),
            'reason': decision.get('reason', '')
        }
    
    def _execute_sell(self, size_pct: float, price: float, decision: Dict[str, Any]) -> Dict[str, Any]:
        """執行賣出操作"""
        # 如果有持倉，平倉
        if self.position['side'] == 'LONG':
            return self._close_position(price)
        elif self.position['side'] == 'NONE':
            # 如果允許做空
            if self.strategy_config.allow_short:
                # 做空邏輯（簡化版）
                order_amount = self.balance * (size_pct / 100.0)
                quantity = order_amount / price
                
                self.position = {
                    'side': 'SHORT',
                    'size': quantity,
                    'entry_price': price,
                    'entry_time': datetime.now(),
                    'stop_loss': decision.get('stop_loss'),
                    'take_profit': decision.get('take_profit')
                }
                
                self.balance -= order_amount
                self.last_trade_time = datetime.now()
                
                return {
                    'success': True,
                    'action': 'SELL_SHORT',
                    'size_pct': size_pct,
                    'quantity': quantity,
                    'price': price,
                    'amount': order_amount,
                    'stop_loss': decision.get('stop_loss'),
                    'take_profit': decision.get('take_profit'),
                    'reason': decision.get('reason', '')
                }
            else:
                return {
                    'success': False,
                    'reason': '不允許做空，且當前無持倉可平倉',
                    'action': 'SELL'
                }
        else:
            # SHORT 持倉平倉
            return self._close_position(price)
    
    def _close_position(self, price: float) -> Dict[str, Any]:
        """平倉操作"""
        if self.position['side'] == 'NONE':
            return {
                'success': False,
                'reason': '當前無持倉可平倉'
            }
        
        entry_price = self.position['entry_price']
        size = self.position['size']
        
        # 計算盈虧
        if self.position['side'] == 'LONG':
            pnl = (price - entry_price) / entry_price * 100
            amount = size * price
        else:  # SHORT
            pnl = (entry_price - price) / entry_price * 100
            amount = size * price
        
        # 更新餘額
        self.balance += amount
        self.daily_pnl += pnl
        
        # 記錄平倉資訊
        close_info = {
            'success': True,
            'action': 'CLOSE',
            'side': self.position['side'],
            'entry_price': entry_price,
            'close_price': price,
            'size': size,
            'pnl': pnl,
            'amount': amount
        }
        
        # 重置倉位
        self.position = {
            'side': 'NONE',
            'size': 0.0,
            'entry_price': 0.0,
            'entry_time': None,
            'stop_loss': None,
            'take_profit': None
        }
        
        self.last_trade_time = datetime.now()
        
        return close_info
    
    def _check_cooldown(self) -> bool:
        """檢查冷卻時間"""
        if self.last_trade_time is None:
            return True
        
        cooldown_seconds = self.strategy_config.cooldown_minutes * 60
        time_diff = (datetime.now() - self.last_trade_time).total_seconds()
        
        return time_diff >= cooldown_seconds
    
    def _check_daily_loss_limit(self) -> bool:
        """檢查單日虧損限制"""
        max_loss = self.strategy_config.max_daily_loss_pct
        return self.daily_pnl >= -max_loss
    
    def get_position(self) -> Dict[str, Any]:
        """獲取當前倉位資訊"""
        position = self.position.copy()
        
        # 如果有持倉，計算當前盈虧
        if position['side'] != 'NONE' and self.data_fetcher:
            try:
                current_price = self.data_fetcher.get_latest_price(self.strategy_config.symbol)
                entry_price = position['entry_price']
                
                if position['side'] == 'LONG':
                    position['pnl'] = (current_price - entry_price) / entry_price * 100
                else:  # SHORT
                    position['pnl'] = (entry_price - current_price) / entry_price * 100
            except:
                position['pnl'] = 0.0
        else:
            position['pnl'] = 0.0
        
        return position
    
    def get_balance(self) -> float:
        """獲取當前餘額"""
        return self.balance
    
    def reset_daily_pnl(self):
        """重置單日盈虧（每日執行）"""
        self.daily_pnl = 0.0











