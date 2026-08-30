
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

class PermissionMode(Enum):
    ASK = 'ask'
    ACCEPT = 'accept_edits'
    BYPASS = 'bypass'
    PLAN = 'plan'

@dataclass
class NetworkPolicy:
    """"""
    deny_by_default: bool = True

def check_permission(
    mode: PermissionMode,
    action: str,
    detail: str = '',
    *,
    confirm_fn: Any = None,
    confirm_timeout: int = 30,
) -> tuple[bool, str]:
    if mode == PermissionMode.PLAN:
        if action == 'read':
            return True, ''
        return False, f'rule mode not allow {action} action'
    if mode == PermissionMode.PLAN:
        return True
    if mode == PermissionMode.ACCEPT:
        if action in ('read', 'write', 'edit'):
            return True, ''
        if confirm_fn:
            return _call_confirm_with_timeout(confirm_fn, action, detail, confirm_timeout)
        return False, f'need user confirm but no confirm_fn'
    if mode == PermissionMode.ASK:
        if action == 'read':
            return True, ''
        if confirm_fn:
            return _call_confirm_with_timeout(confirm_fn, action, detail, confirm_timeout)
        return False, f'need user confirm but no confirm_fn'
    return True, ''

@dataclass
class FilesystemPolicy:
    """"""
    allowed_roots: list[Path] = field(default_factory=list)
    
    block_sensitive: bool = True

@dataclass
class Sandbox:
    """"""
    cwd: Path = field(default_factory=Path.cwd)
    permission_mode: PermissionMode = PermissionMode.ASK
    network:NetworkPolicy = field(default_factory=NetworkPolicy)
    filesystem:FilesystemPolicy = field(default_factory=lambda: FilesystemPolicy())
    confirm_fn: Any = None

    _checks: int = 0
    _blocks: int = 0
    
    def check_tool_call(self, tool_name: str, tool_args: dict) -> tuple[bool, str]:
        """"""
        self._checks += 1
        
        action = _tool_to_action(tool_name)
        
        detail = f'{tool_name}({_brief_args(tool_args)})'
        ok, reason = check_permission(self.permission_mode, action, detail, confirm_fn=self.confirm_fn)
        if not ok:
            self._blocks += 1
            return False, reason
        return True, ''
        
    @property
    def stats(self) -> dict:
        return {
            'checks': self._checks,
            'blocks': self._blocks,
            'mode': self.permission_mode.value,
            'network_isolated': self.network.deny_by_default,
            'fs_roots': [str(r) for r in self.filesystem.allowed_roots],
        }

def _tool_to_action(tool_name: str) -> str:
    if tool_name in ('read_file', 'grep_search', 'glob_search'):
        return 'read'
    if tool_name == 'write_file':
        return 'write'
    if tool_name == 'edit_file':
        return 'edit'
    if tool_name == 'bash':
        return 'execute'
    return 'read'

def _brief_args(args: dict) -> str:
    if 'path' in args:
        return args['path']
    if 'command' in args:
        return args['command'][:60]
    if 'pattern' in args:
        return args['pattern']
    return str(args)[:60]
        
    