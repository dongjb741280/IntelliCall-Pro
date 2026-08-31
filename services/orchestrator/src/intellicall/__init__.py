"""IntelliCall orchestrator: the voice-first call brain.

FreeSWITCH (ESL 控制面 + mod_earshot 音频) 抓/放 16k L16，LangGraph 编排
ASR → LLM → TTS 半双工闭环，main.py 为语音主程序入口。
"""

__all__ = ["adapters", "graph", "state"]
