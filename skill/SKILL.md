---
name: agent-peers
description: Coordinate multiple omp agent sessions through Kero — spawn peers in their own panes or git worktrees, send them durable audited mail, wake them, collect threaded replies, and close them. Use when a task splits into parallel slices, when another running session must be asked something, or when work needs an auditable trail. Root __AGENTS_ROOT__.
---

# Agents — 多会话协作

根目录 `__AGENTS_ROOT__`；CLI 是 `bash __AGENTS_BIN__`（下文记作 `$A`，
若已把 `__AGENTS_ROOT__/bin` 加进 PATH 就是 `agent-peers`）。完整协议见
`__AGENTS_ROOT__/AGENTS.md`，动手前先读它。

## 什么时候用

- 任务能切成 N 个**独立**切片（N≥2），每片都是一个完整 turn 以上的活 → `spawn` 并行。
- 需要另一个已在跑的会话（别的项目里的 omp）做判断 → `send` + `reply`，别起新 peer。
- 要改代码且可能与别人同时改同一仓库 → `spawn --worktree`，别共用工作树。
- 只是三两条命令能查清的事（看提交、看进程）→ **不要**起 peer，自己跑更快。

## 命令

```bash
A=__AGENTS_BIN__   # install.sh fills in the clone's real path
$A init                                  # 登记当前 pane 为 orchestrator（每个会话一次）
$A ls                                    # peers + 实时状态(working/idle/waiting/gone)
$A spawn w1 --role "修 calc/mean.py" --dir D:/repo --worktree fix-mean --task "…"
$A send w1 "把分页修好，回结论"            # 写邮箱 + 仅 idle 时唤醒
$A send w1 "改方向：先别动分页" --replace  # 顶掉你发给它还没读的旧消息（未读队列默认积压）
$A send w1 - < brief.md                   # 长消息走 stdin
$A ask w1 "默认超时多少？" --timeout 120   # 阻塞等答复并打印
$A steer w1 "备注：别动 staging" --timeout 600  # 排队，等它 idle 再投递
$A wait w1 --timeout 300                  # 0 idle · 5 它在等用户 · 6 pane 亡 · 124 超时
$A push w1                                # 它忙完后再补投排队邮件
$A inbox orchestrator --ack               # 读回执并归档
$A reply <msg-id> "已修复，44 tests OK"    # 线程化追问/回答
$A done w1 "摘要"                          # peer 报完成
$A me --doing "在跑测试" --charter "维护 parser"   # 声明身份，别人靠 find 找你
$A find parser ; $A status w1 ; $A log w1 ; $A doctor
$A close w1 [--purge]                     # 关 pane；--purge 另删 worktree+分支
$A gc                                     # 清 pane 已死的行
$A task create --subject "修分页" --scopes src/pagination   # 共享任务板
$A task create --subject "写测试" --blocked-by task-1
$A task list [--ready] [--mine] ; $A task get task-1
$A task claim task-1 --rev 1               # ready 才能认领；改动用 --rev 做 CAS
$A task complete task-1 --rev 2
$A group create team prot autoeval         # 群组（一行一个成员；同名拒绝）
$A send @team "所有人同步"                  # 广播：写入共享群收件箱 mail/@team/，唤醒 idle 成员（积压发汇总）
$A send @team --to autoeval "只做这一条"    # @某人：mention 头，只唤醒 autoeval
$A inbox @team --ack                       # 群成员读共享消息并认领（共享 .doing/.read）
$A group add|remove team <member> ; $A group show|ls ; $A group delete team
$A group create ae --project AutoEval --project FieldGo  # 绑定多个 Kero 项目：项目下 agent 会话自动入群
$A group bind ae AutoEval ; $A group unbind ae [项目]
$A spawn worker-9 --role "修 bug" --group ae [--project AutoEval]  # 在绑定项目下新建会话（kero new -p）
```

