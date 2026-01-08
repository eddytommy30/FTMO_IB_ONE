"""
AI 交易助手主程式
整合所有模組，執行完整交易流程
"""
import sys
import os
from pathlib import Path
from datetime import datetime
import traceback

# 加入專案路徑
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from core.strategy_config import StrategyConfig
from data.data_fetcher import DataFetcher
from indicators.indicator_engine import IndicatorEngine
from core.llm_agent import LLMAgent
from core.trade_executor import TradeExecutor
from core.logger import Logger
from utils.scheduler import Scheduler


class TradingBot:
    """AI 交易機器人主類別"""
    
    def __init__(self, config_path: str = 'config.json'):
        """
        初始化交易機器人
        
        Args:
            config_path: 配置檔案路徑
        """
        print("=" * 50)
        print("AI 交易助手初始化中...")
        print("=" * 50)
        
        # 載入配置
        self.config = StrategyConfig(config_path)
        print(f"✓ 配置載入成功: {self.config.symbol} @ {self.config.interval}")
        
        # 初始化各模組
        self.data_fetcher = DataFetcher(self.config.data_source)
        print("✓ 資料獲取器初始化成功")
        
        self.indicator_engine = IndicatorEngine(self.config.indicators)
        print("✓ 指標引擎初始化成功")
        
        self.llm_agent = LLMAgent(self.config.llm_config, self.config)
        print("✓ LLM Agent 初始化成功")
        
        self.trade_executor = TradeExecutor(self.config, self.data_fetcher)
        print("✓ 交易執行器初始化成功")
        
        self.logger = Logger(log_dir='logs', log_format='csv')
        print("✓ 日誌記錄器初始化成功")
        
        # 風險控管狀態
        self.last_kline_timestamp = None
        self.processed_klines = set()
        
        print("=" * 50)
        print("初始化完成！")
        print("=" * 50)
    
    def run_trading_cycle(self):
        """執行一次完整的交易週期"""
        try:
            timestamp = datetime.now()
            print(f"\n[{timestamp.strftime('%Y-%m-%d %H:%M:%S')}] 開始交易週期")
            
            # 1. 獲取市場資料
            print("  → 獲取市場資料...")
            df = self.data_fetcher.fetch_ohlcv(
                self.config.symbol,
                self.config.interval,
                limit=200
            )
            
            if df.empty:
                print("  ✗ 無法獲取市場資料，跳過本次執行")
                return
            
            # 檢查是否為新的 K 線（防止重複處理）
            latest_timestamp = df.index[-1]
            if latest_timestamp in self.processed_klines:
                print(f"  → K 線 {latest_timestamp} 已處理過，跳過")
                return
            
            self.processed_klines.add(latest_timestamp)
            self.last_kline_timestamp = latest_timestamp
            
            print(f"  ✓ 獲取 {len(df)} 根 K 線資料")
            
            # 2. 計算技術指標
            print("  → 計算技術指標...")
            df_with_indicators = self.indicator_engine.calculate_all(df)
            latest_indicators = self.indicator_engine.get_latest_values(df_with_indicators)
            print(f"  ✓ 指標計算完成: {list(latest_indicators.keys())}")
            
            # 3. 獲取當前倉位與價格
            current_price = float(df['close'].iloc[-1])
            current_position = self.trade_executor.get_position()
            balance = self.trade_executor.get_balance()
            daily_pnl = self.trade_executor.daily_pnl
            
            print(f"  → 當前價格: {current_price:.2f}")
            print(f"  → 當前倉位: {current_position['side']} ({current_position['size']:.4f})")
            print(f"  → 當前餘額: {balance:.2f}")
            print(f"  → 單日盈虧: {daily_pnl:.2f}%")
            
            # 4. LLM 產生決策
            print("  → LLM 產生交易決策...")
            decision = self.llm_agent.generate_decision(
                df_with_indicators,
                latest_indicators,
                current_position
            )
            print(f"  ✓ 決策產生: {decision['action']} ({decision['size_pct']}%)")
            print(f"    理由: {decision.get('reason', 'N/A')}")
            
            # 5. 執行交易
            print("  → 執行交易...")
            execution_result = self.trade_executor.execute_decision(decision, current_price)
            
            if execution_result.get('success'):
                print(f"  ✓ 交易執行成功: {execution_result.get('action')}")
                if 'quantity' in execution_result:
                    print(f"    數量: {execution_result['quantity']:.4f}")
                    print(f"    金額: {execution_result['amount']:.2f}")
            else:
                print(f"  ✗ 交易執行失敗: {execution_result.get('reason')}")
            
            # 6. 記錄日誌
            print("  → 記錄日誌...")
            market_snapshot = {
                'open': float(df['open'].iloc[-1]),
                'high': float(df['high'].iloc[-1]),
                'low': float(df['low'].iloc[-1]),
                'close': float(df['close'].iloc[-1]),
                'volume': float(df['volume'].iloc[-1])
            }
            
            updated_position = self.trade_executor.get_position()
            updated_balance = self.trade_executor.get_balance()
            updated_daily_pnl = self.trade_executor.daily_pnl
            
            self.logger.log_decision(
                timestamp=timestamp,
                symbol=self.config.symbol,
                price=current_price,
                decision=decision,
                execution_result=execution_result,
                position=updated_position,
                balance=updated_balance,
                daily_pnl=updated_daily_pnl,
                indicators=latest_indicators,
                market_snapshot=market_snapshot
            )
            print("  ✓ 日誌記錄完成")
            
            # 7. 風險控管檢查
            self._check_risk_management(updated_position, current_price)
            
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 交易週期完成\n")
            
        except Exception as e:
            print(f"\n✗ 交易週期執行失敗: {str(e)}")
            traceback.print_exc()
    
    def _check_risk_management(self, position: dict, current_price: float):
        """風險控管檢查"""
        # 檢查停損停利
        if position['side'] != 'NONE' and position.get('stop_loss'):
            stop_loss = position['stop_loss']
            if position['side'] == 'LONG' and current_price <= stop_loss:
                print(f"  ⚠ 觸發停損: {current_price} <= {stop_loss}")
                self.trade_executor._close_position(current_price)
        
        if position['side'] != 'NONE' and position.get('take_profit'):
            take_profit = position['take_profit']
            if position['side'] == 'LONG' and current_price >= take_profit:
                print(f"  ⚠ 觸發停利: {current_price} >= {take_profit}")
                self.trade_executor._close_position(current_price)
    
    def start(self, use_scheduler: bool = True, run_immediately: bool = True):
        """
        啟動交易機器人
        
        Args:
            use_scheduler: 是否使用排程器（True）或手動執行（False）
            run_immediately: 是否立即執行一次
        """
        if use_scheduler:
            scheduler = Scheduler(self.config.interval, self.run_trading_cycle)
            scheduler.start(run_immediately=run_immediately)
            
            print("\n交易機器人已啟動（排程模式）")
            print("按 Ctrl+C 停止\n")
            
            try:
                # 保持主程式運行
                import time
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                print("\n\n收到停止訊號，正在關閉...")
                scheduler.stop()
                print("交易機器人已停止")
        else:
            # 手動執行一次
            self.run_trading_cycle()


def main():
    """主函數"""
    import argparse
    
    parser = argparse.ArgumentParser(description='AI 交易助手')
    parser.add_argument('--config', type=str, default='config.json', help='配置檔案路徑')
    parser.add_argument('--once', action='store_true', help='只執行一次，不使用排程器')
    parser.add_argument('--no-immediate', action='store_true', help='不立即執行，等待排程')
    
    args = parser.parse_args()
    
    try:
        bot = TradingBot(config_path=args.config)
        bot.start(
            use_scheduler=not args.once,
            run_immediately=not args.no_immediate
        )
    except Exception as e:
        print(f"\n✗ 啟動失敗: {str(e)}")
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()











