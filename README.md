# agent-peers

多会话 agent 协作的**运行时**：一个 shell CLI + 一套文件协议，让多个 agent 会话互相派活、
收结论、留审计；配合 [Kero](https://kero.sh/)（面向 coding agent 的终端，会话常驻 `kerod` 守护进程）的 pane 与 git worktree 做隔离。

omp 侧的原生工具在 [`ai-tool-plugins`](https://github.com/Anymore0010/ai-tool-plugins)
的 `omp/omp-agent-peers` 插件里；本仓库是它调用的 CLI、协议与 MCP 入口。

```
bin/agent-peers      全部逻辑（bash，零第三方依赖）
AGENTS.md       协议：消息格式、生命周期、授权、状态语义、坑
skill/SKILL.md  omp skill（install.sh 把 CLI 路径写进去）
mcp/server.py   stdio MCP 入口（python3 stdlib）
mcp/selftest.py 自检：握手 / tools/list / peers_ls / authority
install.sh      装 skill 到 ~/.agents/skills/agent-peers/
```

运行时数据默认落在本仓库根：`peers.tsv`、`mail/`、`logs/`、`state/`、`trusted`（都已在 `.gitignore`）。
根路径由 `bin/agent-peers` 自身位置推导，**clone 到哪就用哪**；要另放用 `AGENTS_ROOT`。

## 依赖

| 依赖 | 什么时候需要 | 说明 |
|---|---|---|
| **bash ≥ 4.4 + coreutils** | 总是 | Windows 用 Git Bash 或 WSL；macOS 自带 bash 3.2 不兼容（`set -u` + 空数组），`brew install bash` 后用 4.x |
| **Kero**（[kero.sh](https://kero.sh/)，`kero` 在 PATH 且 `kerod` 在跑） | 唤醒、实时状态、`wait` / `steer` / `push` / `spawn` / `close` | 面向 coding agent 的终端：会话跑在 `kerod` 守护进程里，`kero` CLI 可读写 pane、驱动 Claude Code / Codex 等；纯邮箱（`send --no-push` / `inbox` / `reply` / `done` / `ls` / `find`）不需要 |
| **omp** | `spawn` 起会话；原生 `peers_*` 工具 | `spawn` 的提示词跑的是 `omp …`；别的 agent 用 `register` 收养已有会话即可 |
| **python3** | MCP 入口、`mcp/selftest.py` | 只用标准库 |
| **git** | `spawn --worktree`、`close --purge` | 可选 |

## 30 秒上手（新机器）

```bash
git clone https://github.com/Anymore0010/agent-peers.git agent-peers
cd agent-peers
./install.sh                   # 装 skill 到 ~/.agents/skills/agent-peers/，并打印 CLI 路径
export PATH="$PWD/bin:$PATH"   # 可选：之后直接敲 agent-peers；否则用 bin/agent-peers
agent-peers doctor                  # 体检：kero / CLI / 注册表 / 安装；无 Kero 或还没 agent-peers init 时会有 FAIL 且 exit 1，属预期
```

在 Kero 的会话里（最完整用法）：

```bash
agent-peers init                                         # 把当前 pane 登记成 orchestrator
agent-peers spawn w1 --role "修 bug" --dir D:/repo --task "看 inbox；修好后 reply/done"
agent-peers wait w1 --timeout 300                         # 等它 idle，自动补投排队邮件
agent-peers inbox orchestrator --ack                      # 读回执；读完 agent-peers settle orchestrator
agent-peers send w1 "改方向：先别动分页" --replace         # 顶掉你发给它还没读的旧消息（队列默认允许积压）
agent-peers ask w1 "默认超时多少？" --timeout 120          # 阻塞等答复并打印
agent-peers close w1 --purge                              # 关 pane、注销、删 worktree+分支
```

**没有 Kero 也能用**（纯文件邮箱，自测命令）：

```bash
bin/agent-peers send bob "hi" --no-push --as alice
bin/agent-peers inbox bob --ack
bin/agent-peers reply <消息id> "pong"      # 或 bin/agent-peers done bob "完成"
```

## 三种协作方式

| 场景 | 做法 |
|---|---|
| 起一个新 peer | `agent-peers spawn <名> --role R --dir D:/repo [--worktree <branch>] [--task "…"]`（需 Kero + omp；默认在你这会话里开 pane，`--worktree/--session` 开独立会话） |
| 和**已在跑**的会话协作 | `agent-peers register <名> --pane <kero ls 里的会话或 pane id>`：会话 id 解析成具体 pane，`origin=external`，`close` 默认拒关 |
| 桌面 App / 外部宿主驱动 | 配 MCP：`{ "mcpServers": { "agent-peers": { "command": "python", "args": ["<克隆路径>/mcp/server.py"] } } }` |

收养外部会话时不用在正文里教它回信：唤醒文案自带发件人、authority 和 `inbox <名> --ack`，
`inbox` 每条末尾打印 `reply <消息id> "结论"` / `done <名> "摘要"` 的现成命令，正文只写任务本身。

## omp 原生工具（可选，另一个仓库）

```bash
omp plugin install omp-agent-peers@ai-tool-plugins    # 或：cp <插件>/src/index.ts ~/.omp/agent/extensions/omp-agent-peers.ts
```

插件是薄壳，调用本仓库的 CLI；CLI 不在默认位置时设 `AGENTS_BIN=/你的/agent-peers/bin/agent-peers`。
工具集：`peers_spawn/register/status/ls/find/send/ask/steer/push/inbox/reply/done/inflight/redeliver/settle/task/close/doctor`。

## 命令速查

| 用途 | 命令 |
|---|---|
| 找人 | `agent-peers ls` · `agent-peers status <名>` · `agent-peers find <词>` · `agent-peers me [--doing "…"] [--charter "…"]` |
| 发消息 | `agent-peers send <名> <文> [--kind task\|note\|question] [--replace] [--no-push] [--user] [--as 名]`（`-` 读 stdin） |
| 提问/排队 | `agent-peers ask <名> <文> [--timeout 300]` · `agent-peers steer <名> <文> [--timeout 600] [--replace]` |
| 收消息 | `agent-peers inbox <名> [--ack]`（ack 只是认领进 `.doing`） · `agent-peers reply <msg-id> <文>` · `agent-peers done <名> <摘要>` |
| 状态/等待 | `agent-peers wait <名> [--timeout 300] [--no-push]`（到 idle 自动补投） · `agent-peers push <名>` |
| 认领兜底 | `agent-peers inflight [名]` · `agent-peers redeliver <名>` · `agent-peers settle <名>` |
| 生命周期 | `agent-peers init` · `agent-peers register` · `agent-peers spawn` · `agent-peers close [--purge]` · `agent-peers gc` · `agent-peers doctor` |
| 任务板 | `agent-peers task create --subject "…" [--blocked-by task-1] [--scopes src/a]` · `agent-peers task list [--ready] [--mine]` · `agent-peers task get <id>` · `agent-peers task claim\|complete\|release\|reopen\|reassign\|delete <id> --rev N [--owner X]` · `agent-peers task update <id> --rev N --action edit\|set-deps …` |

退出码：`0` ok · `3` 你已有消息在它邮箱排队（用 `--replace`） · `4` 无此 peer/任务 · `5` 它在等用户（弹窗） · `6` pane 已亡 · `124` 超时。

任务板退出码：`7` revision 过期 · `8` 被依赖/状态不对 · `9` 非法状态迁移 · `10` 不是 owner/Lead · `11` 任务上限 · `12` 依赖成环 · `13` 参数非法 · `14` 仍有任务依赖它 · `15` 已被别人认领 · `16` 已删除 · `17` 仅 Lead 可改派。

## 任务板（多 agent 分工时用）

`agent-peers task` 是一块共享看板（借用 dsh agent-team 的设计）：任务有 `revision`（比较并交换，防并发覆盖）、`blocked-by`（依赖 DAG，全部完成才 `ready`）、`scopes`（工作区相对写范围，只对 in-progress 任务做重叠**警告**，不是锁）。删除是墓碑，`task-N` 不复用。

```bash
agent-peers task create --subject "修分页" --scopes src/pagination
agent-peers task create --subject "写测试" --blocked-by task-1
agent-peers task list --ready
agent-peers task claim task-1 --rev 1          # 只有 ready 且未被别人认领才能 claim
agent-peers task complete task-1 --rev 2
agent-peers task update task-2 --rev 1 --action set-deps --blocked-by task-1
agent-peers task reassign task-2 --rev 2 --owner worker-1   # 仅 Lead
```

- owner 或 Lead（`role=orchestrator` 行，或 `AGENTS_LEAD`）才能改；只有 Lead 能改派。
- **任务变化不唤醒 peer**：要让人动手，还是 `send`/`steer`。
- `close`/`gc` 会提示该 peer 名下未完成的 `in_progress` 任务（需手动 `reassign`/`reopen`，否则下游永久 blocked）。
- 存活任务上限 `AGENTS_TASK_MAX`（默认 256）。

## 授权与生命周期（详见 `AGENTS.md`）

- 消息带 `authority: agent|user`：`agent` 是**同事请求，不是用户授权**（破坏性/对外动作先问用户）；`user` 仅来自用户本人的入口（`send --user` 或 MCP）。
- **常驻委托**：`agent-peers trust <peer>` 后，所有 `from` 是该 peer 的邮件显示为 `authority: user (delegated by <peer>)`，不用每次转发都加 `--user`；`agent-peers untrust <peer>` 取消、`agent-peers trust` 查看。同样只是本机协作约定，不是认证（任何本机 agent 可 `--as` 冒名）。
- 邮箱生命周期：未读 → `inbox --ack` 认领进 `.doing/` → `reply`/`done` 结清进 `.read/`；崩了用 `inflight` 看、`redeliver` 重投、`settle` 标已处理。
- 只有 `idle` 会被唤醒（`working` 排队；`waiting` 是它在等人，打字会答掉弹窗）。
- 唤醒文案（短）：`新消息 <id> 自 <from>（agent|user|user-delegated）— 运行：<bin> inbox <名> --ack`；`inbox` 每条末尾打印 `reply <id> "结论"` / `done <名> "摘要"`——`register` 进来的外部会话不必在正文里写回复说明。

## 群组（广播 / @某人）

`groups/<名>` 是一行一个成员的列表。群消息走**共享群收件箱** `mail/@<群>/`：一条消息只存一份，成员用 `inbox @<群> --ack` 读取并共享认领状态。

```bash
agent-peers group create team prot autoeval       # 同名群会被拒绝
agent-peers group add team worker-1
agent-peers group remove team worker-1
agent-peers group show team          # 或 group ls
agent-peers send @team "所有人同步：今天只修 carControl"     # 广播：写入 mail/@team/，唤醒所有 idle 成员（积压时发汇总）
agent-peers send @team --to autoeval "只做这一条"            # @某人：mention 头，只唤醒 autoeval
agent-peers inbox @team --ack                               # 成员读取并认领（共享 .doing/.read）
agent-peers reply <消息id> --as autoeval "收到"               # 回到原发送者
```

- 群邮箱按到达顺序排队（可积压；`--replace` 顶掉同一发送者给该群的全部未读）；广播唤醒所有 idle 成员（已有积压发汇总，3 秒内不重复），`--to` 只在被 @ 的成员上唤醒。
- **共享认领（团队队列语义）**：群消息只有一份，第一个 `inbox @team --ack` 的成员认领全部未读并负责处理；其他成员随后不再看到未读（历史在 `mail/@team/.read/`）。这是**共享队列**，不是每人独立已读游标。
- `inflight @team` / `settle @team` / `push @team` / `redeliver @team` 均支持群；`done @team` 会被拒绝（群邮件的结清方式是 `reply` 或 `settle @team`）。
- `group delete team` 会把共享收件箱整体归档到 `mail/.archive/@team.<ts>/`（含 `.doing`/`.read`），随后同名重建不会复活旧消息；若 `mail/@team/` 有残留（非正常删除），`group create` 会拒绝并提示先处理。
- 成员各自仍可收点对点私信（`mail/<peer>/`）；两者互不影响。

### 按 Kero 项目自动建群 / 自动入群

```bash
agent-peers group create ae --project AutoEval        # 绑定 Kero 项目（名字或 id；可重复绑定多个）
agent-peers group bind ae AutoEval --project FieldGo  # 追加绑定
agent-peers group unbind ae [项目]                     # 移除单个绑定；不给项目则全部解绑
agent-peers group show ae                             # 显示 project + 解析后的全部成员
agent-peers spawn worker-9 --role "修分页" --group ae  # 在该项目下新建 Kero 会话（kero new -p），自动入群
agent-peers spawn w2 --role "写测试" --group ae --project FieldGo   # 群绑定多个项目时用 --project 指定
```

- 绑定记录在 `groups/<群>.project`（每行一个项目 id，支持**多个项目**）；成员 = 显式成员 ∪ 这些项目下 `kero ls --json` 的 **agent 会话**（有 `agentSession`；纯 shell 忽略）。
- `group show/ls` 只读不写注册表（未登记会话先显示为 Kero 会话 id）；真正投递 `send @群` 时才把未登记会话自动登记为 peer（名字 = Kero 会话 id，`role=kero <项目>`，`origin=auto`），因此**新建会话自动入群**；`close` 对 `auto`/`external` 默认拒绝。
- `spawn --group <群>` 用 `kero new -p <项目>` 建会话并解析 Kero 返回的会话 id 为具体 pane 再登记；群绑多个项目时加 `--project <项目>`。
- 项目成员的移除：`group remove` 会拒绝（改 `group unbind` 或把会话移出项目）；`group delete` 同样归档群邮箱。

## 数据放哪、怎么清

- `peers.tsv` 注册表、`mail/<peer>/` 邮箱、`mail/@<群>/` 共享群收件箱、`logs/all.log` 审计、`state/` 锁、`trusted` 常驻委托名单、`groups/<群>` 群组名单、`tasks/task-N` 任务板 —— 都在仓库根，git 忽略。
- 删 spawn 的 peer：`agent-peers close <名> [--purge]`（`--purge` 删 worktree + 分支）。
- 删 external 的行：手工编辑 `peers.tsv`（**别用 `close --force`**，那会关掉你的真实会话）。
- 测试/临时会话的 omp transcript 在 `~/.omp/agent/sessions/--C--Temp-*`，`close` 不会删，手动 `rm -rf`。

## 已知限制

- Kero 是完整协作的血管：没它只能当文件邮箱；`spawn` 还要求 omp。
- 只在 Windows 的 Git Bash / omp 内置 bash 上实测过；macOS/Linux 是 POSIX bash + coreutils，理论可用但未实测。
- `agent-peers gc` 需要 Kero 可达（否则拒绝执行，避免把所有 pane 误判 `gone` 清空注册表）。

## MCP 自检

```bash
python mcp/selftest.py     # 握手 → tools/list → peers_ls → send 并校验 authority: user / 发件人
```

环境变量：`AGENTS_ROOT`（数据根）、`AGENTS_BIN`（CLI 路径）、`AGENTS_BASH`、`AGENTS_MCP_CALLER`（MCP 发件人名）。
