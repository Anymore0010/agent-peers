# Agents — 多会话协作根目录

本目录是 omp 会话之间协作的**共享状态**：谁在跑、给谁发了什么、做完了没有。
传输层是「文件邮箱 + `kero` 唤醒」，不是聊天记录：进程重启、会话中断，消息都还在。

```
D:/Projects/agent-peers/
  AGENTS.md       本协议
  bin/agents      CLI（bash，无 jq/node 依赖）
  peers.tsv       注册表：name role pane pid cwd parent created
  mail/<peer>/    未读消息 *.msg；读过的移到 mail/<peer>/.read/
  logs/all.log    追加式审计：ts from to kind msg-id
  state/          锁等临时状态
```

## 通道

| 通道 | 用途 | 谁用 |
|---|---|---|
| `bin/agents send/inbox/reply/done` | 持久、可审计、跨机器（换 root 即可） | 所有 peer 与 orchestrator |
| `kero send <pane> … --enter` | 唤醒：把「你有新消息」打进对端 TUI | CLI 自动做，**仅在 peer `idle` 时** |
| `write agent://<pid>` | 本机 in-harness 直推，秒级打断 | orchestrator 可选用，做加急 |
| `kero read/wait/status` | 兜底验证对端真实进度 | orchestrator |

投递 ≠ 处理：邮件落盘即持久，但 peer 只有在下一次 `inbox` 时才看见。所以**唤醒是必要的**，
而 peer 的义务是「每轮开头先 `inbox --ack`」。

## 消息格式

```
id: 20261215T143012-4f2c
from: reviewer-1
to: orchestrator
kind: task | answer | question | done | note
reply-to: <上一封的 id 或 ->
created: 2026-12-15T14:30:12
---
正文
```

`kind=done` 是终止信号：peer 报完就停，等父级再派活或 `agents close`。

## 命令

```bash
A=/d/Projects/agent-peers/bin/agents

$A init                                # 建树 + 把当前 pane 注册成 orchestrator
$A ls                                  # 所有 peer + 实时状态
$A spawn worker-1 --role "改前端" --dir D:/some-repo --task "看 inbox"
$A spawn worker-2 --role "写测试" --worktree feat-tests   # 独立分支 + 独立会话
$A send worker-1 "把数据集分页修好，回复结论"           # 写邮箱 + 自动唤醒
$A send worker-1 - < brief.md          # 长消息走 stdin
$A inbox orchestrator --ack            # 读回执并归档
$A reply <msg-id> "已修复，44 tests OK"
$A done worker-1 "分页修复完成"
$A status worker-1
```

`spawn` 只等到 peer 的**待命轮**结束就返回（不跑任务），`--task` 随后作为一封
`kind=task` 邮件投递：有 id、进 `logs/all.log`、对端能用 `reply` 引用。实测起一个 peer 约 15–40 s。
要同时起多个，用 `$A spawn … &` 并行，别串行等。

```bash
$A close worker-1                      # 关 pane + 注销；worktree/分支保留（可再 spawn 复用）
$A close worker-1 --purge              # 另外删掉 kero worktree 和它的分支
$A gc                                  # 清掉 pane 已死的条目
$A log worker-1
```

## peer 义务（spawn 的初始提示里已写死）

1. 每轮开头：`agents inbox <自己的名字> --ack`，有消息照做。
2. 结束：`agents reply <消息id> "结论"`，再 `agents done <名字> "摘要"`。
3. 只通过 `agents` 命令与文件通信；**不要** `kero send` 往别人的 pane 打字（kero 礼仪：
   不要往自己没开的 pane 里注入）。
4. 改代码的任务用 `--worktree`，避免两个 agent 同写一棵工作树。

## 约定与坑

- **peer 名是主键**：名字进注册表后才能被 `send` 自动唤醒。发往未注册/已关闭的名字只落邮件，
  CLI 会警告 `queued only`——不会有人读，除非之后 `register` 同名 pane。
- **worktree 不会自己消失**：`kero close` 只关 pane，分支和 `repo/.kero/worktrees/<branch>` 都还在
  （这是有意的：同名 peer 重起来能接着用）。要真清理用 `close --purge`；Windows 上若进程没退干净，
  目录会残留并提示 `directory still held`，进程退出后 `rm -rf` 即可。
- **状态含义**：只有 `idle` 会被唤醒。`working` 不推送（避免插进它的 turn）；
  `waiting` 表示它在等人（弹窗/提问），往那里打字会**答掉那个弹窗**，所以只留邮件并提示
  「peer needs the user」。`gone`/`exited` 用 `gc` 清掉。
- **pane id 会失效**：Kero 重建 pane（或会话被关后自动重开）后旧 id 变成 `gone`，
  跑一次 `agents init` 用当前 `$KERO_PANE` 重新登记自己；peer 同理 `register` 同名覆盖。
- **`close` 拒关自己的 pane**：注册表里若某行指向你当前的 `$KERO_PANE`，`close` 直接报错，
  确认要关就加 `--force`（实测误关自己的 pane 会让 Kero 重开会话，transcript 还在）。
- **不常驻的 peer 别注册**：`omp -p` 跑完即退，邮件无人消费；`agents gc` 会把它剔掉。
- **成本**：每个常驻 peer 每轮都烧 token，idle 也在计费；任务完就 `close`。
- **身份**：CLI 不猜身份。`reply` 从消息文件取收发方；其余命令用 `--as NAME` 或 `AGENTS_NAME`。
- **跨机器**：把 `AGENTS_ROOT` 指向同步盘，或各机各自 root + orchestrator 汇总；
  `kero -H <host>` 负责在远端起 pane，`agent://` 不出本机。
- 加 PATH（可选）：`export PATH="/d/Projects/agent-peers/bin:$PATH"`。
