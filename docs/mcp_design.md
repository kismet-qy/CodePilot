# MCP Integration

## MCP 在 CodePilot 里的定位

CodePilot 是一个轻量 MCP Host/Client，内置一个 `codepilot-memory` MCP server。

不是完整的 MCP 协议实现，而是:
- JSON 配置驱动的内置 server
- 所有 MCP tools 统一纳入 Tool Runtime
- MCP tool calls 写入 trace
- 安全限制: 默认只读

## MCP Server Config

`.mcp/codepilot_mcp.json`:
```json
{
  "servers": {
    "codepilot-memory": {
      "command": "python",
      "args": ["-m", "codepilot.mcp.builtin_server"],
      "enabled": true
    }
  }
}
```

## 内置 MCP Server: codepilot-memory

暴露 6 个工具:

| 工具 | 功能 |
|------|------|
| memory.search_cases | 搜索历史修复案例 |
| memory.get_repo_summary | 获取 repo memory 摘要 |
| skill.list | 列出所有 skills |
| skill.get | 获取单个 skill 详情 |
| trace.read | 读取 trace 摘要 |
| benchmark.list_tasks | 列出 benchmark 任务 |

## MCP Tool Adapter

将 MCP tools 转换为 OpenAI tool call 格式:
- `skill.list` → `mcp__skill__list`
- 参数透传
- 返回结果统一格式化

## 安全限制

1. MCP 工具默认只读
2. 写操作默认禁用
3. MCP server 必须在 allowlist 中
4. MCP tool call 写入 trace
5. MCP tools 不能绕过 Permission Guard
6. MCP tools 不能直接执行 shell
7. MCP 调用失败写入 trace event_type=mcp_error

## CLI 命令

```bash
python -m codepilot.main mcp list        # 列出 servers
python -m codepilot.main mcp tools       # 列出 tools
python -m codepilot.main mcp call skill.list
python -m codepilot.main mcp call memory.get_repo_summary --repo ./examples/buggy_config
```
