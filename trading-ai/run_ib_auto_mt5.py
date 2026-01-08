"""
FTMO IB Strategy - MT5 Auto Trader V7.4 (Ghost & Click)
隱形守護版 - 支援無 CMD 運行、左鍵點擊還原

核心升級:
1. [Tray] 設定「顯示視窗」為預設動作，支援左鍵點擊/雙擊直接還原。
2. [Docs] 文件頭更新啟動方式 (pythonw)。
"""

import sys
import os
import json
import math
import time
import threading
import logging
import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
from logging.handlers import RotatingFileHandler
import pandas as pd
from datetime import datetime, timedelta
import MetaTrader5 as mt5

# Tray Imports
import pystray
from PIL import Image, ImageDraw

# --- 配置 ---
CONFIG = {
    "magic_number": 888010,     # V7.4
    "symbol": "US100.cash",
    "risk_percent": 0.5,
    "rr_ratio": 2.0,
    "max_daily_loss_percent": 2.0,
    "max_trades_per_day": 1,
    "market_open_hour": 16,
    "market_open_minute": 30,
    "check_interval": 1,
    "state_file": "bot_state_v7_4.json",
    "log_file": "ib_bot_v7_4.log"
}

# --- Log Setup ---
import queue
log_queue = queue.Queue()

class QueueHandler(logging.Handler):
    def emit(self, record):
        log_queue.put(self.format(record))

formatter = logging.Formatter('%(asctime)s [%(levelname)s] %(message)s', datefmt='%H:%M:%S')
queue_handler = QueueHandler()
queue_handler.setFormatter(formatter)

file_handler = RotatingFileHandler(CONFIG["log_file"], maxBytes=5*1024*1024, backupCount=3, encoding='utf-8')
file_handler.setFormatter(formatter)

logger = logging.getLogger()
logger.setLevel(logging.INFO)
if logger.hasHandlers(): logger.handlers.clear()
logger.addHandler(queue_handler)
logger.addHandler(file_handler)

