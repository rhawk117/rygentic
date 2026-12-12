"""The tool names a subagent can list."""

import re

KNOWN_TOOLS = frozenset({
    'Agent',
    'Artifact',
    'AskUserQuestion',
    'Bash',
    'CronCreate',
    'CronDelete',
    'CronList',
    'DesignSync',
    'Edit',
    'EndConversation',
    'EnterPlanMode',
    'EnterWorktree',
    'ExitPlanMode',
    'ExitWorktree',
    'Glob',
    'Grep',
    'LSP',
    'ListAgents',
    'ListMcpResourcesTool',
    'ListPlugins',
    'ListSkills',
    'Monitor',
    'NotebookEdit',
    'PowerShell',
    'PushNotification',
    'REPL',
    'Read',
    'ReadMcpResourceDirTool',
    'ReadMcpResourceTool',
    'RemoteTrigger',
    'ReportFindings',
    'ScheduleWakeup',
    'SearchPlugins',
    'SearchSkills',
    'SendFeedback',
    'SendMessage',
    'SendUserFile',
    'ShareOnboardingGuide',
    'Skill',
    'SubagentHandback',
    'SuggestPluginInstall',
    'SuggestSkills',
    'Task',
    'TaskCreate',
    'TaskGet',
    'TaskList',
    'TaskStop',
    'TaskUpdate',
    'TodoWrite',
    'ToolSearch',
    'WaitForMcpServers',
    'WebFetch',
    'WebSearch',
    'Workflow',
    'Write',
    'propose_skills',
})
MCP_TOOL = re.compile(r'mcp__[\w.*-]+')
COMMA_OUTSIDE_PARENTHESES = re.compile(r'(?:[^,(]|\([^)]*\))+')


def tool_entries(value: str | list[str]) -> list[str]:
    entries = COMMA_OUTSIDE_PARENTHESES.findall(value) if isinstance(value, str) else value
    return [entry.strip() for entry in entries if entry.strip()]


def tool_name(entry: str) -> str:
    return entry.split('(', 1)[0].strip()


def is_known_tool(entry: str) -> bool:
    name = tool_name(entry)
    return name in KNOWN_TOOLS or MCP_TOOL.fullmatch(name) is not None
