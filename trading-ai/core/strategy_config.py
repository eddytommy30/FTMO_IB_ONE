"""
Strategy Config 模組
讀取與驗證策略配置
"""
import json
import os
from typing import Dict, Any, Optional
from pathlib import Path


class StrategyConfig:
    """策略配置管理器"""
    
    def __init__(self, config_path: str = 'config.json'):
        """
        初始化配置管理器
        
        Args:
            config_path: 配置檔案路徑
        """
        self.config_path = config_path
        self.config: Dict[str, Any] = {}
        self.load_config()
    
    def load_config(self):
        """載入配置檔案"""
        config_file = Path(self.config_path)
        
        if not config_file.exists():
            raise FileNotFoundError(f"配置檔案不存在: {self.config_path}")
        
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                self.config = json.load(f)
            
            # 驗證配置
            self._validate_config()
        except json.JSONDecodeError as e:
            raise ValueError(f"配置檔案 JSON 格式錯誤: {str(e)}")
        except Exception as e:
            raise Exception(f"載入配置失敗: {str(e)}")
    
    def _validate_config(self):
        """驗證配置完整性"""
        required_keys = [
            'symbol', 'interval', 'mode', 'max_position_pct',
            'indicators', 'llm'
        ]
        
        for key in required_keys:
            if key not in self.config:
                raise ValueError(f"配置缺少必要欄位: {key}")
        
        # 驗證數值範圍
        if not 0 < self.config['max_position_pct'] <= 100:
            raise ValueError("max_position_pct 必須在 0-100 之間")
        
        if 'max_daily_loss_pct' in self.config:
            if not 0 < self.config['max_daily_loss_pct'] <= 100:
                raise ValueError("max_daily_loss_pct 必須在 0-100 之間")
        
        # 驗證指標配置
        if not isinstance(self.config['indicators'], dict):
            raise ValueError("indicators 必須是字典格式")
        
        # 驗證 LLM 配置
        if not isinstance(self.config['llm'], dict):
            raise ValueError("llm 必須是字典格式")
        
        if 'provider' not in self.config['llm']:
            raise ValueError("llm 配置缺少 provider")
    
    def get(self, key: str, default: Any = None) -> Any:
        """獲取配置值"""
        keys = key.split('.')
        value = self.config
        
        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default
        
        return value
    
    @property
    def symbol(self) -> str:
        """交易對符號"""
        return self.config['symbol']
    
    @property
    def interval(self) -> str:
        """K 線間隔"""
        return self.config['interval']
    
    @property
    def mode(self) -> str:
        """交易模式 (paper/live)"""
        return self.config['mode']
    
    @property
    def max_position_pct(self) -> float:
        """最大倉位百分比"""
        return float(self.config['max_position_pct'])
    
    @property
    def allow_short(self) -> bool:
        """是否允許做空"""
        return self.config.get('allow_short', False)
    
    @property
    def max_daily_loss_pct(self) -> float:
        """單日最大虧損百分比"""
        return float(self.config.get('max_daily_loss_pct', 5.0))
    
    @property
    def cooldown_minutes(self) -> int:
        """冷卻時間（分鐘）"""
        return int(self.config.get('cooldown_minutes', 5))
    
    @property
    def min_stop_loss_pct(self) -> float:
        """最小停損百分比"""
        return float(self.config.get('min_stop_loss_pct', 1.0))
    
    @property
    def max_stop_loss_pct(self) -> float:
        """最大停損百分比"""
        return float(self.config.get('max_stop_loss_pct', 10.0))
    
    @property
    def indicators(self) -> Dict:
        """指標配置"""
        return self.config['indicators']
    
    @property
    def rules(self) -> list:
        """交易規則"""
        return self.config.get('rules', [])
    
    @property
    def llm_config(self) -> Dict:
        """LLM 配置"""
        return self.config['llm']
    
    @property
    def data_source(self) -> Dict:
        """資料來源配置"""
        return self.config.get('data_source', {'type': 'ccxt'})
    
    @property
    def exchange(self) -> str:
        """交易所名稱"""
        return self.config.get('exchange', 'binance')











