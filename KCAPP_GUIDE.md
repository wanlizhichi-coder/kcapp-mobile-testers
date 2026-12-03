# 刊创 JOURNALTECH — mobile-agent-testers 使用指南

本仓库是 `wanlizhichi-coder/kanchuang-journaltech`（`apps/mobile-x`）的独立私有 AI 测试仓。
通过仓库内置的 `cap-shell/`（Capacitor 6 原生壳）将 `apps/mobile-x` 的 H5 产物自动打成 Android Debug APK 与 iOS Simulator 无签名 `.app`，不污染主业务仓代码。

## 1. 首次一次性初始化（请在本地终端亲自执行）

> 私钥只保存在你本机的 `~/.mobile-agent-testers/`，绝不提交到仓库或发给 AI。

```bash
cd /Users/frank/Development/KCKJ/kcapp-mobile-testers

# 1) 生成加密密钥对、设置 ARTIFACT_PASSPHRASE 与 Claude 令牌，并推送 results_public.pem
./setup.sh

# 2) 配置只读 PAT，允许 workflow 拉取私有主业务仓 wanlizhichi-coder/kanchuang-journaltech
#    在 GitHub -> Settings -> Developer settings -> Fine-grained tokens 创建：
#    仅授权 wanlizhichi-coder/kanchuang-journaltech 的 Contents: Read-only
gh secret set SOURCE_REPO_TOKEN
```

可选：如果想用第三方 Anthropic 兼容接口替代 Claude 订阅/API（例如 OpenRouter / GLM / Kimi 等，**勿选 `fable` 系列**）：

```bash
gh secret set LLM_API_KEY
```

## 2. 常用触发命令

### A. 仅测 Android（推荐日常使用：1x Linux 分钟数，含完整 Capacitor 打包）

```bash
gh workflow run agent-testers.yml \
  -f android_personas=kc_small_a,kc_phd_a \
  -f ios_personas=none
```

### B. 完整双端（默认配置：2 台 Android + 2 台 iOS 模拟器）

> 注意：私有仓库下 macOS Runner 按 10 倍分钟计费，建议发版前再开 iOS。

```bash
gh workflow run agent-testers.yml
```

### C. 快速发版冒烟（18 步精简简报 + Haiku 低成本模型）

```bash
gh workflow run agent-testers.yml \
  -f android_personas=kc_small_a,kc_pad_a \
  -f ios_personas=none \
  -f brief=briefs/kcapp-smoke.md \
  -f model=haiku
```

### D. 仅测线上 H5 移动浏览器（最快、零打包、1x Linux 分钟数）

```bash
gh workflow run agent-testers.yml \
  -f android_personas=none \
  -f ios_personas=none \
  -f web_personas=kc_se_w,kc_pixel_w \
  -f web_url=http://43.143.221.124/
```

### E. 先跑官方 Demo 应用验证流水线（不依赖 `SOURCE_REPO_TOKEN`）

```bash
gh workflow run agent-testers.yml \
  -f source_repo="" \
  -f ref="" \
  -f app_dir=demo-app \
  -f app_id=com.example.tinytodo \
  -f android_build="" \
  -f apk_path="" \
  -f ios_build="" \
  -f ios_app_path="" \
  -f android_personas=anna \
  -f ios_personas=none
```

## 3. 内置刊创专属测试角色（`personas.json`）

| 平台 | 角色 ID | 设备与条件 | 重点测试方向 |
| --- | --- | --- | --- |
| Android | `kc_small_a` | Nexus 5 · Android 11 · 1.3x 字体 · 浅色 | 小屏大字下首页、期刊查询、底栏防裁切 |
| Android | `kc_phd_a` | Pixel 7 · Android 14 · 深色 · 抖动弱网 (`flaky`) | 弱网加载、发现页活动/资讯、重试与防重提 |
| Android | `kc_prof_a` | Pixel 7 · Android 14 · 200% 最大字号 · 高对比 | 极端字号可读性、触控热区、无障碍检查 |
| Android | `kc_pad_a` | Pixel Tablet · Android 14 · 浅色 | 平板宽屏双栏排布与卡片比例 |
| iOS | `kc_se_i` | iPhone SE (3rd) · iOS 18 · 标准字号 · 浅色 | 375px 小屏、安全区与 5 Tab 切换 |
| iOS | `kc_pro_i` | iPhone 16 Pro · iOS 18 · 超大字号 · 浅色 | 全流程走查（讲座/工具/发现/登录校验） |
| iOS | `kc_max_i` | iPhone SE (3rd) · iOS 18 · 最大辅助字号 · 深色 · 高对比 · 减弱动态 | 极限无障碍字号与刘海/底栏冲突 |
| iOS | `kc_pad_i` | iPad Air 11" (M2) · iOS 18 · 浅色 | iPad 宽屏断点、吸顶标题与立像比例 |
| Web | `kc_se_w` | iPhone SE · Safari WebKit · 浅色 | 线上 H5 小屏 WebKit 渲染与溢出检查 |
| Web | `kc_pixel_w` | Pixel 7 · Chrome Chromium · 深色 | 线上 H5 搜索、发现切换与悬浮底栏 |

## 4. 查看进度、解密报告与本地看板

```bash
# 查看运行进度
gh run watch

# 下载并解密最近一次运行结果到 runs/<id>/SUMMARY.md
bash scripts/collect.sh $(gh run list --workflow agent-testers.yml -L 1 --json databaseId -q '.[0].databaseId')

# 打开本地可视化屏幕地图与点击热力图看板（仅在本地运行，数据不出本机）
python3 scripts/dashboard.py runs/<run_id>
```
