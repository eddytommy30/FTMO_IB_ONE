# FTMO Mean Reversion Trading System

## 0️⃣ 核心目標與設計原則

### 目標
- 建立 **完全自動 / 半自動** 的均值回歸交易系統
- 適用於 **FTMO 評估 + 實盤**
- 可交易：FX、BTC、ETH、XAUUSD、US100
- 適用時框：**5m / 15m**（不依賴美股開盤）

### 絕對原則
1. **策略邏輯 Deterministic**：排除隨機性，確保可重複驗證。
2. **風控優先於勝率**：FTMO 規則（Drawdown）為最高優先級。
3. **避免趨勢起點**：不在強趨勢爆發時逆勢進場。
4. **AI / LLM 不直接下單**：AI 僅作為監督者 (Supervisor) 或參數調整者。
5. **參數透明化**：任何參數都可被紀錄、回測、替換。

## 系統架構
1. **Market Data Layer**: 基礎數據與衍生指標 (ATR, EMA, VWAP, Z-score)
2. **Market Regime Filter (IF 1)**: 排除不適合交易的市場狀態
3. **Event Detection**: 偵測價格被拉離均值的事件
4. **Pause / Exhaustion (IF 2)**: 偵測動能衰竭，避免接刀
5. **Entry / Exit (IF 3)**: 執行進出場邏輯
6. **Risk Manager**: 嚴格遵守 FTMO 風控規則
7. **Meta / LLM Supervisor**: 監控市場狀態與策略表現

## 開發進度
- [ ] MODULE A: Market Data Layer (Indicators)
- [ ] MODULE B: Market Regime Filter
- [ ] MODULE C: Event Detection
- [ ] MODULE D: Pause / Exhaustion Detection
- [ ] MODULE E: Entry Logic
- [ ] MODULE F: Exit & Risk Management
- [ ] MODULE G: Meta / LLM Supervisor
