# agent-peers

多会话 agent 协作的**运行时**：一个 shell CLI + 一套文件协议，让多个 agent 会话互相派活、
收结论、留审计；配合 [Kero](https://github.com/anthropics/kero) 的 pane 与 git worktree 做隔离。

omp 侧的原生工具封装在 [`ai-tool-plugins`](https://github.com/Anymore0010/ai-tool-plugins)
的 `omp/omp-agent-peers` 插件里；本仓库是它调用的 CLI 与协议。

```
bin/agents      全部逻辑（bash，零第三方依赖）
AGENTS.md       协议：消息格式、peer 义务、状态语义、坑
skill/SKILL.md  omp skill（让 agent 一看到就知道怎么用）
install.sh      把 skill 装到 ~/.agents/skills/agent-peers/
```

运行时数据默认落在本仓库根（`peers.tsv`、`mail/`、`logs/`、`state/`，已被 `.gitignore`
排除）——根路径由 `bin/agents` 自身位置推导，clone 到哪就用哪；换位置用 `AGENTS_ROOT`。

## 开箱即用程度（别拿到就能跑的部分）

| 能力 | 需要什么 |
|---|---|
| `send --no-push` / `inbox` / `reply` / `done` / `ls` / `find`（纯文件邮箱） | 只要 bash + coreutils；不需要 Kero、不需要 omp |
| 唤醒、`status` 实时状态、`wait`、`steer`、`push`、`spawn`、`close` | 需要 **Kero**（`kero` 在 PATH 且 app 在跑） |
| `spawn` 起来的是 omp 会话 | 需要 **omp**；要别的 agent 自己 `register` 现有会话（external） |
| MCP 入口 | 需要 **python3**（`mcp/server.py`，stdlib only） |
| omp 原生 `peers_*` 工具 | 在另一个仓库 `ai-tool-plugins/omp/omp-agent-peers`，装好后用 `AGENTS_BIN` 指向本仓库的 `bin/agents`（默认 `D:/Projects/agent-peers/bin/agents`） |
| skill | `./install.sh` 装到 `~/.agents/skills/agent-peers/` |

## 快速开始

```bash
A=./bin/agents
$A init                                      # 把当前 pane 登记成 orchestrator
$A spawn w1 --role "修 calc/mean.py" --dir D:/repo --worktree fix-mean --task "…"
$A ls                                        # working/idle/waiting/gone
$A send w1 "把分页修好"                       # 写邮箱 + 仅 idle 时唤醒
$A send w1 "改方向" --replace                 # 单槽：顶掉它没读的旧消息
$A ask w1 "默认超时多少？" --timeout 120       # 阻塞等答复并打印
$A steer w1 "备注：别动 staging" --timeout 600 # 排队等它 idle 后自动投递（不打断当前 turn）
$A wait w1 --timeout 300                      # 0 idle · 5 等用户 · 6 pane 亡 · 124 超时；到 idle 自动补投
$A push w1                                    # 手动补投（wait 已自动做）
$A inflight ; $A redeliver w1 ; $A settle w1  # 看认领未结清 / 重投 / 标已处理
$A me --doing "在跑测试" --charter "维护 parser"
$A find parser ; $A doctor                    # 按职责找人 / 环境自检
$A inbox orchestrator --ack                  # 读回执并入档
$A reply <msg-id> "已修复，44 tests OK"       # 线程化追问
$A done w1 "摘要" ; $A close w1 --purge
```

## 授权：同事请求 ≠ 用户授权

每条消息带 `authority: agent|user`（默认 `agent`，`send --user` 才标成用户）。接收方按它行事：

- `agent`：来自另一个 agent。删除、推送、部署、花钱这类动作先回问用户，别直接做。
- `user`：用户本人（终端或未来的 MCP/桌面入口）的指令。

`inbox` 会在每条消息前打印这条判定，唤醒文案也带「来自 agent，不是你用户的授权」。
这条规则写进了 peer 的 spawn 提示，所以逆向派活也不会把同事当成用户。

`$A help` 有全部命令。

## MCP 入口（桌面 App / 其他宿主）

`mcp/server.py` 是 stdio MCP 服务，把同一套命令暴露成工具（`peers_ls/status/find/send/ask/steer/push/inbox/reply/spawn/close/done/doctor`）。
经由它发出的一切都带 `authority: user`——调用者是用户本人，不是同事 agent。发送者名字取自 MCP 客户端的
`clientInfo.name`，同时就是该调用者的邮箱：peer 的答复会落在 `peers_inbox`（默认读自己的信箱）。

```jsonc
// Claude Desktop / 其他 MCP 客户端配置示例
{ "mcpServers": { "agent-peers": { "command": "python", "args": ["<你的克隆路径>/mcp/server.py"] } } }
```

自检：`python mcp/selftest.py`（握手 → tools/list → peers_ls → 一次 send 并校验 `authority: user` 与发件人）。
环境变量：`AGENTS_MCP_CALLER` 覆盖发件人名字，`AGENTS_BIN` / `AGENTS_BASH` / `AGENTS_ROOT` 同 CLI。

## 和已有会话协作（不 spawn）

`kero ls` 里的会话 id 直接收养即可，注册时解析成它当前的 pane id 并标 `origin=external`（`close` 默认拒关）：

```bash
$A register autoeval --pane 4j2kdsg --role "AutoEval 开发"   # session 4j2kdsg → pane qjrtvqr
$A register prot --pane xirsunp --role "PROT 协议标注系统"
$A send prot "把这个需求转给 autoeval：…"                    # 或直接 send autoeval …
```

对方 agent 没有 spawn 提示里的协议：首条消息正文写清「收到后用 `agents reply <消息id> "…"` 回」即可
（它自己 `inbox <名> --ack` 读信，回信人由消息文件决定）。实测 xirsunp ↔ 4j2kdsg 往来一轮
（`prot → autoeval` 的 note，`autoeval → prot` 的 `PONG-PROT` answer，reply-to 对得上）。

## 谁能用

| 宿主 | 用法 |
| --- | --- |
| omp | 装 `omp-agent-peers` 插件 → 8 个 `peers_*` 原生工具；或只装 skill 手敲 `bin/agents` |
| Claude Code / Codex / 其它 agent | 让它读 `AGENTS.md` 后直接跑 `bin/agents`（纯 bash + 文件） |
| 脚本 / CI | 同上，`--no-push` 时完全不需要 Kero |

## 依赖 Kero 到什么程度

| 能力 | 需要 Kero？ |
| --- | --- |
| `send`（`--no-push`）/ `inbox` / `reply` / `done` | 否，纯文件 |
| `send` 默认（唤醒对端）/ `status` / `ls` 的实时状态 | 是（`kero status` / `kero send`） |
| `spawn` / `close` | 是（`kero split` / `kero new` / `kero close`） |
| `gc` | 部分：没有 Kero 时所有 pane 都会判成 `gone`，别在无 Kero 环境跑 |

没有 Kero 时，`send` 仍会落盘，只是提示 `peer is gone — not pushed`，对端下次
`inbox --ack` 依旧能读到。

## 协议与边界

见 `AGENTS.md`：只在 `idle` 唤醒（`waiting` 是它在等人，打字会答掉弹窗）、投递≠处理、
`spawn` 只等到待命轮结束且 `--task` 走邮件、`close` 拒绝关自己的 pane、worktree/分支默认保留。

## 安装 skill

```bash
./install.sh          # 复制 skill/SKILL.md 到 ~/.agents/skills/agent-peers/
```

MIT。