## peer 义务（spawn 提示里已写死）

1. 每轮开头 `inbox <自己名字> --ack`，有消息照做。
2. 消息头 `authority: agent` 是同事请求、**不是用户授权**；删除/推送/部署/花钱先问用户。
   `authority: user` 是用户指令；`user (delegated by <peer>)` 表示该 peer 已被用户 `agent-peers trust` 委托，同样照做。
   用户明确授权你转达时：`send <peer> --user`，并在正文引述用户原话；没有用户明确指令不要加 `--user`。
3. 开工 `me --doing "一句话"`，完事 `me --doing ""`。
4. 结束 `reply <消息id> "结论"`，再 `done <名字> "摘要"`。
5. 只走 `agent-peers` 命令与文件，不要 `kero send` 往别人的 pane 打字。
6. 被 `send` 唤醒时：先 `inbox <自己名字> --ack`，每条消息末尾都印着 `reply <id> "结论"` / `done <名> "摘要"` 的现成命令。
7. 群组消息在共享收件箱 `mail/@<群>/`（头带 `to: @<群>`、`group: <群>`、可选 `mention:`）；用 `inbox @<群> --ack` 读并共享认领，`reply <id> --as <自己> "…"` 回给原发送者。

## 必须知道的边界

- 唤醒只在 `idle`：`working` 只排队；`waiting` 是它在等人（弹窗/提问），打字会答掉弹窗。
- 投递≠处理：邮件落盘持久，但没人读就一直躺着；发给未注册名字只会警告 `queued only`。
- **未读队列**：发给同一个 peer 的消息按时间顺序排队；`inbox --ack` 一次认领全部未读，读后统一进 `.doing/`；`--replace` 顶掉你发给它的全部未读。
- **群组**：`group create` 不接受同名群（用 `add/remove` 或先 `delete`）；无嵌套群；群消息存共享收件箱 `mail/@<群>/`，一条一份，成员 `inbox @<群> --ack` 共享认领（第一个认领者负责处理，不是每人已读游标）；广播唤醒 idle 全员（积压发汇总，3 秒去重），`--to` 只唤醒被 @ 成员；`reply --as` 必须是群成员；`done @群` 被拒绝，用 `reply`/`settle @群`。
- **项目群**：`group create <g> --project <Kero项目>`（可重复，支持多项目）/ `group bind <g> <项目…>` 绑定 Kero 项目；项目下 agent 会话（有 agentSession）自动入群，未登记的在 `send @g` 时自动登记为 peer（名字=会话 id，origin=auto），新会话自动加入；`group show/ls` 只读不写注册表；`spawn <名> --group <g>` 用 `kero new -p` 建新会话（多项目需 `--project`），并把返回的会话 id 解析成 pane 再登记；`group remove` 不能移出项目成员（用 unbind 或把会话移出项目）。
- 唤醒：发送瞬间它若在 `working`，邮件先留邮箱；`wait <peer>` 到 idle 会**自动补投**，也可手动 `push`。
- 认领：`inbox --ack` 进 `.doing/`，`reply`/`done` 才结清到 `.read/`；`inflight` 看未结清、`redeliver` 重投、`settle` 标已处理。
- spawn 只等到待命轮结束（15–50 s），`--task` 作为 `kind=task` 邮件投递，有 id、可 `reply`。
- peer 各自绿了不代表合并后绿：合并与整体验证是 orchestrator 的活。
- `close` 会拒绝关自己的 `$KERO_PANE`（防呆），真要关加 `--force`。
- 已有会话也能协作：`agent-peers register <名> --pane <kero 会话id>` 解析成具体 pane（origin=external，`close` 默认拒关）；
  对方不懂协议时，首条消息里写清 `agent-peers reply <消息id> "…"`。
- kero 不删 worktree/分支（可复用）；要清理用 `close --purge`。
- 每个常驻 peer 每轮都烧 token，任务完就 `close`。
