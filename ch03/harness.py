
from agent import AgentLoop
from tools import TOOL_DEFINITIONS, execute_tool

class Harness:
    """"""
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.deepseek.com",
        model: str = "deepseek-v4-flash",
        project_dir: str = "target_project",
        level: int = 4,
        project_rule: dict = None,
        allowed_paths: list[str] = None,
        command_blacklist: list[str] = None,
        max_steps: int = 15,
    ):
        self.level = level
        self.max_steps = max_steps
        self.project_dir = project_dir
        
        self.agent = AgentLoop(api_key, base_url=base_url, model=model)
        
        self.safety = None
        if level >= 1:
            paths = allowed_paths or [project_dir]
            self.safety = SafetyLayer(allowed_paths=paths, command_blacklist=command_blacklist)
        
        self.context = None
        if level >=2:
            self.context = ContextLayer(
                project_dir=project_dir,
                project_rule=project_rule,
            )
        self.recovery = None
        if level >=3:
            self.recovery = RecoveryLayer()

    def run(self, task:str) -> dict:
        if self.context:
            system_prompt = self.context.build_system_prompt()
        else:
            system_prompt = "You are a coding assistant. Use the provided tools to complete the task."
        
        tool_executor = self._build_executor()
        
        result = self.agent.run(
            task=task,
            system_prompt=system_prompt,
            tool_defs=TOOL_DEFINITIONS,
            tool_executor=tool_executor,
            max_steps=self.max_steps,
        )
        
        result["harness_level"] = self.level
        result["safety_stats"] = self.safety.get_stats() if self.safety else None
        result["recovery_stats"] = self.recovery.get_stats() if self.recovery else None
        return result

    def _build_executor(self):
        def executor(tool_name: str, arguments: dict) -> str:
            if self.safety:
                allowed, message = self.safety.check_tool_call(tool_name, arguments)
                if not allowed:
                    return message
            
            if self.recovery:
                return self.recovery.execute_with_recovery(
                    tool_name, arguments, base_executor=execute_tool
                )
            return execute_tool(tool_name, arguments)
        return executor

