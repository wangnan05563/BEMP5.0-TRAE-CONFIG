# BEMP 智能体操作指南

> 本文档为 bemp-automation-startserver 技能的智能体操作指南，由 SKILL.md 渐进式披露拆分而来。

## 启动通道选择（先读）

| 场景 | 统一通道 | 行为 |
|------|----------|------|
| 人工调试、需要独立窗口和实时滚动日志 | `start-bemp-env.ps1`（**默认即外部 PowerShell 窗口**；`-ExternalTerminal` 可省略） | 新开 PowerShell 窗口，服务日志实时显示 |
| **Agent 自动启动、代码部署后重启、无人值守执行** | **`start-bemp.ps1 -Service <服务>`** | **WMI detached 隐藏进程，日志落盘，不占用交互终端** |
| 临时当前终端诊断 | `start-bemp-env.ps1 -InCurrentTerminal` | 占用当前终端前台运行，仅用于短期诊断；禁止作为长驻服务常规启动方式 |

**禁止**把 `logs/`、`.tmp/` 或单次会话生成的 WMI/CMD 脚本作为常规启动通道。个性化 jar 部署、私有 JVM 参数（如 `hnnxbank.custMergeRecord.fileDir`）应纳入正式 profile 或正式部署脚本；尚未纳入而必须降级时，须记录降级原因、完整命令、PID、日志路径和代码新鲜度核验结果。

## 第零步：前置环境检查（所有通道强制执行）

`start-bemp-env.ps1` **没有** `-PreCheck` 参数；PreCheck 是独立脚本 `precheck-services.ps1`。不得再写 `start-bemp-env.ps1 ... -PreCheck`。

```powershell
cd "d:\QJ\BEMP5.0DEV\.trae\skills\bemp-automation-startserver\scripts"
powershell -ExecutionPolicy Bypass -File .\precheck-services.ps1
```

> 汇总行必须为 `FAIL=0` 才允许继续启动；`WARN` 项须登记。`FAIL>0` 时停止启动，按报告中的 `Fix` 列先修复。数据库连通性失败（Oracle/MySQL 超时）通常为 VPN 未连接或数据库服务未启动。报告写入 `logs/precheck-report.txt`。

## 推荐流程 A：人工/外部 PowerShell 终端模式（默认）

### 第一步：状态检查

```
RunCommand: cd "scripts" ; .\start-bemp-env.ps1 -Status
→ target_terminal: "new"（或复用空闲终端）, blocking: true
```

### 第二步：分批启动（按startupGroups配置）

```
# 基础设施层
RunCommand: -Service "redis,zookeeper" → blocking: true

# 应用层（待基础设施就绪后）；默认即为外部 PowerShell 窗口
RunCommand: -Service "served,adapter,frontend" -QuickStart -WaitForDeps → blocking: true
```

### 第三步：确认状态

```
RunCommand: cd "scripts" ; .\start-bemp-env.ps1 -Status
→ target_terminal: 任意空闲终端, blocking: true
```

## 推荐流程 B：Agent 自动启动/重启（WMI detached）

```powershell
cd "d:\QJ\BEMP5.0DEV\.trae\skills\bemp-automation-startserver\scripts"

# 1) PreCheck（见上，FAIL=0 才继续）
powershell -ExecutionPolicy Bypass -File .\precheck-services.ps1

# 2) 重启前确认依赖健康，避免 -ForceRestart 连带重启不必要的依赖
.\start-bemp.ps1 -Status

# 3) 按实际服务范围重启；-ForceRestart 会终止占用端口的旧进程
.\start-bemp.ps1 -Service "served" -ForceRestart

# 4) 重启后状态复核
.\start-bemp.ps1 -Status
```

启动完成后必须继续核验：

1. 目标服务端口/HTTP 探活通过，`Status` 为 UP；
2. 启动日志无致命异常；
3. 若本次有编译或 jar 替换，执行代码新鲜度三点核验（见 SKILL.md）：`artifact_mtime < process_start_time` 且 `artifact_mtime >= source_mtime`，并核对部署 jar 的 SHA/大小；
4. 在执行结果中报告新 PID、启动时间、日志路径和是否保留必要 JVM 参数。

> `start-bemp.ps1 -ForceRestart` 可能按依赖拓扑连带重启 Redis/ZooKeeper；先用 `-Status` 确认，再决定是否接受连带重启。不得用“端口已监听”替代新进程和新产物核验。

## 代码修改后编译验证流程

> 详见 [COMPILE-GUIDE.md](./COMPILE-GUIDE.md) 的"代码修改后编译验证流程"章节

简要流程：编译前置检查(F-01) → 增量编译(F-03) → 编译产物验证(BUG-005) → 启动服务

## 实时观察运行日志（推荐）

服务启动后，运行日志会在启动它的终端实时滚动（覆盖启动/请求/错误/调试）。除了直接看启动终端外，还可用 `-Follow` 在任意空闲终端附加观察，避免切窗口：

```
# 在外部 PowerShell 窗口启动后，于空闲终端持续观察某个服务的实时日志
RunCommand: cd "scripts" ; .\start-bemp-env.ps1 -Service served -Follow
→ target_terminal: "new", blocking: false

# 先看最近 200 行历史，再跟随新增（服务已运行很久、日志很长时很有用）
RunCommand: cd "scripts" ; .\start-bemp-env.ps1 -Service adapter -Follow -Tail 200
→ target_terminal: "new", blocking: false
```

- `-Follow` 不启动服务，只跟随其最新 run-log（含 `.stderr`）；`-Tail N` 先回看末尾 N 行。
- 着色规则：ERROR/异常/堆栈→红，WARN→黄，DEBUG→灰，INFO→青；被捕获到文件时自动关闭着色。
- 排查问题时优先看实时滚动日志，`-Status` 仅看端口级状态。

## 当前终端模式注意事项（`-InCurrentTerminal`）

| 操作 | 终端策略 | 原因 |
|------|---------|------|
| 启动服务 | `target_terminal: "new"` | 服务独占终端，前台实时滚动日志 |
| 检查状态 | `target_terminal: "new"` | 复用会杀死服务 |
| 查看日志 | `-Follow`（空闲终端）或 `CheckCommandStatus` | 只读，安全，且不干扰运行服务的终端 |

**致命错误**：在已运行服务的终端执行新命令会终止服务进程。

## 常见错误及避免

| 错误行为 | 后果 | 正确做法 |
|---------|------|---------|
| 需要当前终端前台观察时漏加 `-InCurrentTerminal` | 脚本改为新开窗口，当前终端不显示实时日志 | 明确使用 `-InCurrentTerminal`；默认无参数为外部窗口 |
| 状态检查复用服务终端 | 杀死服务 | 始终用新终端或外部终端模式 |
| 不加 `-WaitForDeps` 直接启动Served | 基础设施未就绪导致启动失败 | 使用 `-WaitForDeps` |
| 多服务用同一当前终端 | 后启动杀死先启动 | 默认外部窗口，或每服务独立终端 |
