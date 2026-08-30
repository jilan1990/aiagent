
from dataclasses import dataclass, field
from pathlib import Path

@dataclass
class AgentConfig:
    cwd: Path = field(default_factory=lambda: Path.cwd())
    max_output_charts: int = 30_000
    command_timeout: float = 30.0
    
    allow_write: bool = True
    allow_shell: bool = True
    allow_destructive: bool = False
    
    planning_turns: int = 3
    planning_tools: tuple = ('read_file', 'grep_search', 'glob_search')


