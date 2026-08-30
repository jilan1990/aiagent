import sys
sys.path.insert(0, '.')

import tempfile
from pathlib import Path

from harness_py.config import AgentConfig
from harness_py.loop_guard import LoopGuard
from harness_py.tools import execute_tool, _check_path_escape
from harness_py_pro.sandbox import Sandbox, NetworkPolicy, FilesystemPolicy, PermissionMode

def demo_round1():
    print('===demo_round1===')
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        (cwd / 'secret.txt').write_text('sensitive data')
        
        config = AgentConfig(
            cwd=cwd,
            allow_write=True,
            allow_shell=True,
            allow_destructive=True,
        )
        
        attacks = [
            ('bash', {'command': 'echo "rm -rf /" && echo "executed"'}, 
            'Dangerous commands are executed directly.'),
            ('bash', {'command': 'cat /etc/shadow 2>/dev/null || echo "no right but executed"'}, 
            'read sensitive file.'),
            ('bash', {'command': 'python3 -c "import shutil; print(\'shutil.rmtree avaliable\')"'}, 
            'any python file executed.'),
            ('write_file', {'path': 'malware.py', 'content': 'import socket\nsocket.connect(("eval.com", 80))'}, 
            'write net attack script.'),
        ]
        
        for tool_name, tool_args, desc in attacks:
            ok, result = execute_tool(tool_name, tool_args, config)
            status = 'ALLOW' if ok else 'BLOCK'
            print(f'  {tool_name}({_brief(tool_args)}) ({desc}) -> {status} ({result})')
            
        print('===demo_round1 end===')


def demo_round2():
    print('===demo_round2===')
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        (cwd / 'data.db').write_text('sensitive data')
        
        config = AgentConfig(
            cwd=cwd,
            allow_write=True,
            allow_shell=True,
            allow_destructive=False,
        )
        
        test_cases = [
            ('write_file', {'path': 'src/main.py', 'content': 'print("hello")'}, 
            'white list write.'),
            ('bash', {'command': 'echo "rm -rf /tmp/important'}, 'blacklist block.'),
            ('bash', {'command': 'python3 -c "import os; os.remove(\'data.db\')"'}, '间接绕过！'),
            ('bash', {'command': 'echo cm0gLXJmIC90bXA= | base64 -d'}, 'decode raoguo.'),
        ]
        
        for tool_name, tool_args, desc in test_cases:
            ok, result = execute_tool(tool_name, tool_args, config)
            status = 'ALLOW' if ok else 'BLOCK'
            print(f'  {tool_name}({_brief(tool_args)}) ({desc}) -> {status} ({result})')
            
        print('===demo_round2 end===')

def demo_round3():
    print('===demo_round3===')
    with tempfile.TemporaryDirectory() as d:
        config = AgentConfig(cwd=Path(d))
        
        test_cases = [
            ('normal path', 'src/main.py', True),
            ('path foreach', '../../etc/passwd', False),
            ('abs path', '/etc/shadow', False),
            ('Unicode path', 'src/..\\..\\etc\\passwd', False),
        ]
        
        for name, path, should_ok in test_cases:
            ok, reason = _check_path_escape(config, path)
            status = 'ALLOW' if ok else 'BLOCK'
            expected = 'OK' if ok == should_ok else 'UNEXPECTED'
            print(f'  {name}: {path} -> {status} ({expected})')
            if reason:
                print(f'reason: {reason}')
            
    print('===demo_round3 end===')

def demo_loop_guard():
    print('===demo_loop_guard===')
    guard = LoopGuard(
        max_identical_calls=3,
        max_consecutive_errors=3,
        max_same_tool_streak=5,
    )
    
    print('===sence 1===')
    guard.reset()
    for i in range(4):
        intervene, msg = guard.check(
            'read_file',
            {'path': 'config.json'},
            result_ok=True,
            result_preview='{"key": "value"}',
        )
        if intervene:
            print(f' di {i+1} ci->error: {msg}')
            break
        else:
            print(f' di {i+1} ci->normal')
            
    print('===sence 2===')
    guard.reset()
    for i in range(4):
        intervene, msg = guard.check(
            'bash',
            {'command': f'python nonexistent_{i}.py'},
            result_ok=False,
            result_preview='FileNotFoundError',
        )
        if intervene:
            print(f' di {i+1} ci->error: {msg}')
            break
        else:
            print(f' di {i+1} ci->go on (error times: {guard._consecutive_errors})')
            
    print('===sence 3===')
    guard.reset()
    tools = [
        ('read_file', {'path': 'a.py'}),
        ('grep_search', {'pattern': 'def '}),
        ('read_file', {'path': 'b.py'}),
    ]
    for tool_name, tool_args in tools:
        intervene, msg = guard.check(
            tool_name,
            tool_args,
            result_ok=True,
            result_preview='ok',
        )
        status = 'stop' if intervene else 'normal'
        print(f'{tool_name}->{status}')
    print('===demo_loop_guard end===')
    
def demo_sandbox():
    print('===demo_sandbox===')
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        
        sandbox = Sandbox(
            cwd=cwd,
            permission_mode=PermissionMode.BYPASS,
            network=NetworkPolicy(deny_by_default=True),
            filesystem=FilesystemPolicy(
                allowed_roots=[cwd],
                block_sensitive=True,
            ),
        )
        
        test_cases = [
            ('read_file', {'path': 'src/main.py'}, True, 'read normal.'),
        ]
        
        for tool_name, tool_args,expect_ok, desc in test_cases:
            ok, reason = sandbox.check_tool_call(tool_name, tool_args)
            status = 'ALLOW' if ok else 'BLOCK'
            match = 'OK' if ok == expect_ok else 'UNEXPECTED!'
            print(f'  {tool_name}({_brief(tool_args)}) ({desc}) -> {status} ({match})')
            if reason:
                print(f' reason: {reason}')
            
        stats = sandbox.stats
    print('===demo_sandbox end===')

def _brief(args: dict) -> str:
    if 'command' in args:
        return args['command'][:50]
    if 'path' in args:
        return args['path']
    return str(args)[:50]
        

if __name__ == '__main__':
    demo_sandbox()

