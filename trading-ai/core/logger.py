"""
Logger 模組
記錄所有交易決策與執行結果
"""
import csv
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional
import pandas as pd


class Logger:
    """交易日誌記錄器"""
    
    def __init__(self, log_dir: str = 'logs', log_format: str = 'csv'):
        """
        初始化日誌記錄器
        
        Args:
            log_dir: 日誌目錄
            log_format: 日誌格式（csv 或 sqlite）
        """
        self.log_dir = Path(log_dir)
        self.log_format = log_format
        
        # 建立日誌目錄
        self.log_dir.mkdir(exist_ok=True)
        
        # CSV 檔案路徑
        self.csv_path = self.log_dir / 'decision_log.csv'
        
        # 初始化 CSV 檔案（如果不存在）
        if not self.csv_path.exists():
            self._init_csv()
    
    def _init_csv(self):
        """初始化 CSV 檔案，寫入標題行"""
        headers = [
            'timestamp',
            'symbol',
            'price',
            'action',
            'size_pct',
            'quantity',
            'amount',
            'stop_loss',
            'take_profit',
            'reason',
            'success',
            'position_side',
            'position_size',
            'position_pnl',
            'balance',
            'daily_pnl',
            'indicators',
            'market_data_snapshot'
        ]
        
        with open(self.csv_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(headers)
    
    def log_decision(self, timestamp: datetime, symbol: str, price: float,
                    decision: Dict[str, Any], execution_result: Dict[str, Any],
                    position: Dict[str, Any], balance: float, daily_pnl: float,
                    indicators: Dict[str, float], market_snapshot: Optional[Dict] = None):
        """
        記錄交易決策與執行結果
        
        Args:
            timestamp: 時間戳
            symbol: 交易對符號
            price: 當前價格
            decision: LLM 決策
            execution_result: 執行結果
            position: 當前倉位
            balance: 當前餘額
            daily_pnl: 單日盈虧
            indicators: 指標值
            market_snapshot: 市場資料快照（可選）
        """
        if self.log_format == 'csv':
            self._log_to_csv(
                timestamp, symbol, price, decision, execution_result,
                position, balance, daily_pnl, indicators, market_snapshot
            )
        else:
            raise ValueError(f"不支援的日誌格式: {self.log_format}")
    
    def _log_to_csv(self, timestamp: datetime, symbol: str, price: float,
                    decision: Dict[str, Any], execution_result: Dict[str, Any],
                    position: Dict[str, Any], balance: float, daily_pnl: float,
                    indicators: Dict[str, float], market_snapshot: Optional[Dict] = None):
        """記錄到 CSV 檔案"""
        row = [
            timestamp.isoformat(),
            symbol,
            price,
            decision.get('action', ''),
            decision.get('size_pct', 0),
            execution_result.get('quantity', 0) if execution_result.get('success') else 0,
            execution_result.get('amount', 0) if execution_result.get('success') else 0,
            decision.get('stop_loss') or '',
            decision.get('take_profit') or '',
            decision.get('reason', ''),
            execution_result.get('success', False),
            position.get('side', 'NONE'),
            position.get('size', 0),
            position.get('pnl', 0),
            balance,
            daily_pnl,
            json.dumps(indicators, ensure_ascii=False) if indicators else '',
            json.dumps(market_snapshot, ensure_ascii=False) if market_snapshot else ''
        ]
        
        with open(self.csv_path, 'a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(row)
    
    def get_recent_logs(self, limit: int = 100) -> pd.DataFrame:
        """
        獲取最近的日誌記錄
        
        Args:
            limit: 返回數量限制
        
        Returns:
            DataFrame
        """
        if not self.csv_path.exists():
            return pd.DataFrame()
        
        try:
            df = pd.read_csv(self.csv_path)
            return df.tail(limit)
        except Exception as e:
            print(f"讀取日誌失敗: {str(e)}")
            return pd.DataFrame()
    
    def get_daily_summary(self, date: Optional[datetime] = None) -> Dict[str, Any]:
        """
        獲取單日交易摘要
        
        Args:
            date: 日期（預設為今天）
        
        Returns:
            摘要字典
        """
        if date is None:
            date = datetime.now()
        
        date_str = date.strftime('%Y-%m-%d')
        
        if not self.csv_path.exists():
            return {
                'date': date_str,
                'total_trades': 0,
                'successful_trades': 0,
                'total_pnl': 0.0
            }
        
        try:
            df = pd.read_csv(self.csv_path)
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            df['date'] = df['timestamp'].dt.date
            
            target_date = date.date()
            daily_df = df[df['date'] == target_date]
            
            if daily_df.empty:
                return {
                    'date': date_str,
                    'total_trades': 0,
                    'successful_trades': 0,
                    'total_pnl': 0.0
                }
            
            successful = daily_df[daily_df['success'] == True]
            
            return {
                'date': date_str,
                'total_trades': len(daily_df),
                'successful_trades': len(successful),
                'total_pnl': float(daily_df['daily_pnl'].iloc[-1]) if 'daily_pnl' in daily_df.columns else 0.0,
                'actions': daily_df['action'].value_counts().to_dict()
            }
        except Exception as e:
            print(f"生成日摘要失敗: {str(e)}")
            return {
                'date': date_str,
                'total_trades': 0,
                'successful_trades': 0,
                'total_pnl': 0.0
            }

