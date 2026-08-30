
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

@dataclass
class LoopGuard:
    """"""
    max_identical_calls: int = 3
    max_consecutive_errors: int = 5
    max_same_tool_streak: int = 10
    max_total_tool_call: int = 100
    
    _recent_calls: list[str] = field(default_factory=list)
    _consecutive_errors: int = 0
    _same_tool_streak: int = 0
    _last_tool_name:str = ''
    _total_calls = 0

    def check(self, tool_name: str, tool_args: dict, result_ok: bool, result_preview: str) -> tuple[bool, str]:
        """"""
        self._total_calls += 1
        if self._total_calls > self.max_total_tool_call:
            return True, f'called {self._total_calls} times. stoped.'
        
        if not result_ok:
            self._consecutive_errors +1
            if self._consecutive_errors >= self.max_consecutive_errors:
                return True, f'failed {self._consecutive_errors} times. change other way.'
        else:
            self._consecutive_errors = 0
        
        if tool_name == self._last_tool_name:
            self._same_tool_streak += 1
            if self._same_tool_streak >= self.max_same_tool_streak:
                return True, f'use {tool_name} {self._same_tool_streak} times. change other way.'
        else:
            self._same_tool_streak = 1
            self._last_tool_name = tool_name
        
        args_hash = hashlib.md5(json.dumps(tool_args, sort_keys=True, default=str).encode()).hexdigest()[:12]
        sig = f'{tool_name}:{args_hash}:{result_preview[:200]}'
        self._recent_calls.append(sig)
        if len(self._recent_calls) > 10:
            self._recent_calls = self._recent_calls[-10:]
        if len(self._recent_calls) >= self.max_identical_calls:
            tail = self._recent_calls[-self.max_identical_calls:]
            if len(set(tail)) == 1:
                return True, (
                    f'checked dead loop: has called {tool_name} for {self.max_identical_calls} times.'
                    f'stop and change other way'
                )
        return False, ''

    def reset(self) -> None:
        """"""
        self._recent_calls.clear()
        self._consecutive_errors = 0
        self._same_tool_streak = 0
        self._last_tool_name = ''
        self._total_calls = 0

