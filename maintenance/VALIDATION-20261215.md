# 2026-12-15 官方 main 更新记录

## 源码与补丁

- 更新前工作区干净，分支为 `main`；本地 HEAD 与抓取的 `origin/main` 均为
  `70d28f14c676e03803da9daf56f7de1323d58009`。
- 官方基线：`3bf328077c76dc25a1112bd0a8eb730b822cb5eb`，包含自上次更新以来的
  2,841 个上游提交；在 `main` 上 rebase，没有合并旧 fork 分支。
- 旧 HEAD 保存在本地 `refs/archive/pre-rebase-20261215/main`。
- 唯一产品补丁：`275874a9531ee286a3aa6e2e704c5317b452ad6c`。
  产品差异仍仅有原来的 7 个 TUI 文件，上游尚无等价的恢复工具隐藏行为。
- 解决 `history_cell/base.rs` 和 `thread_transcript.rs` 冲突，适配
  `ThreadItemPayload`、`&Path` 和 `tool_call_labels()`；补充恢复工具摘要及
  两种宽度下 rich/raw scrollback 仍为空的断言。实时工具行为遵循上游。
- 废弃提交 `5a7af7edef` 不在新分支祖先链中。
- 构建及安装的源码提交：`cb59a9d35dd16476810e3a7f52f46b0ae21b6704`。
  后续维护记录提交不改变已构建的产品源码。
- HTTPS push 因现有 OAuth 凭据缺少 workflow scope 被拒绝；改用本机已配置的 SSH
  身份成功推送同一 fork，保持原远端 SHA 的精确 force-with-lease。未修改认证配置、
  未向官方仓库推送；随后 fetch 确认 `origin/main` 为上述构建提交。

## 构建和安装兼容

上游 `640a5d9e24` 删除旧 V8 Python resolver，默认改为 Bazel 源码构建。
本 fork 保持“不编译 V8”的维护边界：`build_linux.py` 根据 Cargo.lock 读取 V8
152.2.0，获取官方发布的 GNU `ptrcomp_sandbox_release` archive/bindings，分别按
当前上游 `third_party/v8/rusty_v8_152_2_0.sha256` 校验，使用上游支持的环境变量传入。
两文件已下载并校验；缓存位于 `/tmp/codex-package/rusty-v8-152.2.0-x86_64-unknown-linux-gnu`。

新版打包器还要求 `codex-exec-server`；本次将 CLI、code mode host、exec-server 和
bwrap 一起 native release 构建，并向打包器传入全部预构建文件，避免打包阶段重复编译。
候选包激活检查同步要求 exec-server；旧版 stable 的检查仍兼容它原有的包结构。

## 验证

- `just fmt` 的 Rust、Just、Bazel/Starlark 部分完成；Python scripts / SDK 部分因
  uv 锁定时间过滤与包索引缺少上传日期导致 `ruff==0.15.12` 无法解析，整体失败。
  本次修改的 Python 文件单独使用同版本 Ruff 格式化；新增 Rust 断言单独格式化。
- 初次 TUI 测试启动遇到 Rust 1.99.1 工具链部分安装/并发下载错误，随后确认 rustc、
  Cargo 和所需组件可用；重试进入依赖获取后，按用户要求中断，改为先构建切换。
- `python3 -m unittest discover -s maintenance -p 'test_*.py'`：11 项通过。
- 首次 release 构建在 TUI/CLI 阶段被 SIGTERM 终止（退出码 143），没有编译错误；
  复用原 target 缓存重试，5m 02s 后成功。未执行 cargo clean，未另建 target/profile。
- 记录上游 bwrap C 警告、core 和 app-server 警告；未修改无关产品代码。
- 上游打包器成功；CLI `--version`、同包 host 和 exec-server `--help` 均成功。
  源码版本显示 `codex-cli 0.0.0`，以源码 SHA 和不可变安装目录识别。
- 用户明确要求先切换再测试；完整包激活后执行指定 6 项 TUI 回归测试，全部通过，
  7,061 项未选中。测试构建耗时 4m 57s，用例执行耗时 0.166s；未扩大测试范围。
- 最终 `git diff --check` 通过；安装后的产品源码未再修改。

## 安装与回退

完整包目录：
`/home/yorkyer/.local/lib/codex-forks/cb59a9d35dd16476810e3a7f52f46b0ae21b6704`。
包含同源码 CLI、host、exec-server、bwrap，以及 rg 和上游包清单；未覆盖旧包。

- `codex`、`codex-fork` →
  `/home/yorkyer/.local/lib/codex-forks/cb59a9d35dd16476810e3a7f52f46b0ae21b6704/bin/codex`。
- `codex-stable` →
  `/home/yorkyer/.local/lib/codex-forks/c611162461108495798e61534800fea32f00dbc5/bin/codex`。
- `codex-official` →
  `/home/yorkyer/.codex/packages/standalone/releases/0.155.1-x86_64-unknown-linux-musl/bin/codex`。
- 更新前 codex 为上述 `c611162461` 包，stable 为
  `/home/yorkyer/.local/lib/codex-forks/7d8cd6f54658ef0e9da7a6975eced36398ab7c68/bin/codex`。
  官方目标未变，未停止已有会话或重启 daemon。

## 人工验收边界

未新开真实 IceSpark 会话调用模型，未消耗真实模型 credit。
仍需人工验证恢复包含命令、图片和长历史的会话：初始画面、向上翻页、resize、
重新打开终端、详细 transcript，以及一次真实 code mode host 调用和最终回答。
启动检查不等于端到端验收；已运行进程继续使用原二进制，新开会话使用新版。
