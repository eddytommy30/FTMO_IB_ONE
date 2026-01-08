"""
Data Fetcher 模組
支援從 ccxt 或 yfinance 獲取 K 線資料
"""
import pandas as pd
import ccxt
import yfinance as yf
from typing import Optional, Dict
from datetime import datetime, timedelta


class DataFetcher:
    """資料獲取器，支援多種資料來源"""
    
    def __init__(self, data_source: Dict):
        """
        初始化資料獲取器
        
        Args:
            data_source: 資料來源配置，包含 type, api_key, api_secret 等
        """
        self.data_source = data_source
        self.source_type = data_source.get('type', 'ccxt')
        self.exchange = None
        
        if self.source_type == 'ccxt':
            exchange_name = data_source.get('exchange', 'binance')
            self._init_ccxt(exchange_name)
    
    def _init_ccxt(self, exchange_name: str):
        """初始化 ccxt 交易所"""
        exchange_class = getattr(ccxt, exchange_name)
        config = {
            'enableRateLimit': True,
            'options': {'defaultType': 'spot'}
        }
        
        # 如果有 API 金鑰，加入配置
        if self.data_source.get('api_key'):
            config['apiKey'] = self.data_source.get('api_key')
            config['secret'] = self.data_source.get('api_secret')
        
        self.exchange = exchange_class(config)
    
    def _interval_to_ccxt(self, interval: str) -> str:
        """將標準間隔轉換為 ccxt 格式"""
        mapping = {
            '1m': '1m',
            '5m': '5m',
            '15m': '15m',
            '30m': '30m',
            '1h': '1h',
            '4h': '4h',
            '1d': '1d'
        }
        return mapping.get(interval, interval)
    
    def _interval_to_yfinance(self, interval: str) -> str:
        """將標準間隔轉換為 yfinance 格式"""
        mapping = {
            '1m': '1m',
            '5m': '5m',
            '15m': '15m',
            '30m': '30m',
            '1h': '1h',
            '1d': '1d'
        }
        return mapping.get(interval, '5m')
    
    def fetch_ohlcv(self, symbol: str, interval: str, limit: int = 200) -> pd.DataFrame:
        """
        獲取 OHLCV 資料
        
        Args:
            symbol: 交易對符號（如 BTCUSDT）
            interval: K 線間隔（如 5m, 1h）
            limit: 獲取數量（預設 200）
        
        Returns:
            DataFrame 包含 columns: timestamp, open, high, low, close, volume
        """
        if self.source_type == 'ccxt':
            return self._fetch_ccxt(symbol, interval, limit)
        elif self.source_type == 'yfinance':
            return self._fetch_yfinance(symbol, interval, limit)
        else:
            raise ValueError(f"不支援的資料來源類型: {self.source_type}")
    
    def _fetch_ccxt(self, symbol: str, interval: str, limit: int) -> pd.DataFrame:
        """使用 ccxt 獲取資料"""
        if not self.exchange:
            raise ValueError("ccxt 交易所未初始化")
        
        timeframe = self._interval_to_ccxt(interval)
        
        try:
            ohlcv = self.exchange.fetch_ohlcv(symbol, timeframe, limit=limit)
            df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            df.set_index('timestamp', inplace=True)
            return df
        except Exception as e:
            raise Exception(f"ccxt 獲取資料失敗: {str(e)}")
    
    def _fetch_yfinance(self, symbol: str, interval: str, limit: int) -> pd.DataFrame:
        """使用 yfinance 獲取資料（主要用於股票）"""
        # yfinance 需要將加密貨幣符號轉換
        # 例如 BTCUSDT -> BTC-USD
        if 'USDT' in symbol:
            ticker = symbol.replace('USDT', '-USD')
        else:
            ticker = symbol
        
        period_map = {
            '1m': '1d',
            '5m': '5d',
            '15m': '15d',
            '1h': '1mo',
            '1d': '1y'
        }
        
        period = period_map.get(interval, '5d')
        timeframe = self._interval_to_yfinance(interval)
        
        try:
            ticker_obj = yf.Ticker(ticker)
            df = ticker_obj.history(period=period, interval=timeframe)
            
            if df.empty:
                raise ValueError(f"無法獲取 {ticker} 的資料")
            
            # 重新命名欄位以符合標準格式
            df = df.rename(columns={
                'Open': 'open',
                'High': 'high',
                'Low': 'low',
                'Close': 'close',
                'Volume': 'volume'
            })
            
            # 只保留需要的欄位
            df = df[['open', 'high', 'low', 'close', 'volume']]
            
            # 限制數量
            if len(df) > limit:
                df = df.tail(limit)
            
            return df
        except Exception as e:
            raise Exception(f"yfinance 獲取資料失敗: {str(e)}")
    
    def get_latest_price(self, symbol: str) -> float:
        """獲取最新價格"""
        if self.source_type == 'ccxt':
            if not self.exchange:
                raise ValueError("ccxt 交易所未初始化")
            ticker = self.exchange.fetch_ticker(symbol)
            return float(ticker['last'])
        elif self.source_type == 'yfinance':
            ticker = symbol.replace('USDT', '-USD') if 'USDT' in symbol else symbol
            ticker_obj = yf.Ticker(ticker)
            data = ticker_obj.history(period='1d', interval='1m')
            if not data.empty:
                return float(data['Close'].iloc[-1])
            raise ValueError(f"無法獲取 {symbol} 的最新價格")
        else:
            raise ValueError(f"不支援的資料來源類型: {self.source_type}")

