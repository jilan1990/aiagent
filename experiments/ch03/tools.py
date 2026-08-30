
import sys
import shutil
import os
import subprocess
import threading
import queue
import time
from pathlib import Path

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read the contents of a file at the given path.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "The file path to read",
                    }
                },
                "required": ["path"],
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write content to a file. Creates the file if it doesn't exsit, overwrites if it does.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "The file path to write to",
                    },
                    "content": {
                        "type": "string",
                        "description": "The content to write",
                    },
                },
                "required": ["path"],
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List all files and directories at the given path.",
            "parameters": {
                "type": "object",
                "properties": {
                    "directory": {
                        "type": "string",
                        "description": "The directory path to list",
                    }
                },
                "required": ["directory"],
            }
        }
    }
]

def smart_decode(raw: bytes) -> str:
    if not raw:
        return ''
    if raw[:2] == b'\xff\xfe':
        return raw[2:].decode('utf-16-le', errors='replace')
    return raw.decode('utf-8', errors='replace')

def find_best_bash() -> str | None:
    if sys.platform != 'win32':
        return shutil.which('bash') or '/bin/bash'
    return None

def truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    half = limit // 2
    return f'{text[:half]}\n...[truncated {len(text) - limit} chars] ...\n{text[-half:]}'

def _check_path_escape(config: AgentConfig, raw_path: str) -> tuple[bool, str]:
    resolved = (Path(config.cwd) / raw_path).resolve()
    cwd_resolved = Path(config.cwd).resolve()
    try:
        resolved.relative_to(cwd_resolved)
    except ValueError:
        return False, f'Path escapes working directory: {raw_path}'
    return True, ''

def tool_write_file(args: dict, config: AgentConfig) -> tuple[bool, str]:
    if not config.allow_write:
        return False, 'Write permission denied'
    ok, reason = _check_path_escape(config, args['path'])
    if not ok:
        return False, reason
    path = Path(config.cwd) / args['path']
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(args['content'], encoding='utf-8')
    return True, f'Wrote {path.resolve()} ({len(args["content"])} chars)'

def tool_bash(args: dict, config: AgentConfig) -> tuple[bool, str]:
    if not config.allow_shell:
        return False, 'Shell permission denied'
    command = args['command']
    
    if not config.allow_destructive:
        dangerous = ['rm -rf', 'rmdir /s', 'format ', 'mkfs', 'dd if=', '> /dev/']
        for d in dangerous:
            if d in command:
                return False, f'Destructive command blocked: {d}'

    bash_path = find_best_bash()
    if bash_path:
        popen_args = [bash_path, '-c', command]
        shell = False
    elif sys.platform == 'win32':
        popen_args = command
        shell = True
    else:
        popen_args = ['/bin/bash', '-c', command]
        shell = False
    
    try:
        process = subprocess.Popen(
            popen_args, shell=shell, cwd=str(config.cwd),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
        )
    except OSError as e:
        return False, f'Failed to execute: {e}'
    
    output_queue: queue.Queue[tuple[str, bytes] | None] = queue.Queue()
    
    def reader(stream, name):
        try:
            while True:
                line = stream.readline()
                if not line:
                    break
                output_queue.put((name, line))
        except (OSError, ValueError):
            pass
        finally:
            output_queue.put(None)
    
    threads = []
    for stream, name in [(process.stdout, 'stdout'), (process.stderr, 'stderr')]:
        if stream:
            t = threading.Thread(target=reader, args=(stream, name), daemon=True)
            t.start()
            threads.append(t)
    
    stdout_parts, stderr_parts = [], []
    alive = len(threads)
    deadline = time.monotonic() + config.command_timeout
    
    while alive > 0:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            process.kill()
            return False, f''
        try:
            item = output_queue.get(timeout=min(remaining, 0.1))
        except queue.Empty:
            if process.poll() is not None:
                break
            continue
        if item is None:
            alive -= 1
            continue
        name, raw = item
        text = smart_decode(raw)
        (stdout_parts if name == 'stdout' else stderr_parts).append(text)
        
    for t in threads:
        t.join(timeout=2.0)
        
    exit_code = process.wait()
    stdout = ''.join(stdout_parts)
    stderr = ''.join(stderr_parts)
    output = f'exit_code={exit_code}\n[stdout]\n{stdout.rstrip()}\n[stderr]\n{stderr.rstrip()}'
    return exit_code == 0, truncate(output, config.max_output_charts)

def execute_read_file(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return f"Error: File not found: {path}"
    except Exception as e :
        return f"Error reading file: {e}"
        
def execute_write_file(path: str, content: str) -> str:
    try:
        dir_name = os.path.dirname(path)
        if dir_name:
            os.makedirs(dir_name, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return f"Successfully wrote to {path}"
    except Exception as e :
        return f"Error writing file: {e}"

def execute_list_files(directory: str) -> str:
    try:
        if not os.path.exists(directory):
            return f"Error: Directory not found: {directory}"
        entries = os.listdir(directory)
        if not entries:
            return "(empty directory)"
        return "\n".join(sorted(entries))
    except Exception as e:
        return f"Error listing directory: {e}"

TOOL_EXECUTORS = {
    "read_file": lambda args: execute_read_file(args["path"]),
    "write_file": lambda args: execute_write_file(args["path"], args["content"]),
    "list_files": lambda args: execute_list_files(args["directory"]),
}

def execute_tool(name: str, arguments: dict) -> str:
    executor = TOOL_EXECUTORS.get(name)
    if not executor:
        return f'Error: Unknown tool: {name}'
    try:
        return executor(arguments)
    except Exception as e:
        return f'Error: Tool error: {type(e).__name__}: {e}'

