"""
LLM Agent 模組
使用 LLM 產生交易決策
"""
import json
import openai
from typing import Dict, Any, Optional
from datetime import datetime
import pandas as pd


class LLMAgent:
    """LLM 交易決策代理"""
    
    def __init__(self, llm_config: Dict, strategy_config: Any):
        """
        初始化 LLM Agent
        
        Args:
            llm_config: LLM 配置（provider, model, api_key 等）
            strategy_config: 策略配置物件
        """
        self.llm_config = llm_config
        self.strategy_config = strategy_config
        self.provider = llm_config.get('provider', 'openai')
        self.model = llm_config.get('model', 'gpt-4o-mini')
        self.temperature = llm_config.get('temperature', 0.3)
        
        # 初始化 OpenAI 客戶端
        if self.provider == 'openai':
            api_key = llm_config.get('api_key')
            if not api_key or api_key == 'your-api-key-here':
                raise ValueError("請在 config.json 中設定有效的 OpenAI API Key")
            openai.api_key = api_key
            self.client = openai.OpenAI(api_key=api_key)
        else:
            raise ValueError(f"目前僅支援 OpenAI，不支援 {self.provider}")
    
    def generate_decision(self, df: pd.DataFrame, indicators: Dict[str, float], 
                         current_position: Dict[str, Any]) -> Dict[str, Any]:
        """
        產生交易決策
        
        Args:
            df: 包含市場資料的 DataFrame
            indicators: 最新指標值字典
            current_position: 當前倉位資訊
        
        Returns:
            交易決策字典，包含 action, size_pct, stop_loss, take_profit, reason
        """
        # 構建 Prompt
        prompt = self._build_prompt(df, indicators, current_position)
        
        # 呼叫 LLM
        response = self._call_llm(prompt)
        
        # 解析並驗證決策
        decision = self._parse_decision(response)
        
        # 驗證決策是否符合風險限制
        self._validate_decision(decision, current_position)
        
        return decision
    
    def _build_prompt(self, df: pd.DataFrame, indicators: Dict[str, float],
                     current_position: Dict[str, Any]) -> str:
        """構建 LLM Prompt"""
        # 獲取最近 N 根 K 線（最後 20 根）
        recent_data = df.tail(20)
        
        # 格式化市場資料
        market_data = []
        for idx, row in recent_data.iterrows():
            market_data.append({
                'time': str(idx),
                'open': float(row['open']),
                'high': float(row['high']),
                'low': float(row['low']),
                'close': float(row['close']),
                'volume': float(row['volume'])
            })
        
        # 格式化指標值
        indicators_str = "\n".join([f"{k}: {v:.2f}" if v is not None else f"{k}: N/A" 
                                    for k, v in indicators.items()])
        
        # 當前價格
        current_price = float(df['close'].iloc[-1])
        
        # 規則
        rules_str = "\n".join([f"- {rule}" for rule in self.strategy_config.rules])
        
        prompt = f"""你是一個專業的量化交易 AI 助手。請根據以下市場資料和技術指標，產生交易決策。

## 市場資料（最近 20 根 K 線）
{json.dumps(market_data, indent=2, ensure_ascii=False)}

## 當前價格
{current_price:.2f}

## 技術指標值
{indicators_str}

## 交易規則
{rules_str}

## 當前倉位
- 持倉方向: {current_position.get('side', 'NONE')}
- 持倉數量: {current_position.get('size', 0)}
- 持倉成本: {current_position.get('entry_price', 0)}
- 當前盈虧: {current_position.get('pnl', 0):.2f}%

## 風險限制
- 最大倉位: {self.strategy_config.max_position_pct}%
- 允許做空: {self.strategy_config.allow_short}
- 最小停損: {self.strategy_config.min_stop_loss_pct}%
- 最大停損: {self.strategy_config.max_stop_loss_pct}%

## 輸出要求
請以 JSON 格式輸出決策，必須包含以下欄位：
{{
  "action": "BUY" | "SELL" | "HOLD",
  "size_pct": 0-100 (下單比例，0-100 之間的數字),
  "stop_loss": 停損價格（可選，數字或 null）,
  "take_profit": 停利價格（可選，數字或 null）,
  "reason": "決策理由（簡短說明）"
}}

## 注意事項
1. 如果市場趨勢不明確，選擇 HOLD
2. size_pct 必須符合最大倉位限制
3. 如果當前已有持倉，SELL 表示平倉
4. stop_loss 和 take_profit 必須是合理的價格數字
5. 如果不允許做空，action 不能是 SELL（除非是平倉）

請直接輸出 JSON，不要包含其他文字說明。"""
        
        return prompt
    
    def _call_llm(self, prompt: str) -> str:
        """呼叫 LLM API"""
        try:
            if self.provider == 'openai':
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": "你是一個專業的量化交易分析師，必須嚴格按照要求輸出 JSON 格式的交易決策。"},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=self.temperature,
                    response_format={"type": "json_object"}
                )
                return response.choices[0].message.content
            else:
                raise ValueError(f"不支援的 LLM 提供者: {self.provider}")
        except Exception as e:
            raise Exception(f"LLM API 呼叫失敗: {str(e)}")
    
    def _parse_decision(self, response: str) -> Dict[str, Any]:
        """解析 LLM 回應為決策字典"""
        try:
            # 嘗試提取 JSON（可能包含 markdown 格式）
            response = response.strip()
            if response.startswith('```'):
                # 移除 markdown 代碼塊
                lines = response.split('\n')
                response = '\n'.join(lines[1:-1]) if len(lines) > 2 else response
            if response.startswith('```json'):
                response = response.replace('```json', '').replace('```', '').strip()
            
            decision = json.loads(response)
            
            # 驗證必要欄位
            required_fields = ['action', 'size_pct', 'reason']
            for field in required_fields:
                if field not in decision:
                    raise ValueError(f"決策缺少必要欄位: {field}")
            
            # 標準化 action
            action = decision['action'].upper()
            if action not in ['BUY', 'SELL', 'HOLD']:
                raise ValueError(f"無效的 action: {action}")
            decision['action'] = action
            
            # 確保 size_pct 是數字
            decision['size_pct'] = float(decision['size_pct'])
            
            # 處理可選欄位
            if 'stop_loss' in decision and decision['stop_loss'] is not None:
                decision['stop_loss'] = float(decision['stop_loss'])
            else:
                decision['stop_loss'] = None
            
            if 'take_profit' in decision and decision['take_profit'] is not None:
                decision['take_profit'] = float(decision['take_profit'])
            else:
                decision['take_profit'] = None
            
            return decision
        except json.JSONDecodeError as e:
            raise ValueError(f"無法解析 LLM 回應為 JSON: {str(e)}")
        except Exception as e:
            raise ValueError(f"解析決策失敗: {str(e)}")
    
    def _validate_decision(self, decision: Dict[str, Any], current_position: Dict[str, Any]):
        """驗證決策是否符合風險限制"""
        action = decision['action']
        size_pct = decision['size_pct']
        
        # 檢查 size_pct 範圍
        if not 0 <= size_pct <= 100:
            raise ValueError(f"size_pct 必須在 0-100 之間，當前值: {size_pct}")
        
        # 檢查是否超過最大倉位
        if action == 'BUY' and size_pct > self.strategy_config.max_position_pct:
            raise ValueError(f"下單比例 {size_pct}% 超過最大倉位限制 {self.strategy_config.max_position_pct}%")
        
        # 檢查做空限制
        if action == 'SELL' and not self.strategy_config.allow_short:
            # 如果當前沒有持倉，不允許做空
            if current_position.get('side') != 'LONG':
                raise ValueError("不允許做空，且當前無持倉可平倉")
        
        # 檢查停損範圍
        if decision.get('stop_loss') is not None:
            # 這裡需要當前價格來驗證，暫時跳過，在執行時驗證
            pass











