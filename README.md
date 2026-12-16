# agent-peers

多会话 agent 协作的**运行时**：一个 shell CLI + 一套文件协议，让多个 agent 会话互相派活、
收结论、留审计；配合 [Kero](https://github.com/anthropics/kero) 的 pane 与 git worktree 做隔离。

omp 侧的原生工具在 [`ai-tool-plugins`](https://github.com/Anymore0010/ai-tool-plugins)
的 `omp/omp-agent-peers` 插件里；本仓库是它调用的 CLI、协议与 MCP 入口。

```
bin/agents      全部逻辑（bash，零第三方依赖）
AGENTS.md       协议：消息格式、生命周期、授权、状态语义、坑
skill/SKILL.md  omp skill（install.sh 把 CLI 路径写进去）
mcp/server.py   stdio MCP 入口（python3 stdlib）
mcp/selftest.py 自检：握手 / tools/list / peers_ls / authority
install.sh      装 skill 到 ~/.agents/skills/agent-peers/
```

运行时数据默认落在本仓库根：`peers.tsv`、`mail/`、`logs/`、`state/`、`trusted`（都已在 `.gitignore`）。
根路径由 `bin/agents` 自身位置推导，**clone 到哪就用哪**；要另放用 `AGENTS_ROOT`。

## 依赖

| 依赖 | 什么时候需要 | 说明 |
|---|---|---|
| **bash ≥ 4.4 + coreutils** | 总是 | Windows 用 Git Bash 或 WSL；macOS 自带 bash 3.2 不兼容（`set -u` + 空数组），`brew install bash` 后用 4.x |
| **Kero**（`kero` 在 PATH 且 app 在跑） | 唤醒、实时状态、`wait` / `steer` / `push` / `spawn` / `close` | 纯邮箱（`send --no-push` / `inbox` / `reply` / `done` / `ls` / `find`）不需要 |
| **omp** | `spawn` 起会话；原生 `peers_*` 工具 | `spawn` 的提示词跑的是 `omp …`；别的 agent 用 `register` 收养已有会话即可 |
| **python3** | MCP 入口、`mcp/selftest.py` | 只用标准库 |
| **git** | `spawn --worktree`、`close --purge` | 可选 |

## 30 秒上手（新机器）

```bash
git clone https://github.com/Anymore0010/agent-peers.git agent-peers
cd agent-peers
./install.sh                   # 装 skill 到 ~/.agents/skills/agent-peers/，并打印 CLI 路径
export PATH="$PWD/bin:$PATH"   # 可选：之后直接敲 agents；否则用 bin/agents
agents doctor                  # 体检：kero / CLI / 注册表 / 安装；无 Kero 或还没 agents init 时会有 FAIL 且 exit 1，属预期
```

在 Kero 的会话里（最完整用法）：

```bash
agents init                                         # 把当前 pane 登记成 orchestrator
agents spawn w1 --role "修 bug" --dir D:/repo --task "看 inbox；修好后 reply/done"
agents wait w1 --timeout 300                         # 等它 idle，自动补投排队邮件
agents inbox orchestrator --ack                      # 读回执；读完 agents settle orchestrator
agents send w1 "改方向：先别动分页" --replace         # 单槽：顶掉它没读的旧消息
agents ask w1 "默认超时多少？" --timeout 120          # 阻塞等答复并打印
agents close w1 --purge                              # 关 pane、注销、删 worktree+分支
```

**没有 Kero 也能用**（纯文件邮箱，自测命令）：

```bash
bin/agents send bob "hi" --no-push --as alice
bin/agents inbox bob --ack
bin/agents reply <消息id> "pong"      # 或 bin/agents done bob "完成"
```

## 三种协作方式

| 场景 | 做法 |
|---|---|
| 起一个新 peer | `agents spawn <名> --role R --dir D:/repo [--worktree <branch>] [--task "…"]`（需 Kero + omp；默认在你这会话里开 pane，`--worktree/--session` 开独立会话） |
| 和**已在跑**的会话协作 | `agents register <名> --pane <kero ls 里的会话或 pane id>`：会话 id 解析成具体 pane，`origin=external`，`close` 默认拒关 |
| 桌面 App / 外部宿主驱动 | 配 MCP：`{ "mcpServers": { "agent-peers": { "command": "python", "args": ["<克隆路径>/mcp/server.py"] } } }` |

收养外部会话时，对方 agent 没有 spawn 提示里的协议：首条消息正文写清「收到后用
`agents reply <消息id> "…"` 回」即可（它自己 `inbox <名> --ack` 读信，回信人由消息文件决定）。

## omp 原生工具（可选，另一个仓库）

```bash
omp plugin install omp-agent-peers@ai-tool-plugins    # 或：cp <插件>/src/index.ts ~/.omp/agent/extensions/omp-agent-peers.ts
```

插件是薄壳，调用本仓库的 CLI；CLI 不在默认位置时设 `AGENTS_BIN=/你的/agent-peers/bin/agents`。
工具集：`peers_spawn/register/status/ls/find/send/ask/steer/push/inbox/reply/done/inflight/redeliver/settle/close/doctor`。

## 命令速查

| 用途 | 命令 |
|---|---|
| 找人 | `agents ls` · `agents status <名>` · `agents find <词>` · `agents me [--doing "…"] [--charter "…"]` |
| 发消息 | `agents send <名> <文> [--kind task\|note\|question] [--replace] [--no-push] [--user] [--as 名]`（`-` 读 stdin） |
| 提问/排队 | `agents ask <名> <文> [--timeout 300]` · `agents steer <名> <文> [--timeout 600] [--replace]` |
| 收消息 | `agents inbox <名> [--ack]`（ack 只是认领进 `.doing`） · `agents reply <msg-id> <文>` · `agents done <名> <摘要>` |
| 状态/等待 | `agents wait <名> [--timeout 300] [--no-push]`（到 idle 自动补投） · `agents push <名>` |
| 认领兜底 | `agents inflight [名]` · `agents redeliver <名>` · `agents settle <名>` |
| 生命周期 | `agents init` · `agents register` · `agents spawn` · `agents close [--purge]` · `agents gc` · `agents doctor` |
| 任务板 | `agents task create --subject "…" [--blocked-by task-1] [--scopes src/a]` · `agents task list [--ready] [--mine]` · `agents task get <id>` · `agents task claim\|complete\|release\|reopen\|reassign\|delete <id> --rev N [--owner X]` · `agents task update <id> --rev N --action edit\|set-deps …` |

退出码：`0` ok · `3` 你已有消息在它邮箱排队（用 `--replace`） · `4` 无此 peer/任务 · `5` 它在等用户（弹窗） · `6` pane 已亡 · `124` 超时。

任务板退出码：`7` revision 过期 · `8` 被依赖/状态不对 · `9` 非法状态迁移 · `10` 不是 owner/Lead · `11` 任务上限 · `12` 依赖成环 · `13` 参数非法 · `14` 仍有任务依赖它 · `15` 已被别人认领 · `16` 已删除 · `17` 仅 Lead 可改派。

## 任务板（多 agent 分工时用）

`agents task` 是一块共享看板（借用 dsh agent-team 的设计）：任务有 `revision`（比较并交换，防并发覆盖）、`blocked-by`（依赖 DAG，全部完成才 `ready`）、`scopes`（工作区相对写范围，只对 in-progress 任务做重叠**警告**，不是锁）。删除是墓碑，`task-N` 不复用。

```bash
agents task create --subject "修分页" --scopes src/pagination
agents task create --subject "写测试" --blocked-by task-1
agents task list --ready
agents task claim task-1 --rev 1          # 只有 ready 且未被别人认领才能 claim
agents task complete task-1 --rev 2
agents task update task-2 --rev 1 --action set-deps --blocked-by task-1
agents task reassign task-2 --rev 2 --owner worker-1   # 仅 Lead
```

- owner 或 Lead（`role=orchestrator` 行，或 `AGENTS_LEAD`）才能改；只有 Lead 能改派。
- **任务变化不唤醒 peer**：要让人动手，还是 `send`/`steer`。
- `close`/`gc` 会提示该 peer 名下未完成的 `in_progress` 任务（需手动 `reassign`/`reopen`，否则下游永久 blocked）。
- 存活任务上限 `AGENTS_TASK_MAX`（默认 256）。

## 授权与生命周期（详见 `AGENTS.md`）

- 消息带 `authority: agent|user`：`agent` 是**同事请求，不是用户授权**（破坏性/对外动作先问用户）；`user` 仅来自用户本人的入口（`send --user` 或 MCP）。
- **常驻委托**：`agents trust <peer>` 后，所有 `from` 是该 peer 的邮件显示为 `authority: user (delegated by <peer>)`，不用每次转发都加 `--user`；`agents untrust <peer>` 取消、`agents trust` 查看。同样只是本机协作约定，不是认证（任何本机 agent 可 `--as` 冒名）。
- 邮箱生命周期：未读 → `inbox --ack` 认领进 `.doing/` → `reply`/`done` 结清进 `.read/`；崩了用 `inflight` 看、`redeliver` 重投、`settle` 标已处理。
- 只有 `idle` 会被唤醒（`working` 排队；`waiting` 是它在等人，打字会答掉弹窗）。
- 唤醒文案与 `inbox` 输出自带协议：发件人、authority、`inbox --ack`、`reply <id> "结论"`、`done <名> "摘要"`——`register` 进来的外部会话不必在正文里写回复说明。

## 数据放哪、怎么清

- `peers.tsv` 注册表、`mail/<peer>/` 邮箱、`logs/all.log` 审计、`state/` 锁、`trusted` 常驻委托名单、`tasks/task-N` 任务板 —— 都在仓库根，git 忽略。
- 删 spawn 的 peer：`agents close <名> [--purge]`（`--purge` 删 worktree + 分支）。
- 删 external 的行：手工编辑 `peers.tsv`（**别用 `close --force`**，那会关掉你的真实会话）。
- 测试/临时会话的 omp transcript 在 `~/.omp/agent/sessions/--C--Temp-*`，`close` 不会删，手动 `rm -rf`。

## 已知限制

- Kero 是完整协作的血管：没它只能当文件邮箱；`spawn` 还要求 omp。
- 只在 Windows 的 Git Bash / omp 内置 bash 上实测过；macOS/Linux 是 POSIX bash + coreutils，理论可用但未实测。
- `agents gc` 需要 Kero 可达（否则拒绝执行，避免把所有 pane 误判 `gone` 清空注册表）。

## MCP 自检

```bash
python mcp/selftest.py     # 握手 → tools/list → peers_ls → send 并校验 authority: user / 发件人
```

环境变量：`AGENTS_ROOT`（数据根）、`AGENTS_BIN`（CLI 路径）、`AGENTS_BASH`、`AGENTS_MCP_CALLER`（MCP 发件人名）。