# --- Logic Core ---
class BotLogic:
    def __init__(self, config):
        self.cfg = config
        self.symbol = config["symbol"]
        self.running = False
        self.state = self.load_state()
        self.status_msg = "系統就緒"
        self.status_color = "#FFFFFF"
        
    def load_state(self):
        default = {"last_trade_date": None, "trades_today": 0, "sod_equity": 0.0, "is_sod_recorded": False}
        if os.path.exists(self.cfg["state_file"]):
            try:
                with open(self.cfg["state_file"], 'r') as f:
                    data = json.load(f)
                    for k, v in default.items():
                        if k not in data: data[k] = v
                    return data
            except: pass
        return default

    def save_state(self):
        try:
            with open(self.cfg["state_file"], 'w') as f:
                json.dump(self.state, f)
        except: pass

    def connect(self):
        if not mt5.initialize(): 
            logger.error(f"MT5 初始化失敗: {mt5.last_error()}")
            return False
        
        candidates = [self.symbol, "US100", "USTEC", "NDX100", "NAS100"]
        for sym in candidates:
            if mt5.symbol_info(sym):
                self.symbol = sym
                mt5.symbol_select(sym, True)
                break
        
        info = mt5.symbol_info(self.symbol)
        if not info: 
            logger.error(f"找不到商品: {self.symbol}")
            return False
        
        self.tick_value = info.trade_tick_value
        self.tick_size = info.trade_tick_size
        self.vol_step = info.volume_step
        return True
    
    def get_filling_mode(self):
        info = mt5.symbol_info(self.symbol)
        if not info: return mt5.ORDER_FILLING_IOC
        modes = info.filling_mode
        if modes & mt5.SYMBOL_FILLING_RETURN: return mt5.ORDER_FILLING_RETURN
        if modes & mt5.SYMBOL_FILLING_FOK: return mt5.ORDER_FILLING_FOK
        if modes & mt5.SYMBOL_FILLING_IOC: return mt5.ORDER_FILLING_IOC
        return mt5.ORDER_FILLING_RETURN

    def get_server_time(self):
        tick = mt5.symbol_info_tick(self.symbol)
        if tick and tick.time > 0:
            return datetime.utcfromtimestamp(tick.time)
        return None
    
    def calculate_sod_reconstruct(self, server_time):
        sod_time = server_time.replace(hour=0, minute=0, second=0, microsecond=0)
        deals = mt5.history_deals_get(sod_time, server_time)
        realized = 0.0
        if deals:
            for d in deals:
                if d.entry == mt5.DEAL_ENTRY_OUT:
                    realized += d.profit + d.swap + d.commission
        acc = mt5.account_info()
        return acc.balance - realized

    def update_sod(self, server_time):
        today_str = str(server_time.date())
        if self.state["last_trade_date"] != today_str or not self.state["is_sod_recorded"]:
            logger.info(f"偵測到新的一天 ({today_str})，正在計算 SOD 風控基準...")
            sod = self.calculate_sod_reconstruct(server_time)
            self.state["sod_equity"] = sod
            logger.info(f"SOD Equity (回推): ${sod:.2f}")
            self.state["last_trade_date"] = today_str
            self.state["trades_today"] = 0
            self.state["is_sod_recorded"] = True
            self.save_state()

    def check_risk(self, account):
        sod = self.state["sod_equity"]
        if sod <= 0: return True
        limit = sod * (1 - self.cfg["max_daily_loss_percent"]/100)
        if account.equity < limit:
            logger.critical(f"風控觸發! 目前淨值 {account.equity:.2f} < 限制 {limit:.2f}")
            self.emergency_close()
            return False
        return True

    def emergency_close(self):
        logger.critical("執行緊急清算程序 (LIQUIDATION)...")
        orders = mt5.orders_get(symbol=self.symbol)
        if orders:
            for o in orders:
                if o.magic == self.cfg["magic_number"]:
                    mt5.order_send({"action": mt5.TRADE_ACTION_REMOVE, "order": o.ticket})
        positions = mt5.positions_get(symbol=self.symbol)
        if positions:
            for p in positions:
                if p.magic == self.cfg["magic_number"]:
                    type_c = mt5.ORDER_TYPE_SELL if p.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY
                    price = mt5.symbol_info_tick(self.symbol).bid if type_c == mt5.ORDER_TYPE_SELL else mt5.symbol_info_tick(self.symbol).ask
                    mt5.order_send({
                        "action": mt5.TRADE_ACTION_DEAL, "symbol": self.symbol, "volume": p.volume,
                        "type": type_c, "position": p.ticket, "price": price, 
                        "magic": self.cfg["magic_number"], "type_filling": self.get_filling_mode()
                    })
        self.running = False
        self.status_msg = "已停止 (風控強制觸發)"
        self.status_color = "#FF0000"

    def calculate_lots(self, entry, sl, balance):
        if entry == sl: return 0.0
        risk_amt = balance * (self.cfg["risk_percent"] / 100)
        loss_per_lot = (abs(entry - sl) / self.tick_size) * self.tick_value
        if loss_per_lot <= 0: return 0.0
        raw = risk_amt / loss_per_lot
        steps = math.floor(raw / self.vol_step)
        lots = steps * self.vol_step
        info = mt5.symbol_info(self.symbol)
        return max(info.volume_min, min(lots, info.volume_max))

    def loop(self):
        logger.info("機器人已啟動，監控市場中...")
        if not self.connect():
            self.running = False
            self.status_msg = "連線失敗 (請檢查 MT5)"
            self.status_color = "#FF0000"
            return

        while self.running:
            try:
                time.sleep(1)
                if not mt5.terminal_info():
                    if not self.connect(): continue

                st = self.get_server_time()
                if not st: 
                    self.status_msg = "等待數據..."
                    self.status_color = "#FFFF00"
                    continue
                
                self.update_sod(st)
                acc = mt5.account_info()
                if not self.check_risk(acc): break
                
                if self.state["trades_today"] >= self.cfg["max_trades_per_day"]:
                    self.status_msg = "今日交易已完成"
                    self.status_color = "#00FF00"
                    continue
                
                orders = mt5.orders_get(symbol=self.symbol)
                pos = mt5.positions_get(symbol=self.symbol)
                has_active = False
                if orders:
                    for o in orders:
                        if o.magic == self.cfg["magic_number"]: has_active = True
                if pos:
                    for p in pos:
                        if p.magic == self.cfg["magic_number"]: has_active = True
                
                if has_active:
                    self.status_msg = "監控中 (已有訂單/持倉)"
                    self.status_color = "#00FFFF"
                    continue

                ib_start = st.replace(hour=self.cfg["market_open_hour"], minute=self.cfg["market_open_minute"], second=0)
                ib_end = ib_start + timedelta(hours=1)
                
                if st < ib_start:
                    diff = ib_start - st
                    self.status_msg = f"等待開盤 (倒數 {str(diff).split('.')[0]})"
                    self.status_color = "#AAAAAA"
                    continue
                elif st < ib_end:
                    self.status_msg = f"IB 數據收集期間 ({st.strftime('%H:%M')} < {ib_end.strftime('%H:%M')})"
                    self.status_color = "#FFA500"
                    continue
                
                self.status_msg = f"監控突破中... (Server: {st.strftime('%H:%M:%S')})"
                self.status_color = "#FFFFFF"

                rates = mt5.copy_rates_range(self.symbol, mt5.TIMEFRAME_M15, ib_start, ib_end)
                if rates is None or len(rates) != 4: continue
                
                df = pd.DataFrame(rates)
                ib_h = df['high'].max()
                ib_l = df['low'].min()
                
                breakout = mt5.copy_rates_range(self.symbol, mt5.TIMEFRAME_M15, ib_end, st)
                signal = None
                if breakout is not None and len(breakout) > 0:
                    curr_bar_start = st.replace(minute=(st.minute//15)*15, second=0, microsecond=0)
                    b_df = pd.DataFrame(breakout)
                    b_df['time'] = pd.to_datetime(b_df['time'], unit='s')
                    closed = b_df[b_df['time'] < curr_bar_start]
                    
                    if len(closed) > 0:
                        if len(closed[closed['close'] > ib_h]) > 0 and len(closed[closed['close'] < ib_l]) == 0:
                            signal = 'LONG'
                        elif len(closed[closed['close'] < ib_l]) > 0 and len(closed[closed['close'] > ib_h]) == 0:
                            signal = 'SHORT'
                        elif len(closed[closed['close'] > ib_h]) > 0 and len(closed[closed['close'] < ib_l]) > 0:
                            self.state["trades_today"] = 99
                            self.save_state()
                            logger.warning("市場震盪 (Choppy)，今日停止交易。")

                if signal:
                    rg = ib_h - ib_l
                    entry = round(ib_h - rg*0.25, 2) if signal == 'LONG' else round(ib_l + rg*0.25, 2)
                    sl = round((ib_h+ib_l)/2, 2)
                    tp = round(entry + abs(entry-sl)*2 if signal == 'LONG' else entry - abs(entry-sl)*2, 2)
                    
                    lots = self.calculate_lots(entry, sl, acc.balance)
                    
                    info = mt5.symbol_info(self.symbol)
                    sl_dist = info.trade_stops_level * info.point
                    cur_p = info.ask if signal == 'LONG' else info.bid
                    
                    if abs(entry - cur_p) > sl_dist and lots > 0:
                         margin = mt5.order_calc_margin(mt5.ORDER_TYPE_BUY if signal == 'LONG' else mt5.ORDER_TYPE_SELL, self.symbol, lots, entry)
                         if margin and acc.margin_free < margin:
                             logger.warning(f"保證金不足! 需要: {margin}, 可用: {acc.margin_free}")
                             continue

                         req = {
                            "action": mt5.TRADE_ACTION_PENDING,
                            "symbol": self.symbol,
                            "volume": lots,
                            "type": mt5.ORDER_TYPE_BUY_LIMIT if signal == 'LONG' else mt5.ORDER_TYPE_SELL_LIMIT,
                            "price": entry, "sl": sl, "tp": tp,
                            "magic": self.cfg["magic_number"], "deviation": 20, "type_time": mt5.ORDER_TIME_DAY,
                            "type_filling": self.get_filling_mode()
                        }
                         res = mt5.order_send(req)
                         if res.retcode == mt5.TRADE_RETCODE_DONE:
                             logger.info(f"掛單成功: {signal} {lots}手 @ {entry}")
                             self.state["trades_today"] += 1
                             self.save_state()
                         else:
                             logger.error(f"掛單失敗: {res.comment}")

            except Exception as e:
                logger.error(f"執行錯誤: {e}")
                time.sleep(5)

# --- GUI Class ---
class BotGUI:
    def __init__(self, root, bot):
        self.root = root
        self.bot = bot
        self.root.title("FTMO IB Auto Trader V7.4 (Ghost)")
        self.root.geometry("700x550")
        self.root.configure(bg="#2E2E2E")
        
        self.tray_icon = None
        self.root.protocol("WM_DELETE_WINDOW", self.minimize_to_tray)
        
        style = ttk.Style()
        style.theme_use('clam')
        
        # Colors & Styles
        bg_dark = "#2E2E2E"
        bg_panel = "#3E3E3E"
        fg_white = "#FFFFFF"
        fg_green = "#00FF00"
        
        style.configure("TFrame", background=bg_dark)
        style.configure("TLabel", background=bg_dark, foreground=fg_white, font=("Microsoft JhengHei", 10))
        style.configure("Header.TLabel", font=("Microsoft JhengHei", 16, "bold"), foreground=fg_green)
        style.configure("Status.TLabel", font=("Microsoft JhengHei", 12, "bold"))
        style.configure("Card.TFrame", background=bg_panel, relief="flat")
        style.configure("Card.TLabel", background=bg_panel, foreground=fg_white, font=("Consolas", 12))
        
        # Layout
        header = ttk.Frame(root, padding="15")
        header.pack(fill=tk.X)
        self.lbl_title = ttk.Label(header, text="FTMO 專業自動交易系統", style="Header.TLabel")
        self.lbl_title.pack(side=tk.LEFT)
        self.lbl_status = ttk.Label(header, text="系統待機", style="Status.TLabel", foreground="#888888")
        self.lbl_status.pack(side=tk.RIGHT)
        
        dash = ttk.Frame(root, padding="10")
        dash.pack(fill=tk.X)
        self.var_sod = tk.StringVar(value="$---")
        self.var_curr = tk.StringVar(value="$---")
        self.var_pnl = tk.StringVar(value="$---")
        self.lbl_sod = self.create_card(dash, "今日初始淨值 (SOD)", self.var_sod)
        self.lbl_curr = self.create_card(dash, "目前即時淨值", self.var_curr)
        self.lbl_pnl = self.create_card(dash, "今日損益", self.var_pnl)
        
        ctrl = ttk.Frame(root, padding="15")
        ctrl.pack(fill=tk.X)
        self.btn_start = tk.Button(ctrl, text="啟動策略 (START)", command=self.start_bot, 
                                   bg="#006600", fg="white", font=("Microsoft JhengHei", 11, "bold"), relief="flat", padx=20, pady=5)
        self.btn_start.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        self.btn_stop = tk.Button(ctrl, text="停止策略 (STOP)", command=self.stop_bot, 
                                  bg="#660000", fg="white", font=("Microsoft JhengHei", 11, "bold"), relief="flat", padx=20, pady=5, state=tk.DISABLED)
        self.btn_stop.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        
        log_frame = ttk.Frame(root, padding="10")
        log_frame.pack(fill=tk.BOTH, expand=True)
        ttk.Label(log_frame, text="即時執行日誌:", foreground="#AAAAAA").pack(anchor="w")
        self.txt_log = scrolledtext.ScrolledText(log_frame, height=10, state='disabled', 
                                                 font=("Consolas", 9), bg="#1E1E1E", fg="#CCCCCC", insertbackground="white", relief="flat")
        self.txt_log.pack(fill=tk.BOTH, expand=True, pady=5)
        
        self.root.after(100, self.update_ui)

    def create_card(self, parent, title, var_name):
        frame = ttk.Frame(parent, style="Card.TFrame", padding="10")
        frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5)
        ttk.Label(frame, text=title, background="#3E3E3E", foreground="#AAAAAA", font=("Microsoft JhengHei", 9)).pack(anchor="w")
        lbl = ttk.Label(frame, textvariable=var_name, style="Card.TLabel")
        lbl.pack(anchor="w", pady=(5,0))
        return lbl

    # --- Tray Logic ---
    def create_icon_image(self):
        width = 64; height = 64
        color = "green" if self.bot.running else "grey"
        image = Image.new('RGB', (width, height), color=(255, 255, 255))
        dc = ImageDraw.Draw(image)
        dc.rectangle((0, 0, width, height), fill=(46, 46, 46))
        dc.ellipse((10, 10, 54, 54), fill=color)
        return image

    def minimize_to_tray(self):
        self.root.withdraw()
        image = self.create_icon_image()
        # default=True makes this item trigger on left-click/double-click
        menu = pystray.Menu(
            pystray.MenuItem("顯示視窗", self.restore_window, default=True),
            pystray.MenuItem("退出程式", self.quit_app)
        )
        self.tray_icon = pystray.Icon("FTMO Bot", image, "FTMO Bot", menu)
        threading.Thread(target=self.tray_icon.run, daemon=True).start()
        logger.info("視窗已縮小至托盤 (點擊圖示還原)")

    def restore_window(self, icon, item):
        self.tray_icon.stop()
        self.root.after(0, self.root.deiconify)

    def quit_app(self, icon, item):
        self.tray_icon.stop()
        self.root.after(0, self.root.destroy)
        mt5.shutdown()
        sys.exit()

    def start_bot(self):
        if not self.bot.running:
            self.bot.running = True
            self.thread = threading.Thread(target=self.bot.loop, daemon=True)
            self.thread.start()
            self.btn_start.config(state=tk.DISABLED, bg="#333333")
            self.btn_stop.config(state=tk.NORMAL, bg="#CC0000")
            logger.info("使用者請求啟動策略...")

    def stop_bot(self):
        if self.bot.running:
            self.bot.running = False
            self.btn_start.config(state=tk.NORMAL, bg="#006600")
            self.btn_stop.config(state=tk.DISABLED, bg="#333333")
            self.lbl_status.config(text="已停止", foreground="#FF4444")
            logger.info("使用者請求停止策略...")

    def update_ui(self):
        while not log_queue.empty():
            msg = log_queue.get()
            self.txt_log.config(state='normal')
            self.txt_log.insert(tk.END, msg + "\n")
            self.txt_log.see(tk.END)
            self.txt_log.config(state='disabled')
        
        if self.bot.running:
            self.lbl_status.config(text=self.bot.status_msg, foreground=self.bot.status_color)
            if mt5.terminal_info():
                acc = mt5.account_info()
                if acc:
                    title_txt = f"FTMO Bot - {self.bot.symbol} [{acc.login}]"
                    self.root.title(title_txt)
                    sod = self.bot.state["sod_equity"]
                    curr = acc.equity
                    pnl = curr - sod if sod > 0 else 0
                    self.var_sod.set(f"${sod:,.2f}")
                    self.var_curr.set(f"${curr:,.2f}")
                    pnl_str = f"${pnl:,.2f}"
                    if pnl > 0: 
                        self.lbl_pnl.configure(foreground="#00FF00")
                        pnl_str = f"+{pnl_str}"
                    elif pnl < 0:
                        self.lbl_pnl.configure(foreground="#FF4444")
                    else:
                        self.lbl_pnl.configure(foreground="#FFFFFF")
                    self.var_pnl.set(pnl_str)
        self.root.after(500, self.update_ui)

if __name__ == "__main__":
    bot = BotLogic(CONFIG)
    root = tk.Tk()
    gui = BotGUI(root, bot)
    root.mainloop()
    mt5.shutdown()
