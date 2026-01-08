"""
Scheduler 模組
定時執行交易流程
"""
import schedule
import time
from datetime import datetime
from typing import Callable, Optional
import threading


class Scheduler:
    """定時任務排程器"""
    
    def __init__(self, interval: str, task_func: Callable):
        """
        初始化排程器
        
        Args:
            interval: K 線間隔（如 '5m', '1h'）
            task_func: 要執行的任務函數
        """
        self.interval = interval
        self.task_func = task_func
        self.running = False
        self.thread: Optional[threading.Thread] = None
    
    def _interval_to_schedule(self, interval: str) -> str:
        """
        將 K 線間隔轉換為 schedule 格式
        
        Args:
            interval: K 線間隔（如 '5m', '1h'）
        
        Returns:
            schedule 格式字串（如 '*/5 * * * *'）
        """
        # 簡化版：直接使用 schedule 的每 N 分鐘/小時
        if interval.endswith('m'):
            minutes = int(interval[:-1])
            return f"每 {minutes} 分鐘"
        elif interval.endswith('h'):
            hours = int(interval[:-1])
            return f"每 {hours} 小時"
        elif interval.endswith('d'):
            days = int(interval[:-1])
            return f"每 {days} 天"
        else:
            # 預設 5 分鐘
            return "每 5 分鐘"
    
    def _setup_schedule(self):
        """設定排程"""
        schedule.clear()
        
        if self.interval.endswith('m'):
            minutes = int(self.interval[:-1])
            schedule.every(minutes).minutes.do(self._run_task)
        elif self.interval.endswith('h'):
            hours = int(self.interval[:-1])
            schedule.every(hours).hours.do(self._run_task)
        elif self.interval.endswith('d'):
            days = int(self.interval[:-1])
            schedule.every(days).days.do(self._run_task)
        else:
            # 預設 5 分鐘
            schedule.every(5).minutes.do(self._run_task)
    
    def _run_task(self):
        """執行任務（包裝函數，加入錯誤處理）"""
        try:
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 開始執行交易任務...")
            self.task_func()
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 交易任務執行完成")
        except Exception as e:
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 交易任務執行失敗: {str(e)}")
            import traceback
            traceback.print_exc()
    
    def start(self, run_immediately: bool = False):
        """
        啟動排程器
        
        Args:
            run_immediately: 是否立即執行一次
        """
        if self.running:
            print("排程器已在運行中")
            return
        
        self._setup_schedule()
        self.running = True
        
        # 如果設定立即執行
        if run_immediately:
            self._run_task()
        
        # 在背景執行
        def run_scheduler():
            while self.running:
                schedule.run_pending()
                time.sleep(1)
        
        self.thread = threading.Thread(target=run_scheduler, daemon=True)
        self.thread.start()
        
        print(f"排程器已啟動，執行間隔: {self._interval_to_schedule(self.interval)}")
    
    def stop(self):
        """停止排程器"""
        self.running = False
        schedule.clear()
        print("排程器已停止")
    
    def run_once(self):
        """手動執行一次任務"""
        self._run_task()
    
    def get_next_run_time(self) -> Optional[datetime]:
        """獲取下次執行時間"""
        if not schedule.jobs:
            return None
        
        next_run = schedule.next_run()
        if next_run:
            return next_run
        return None











