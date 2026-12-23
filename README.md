# 证据保真科研写作助手（Evidence-Faithful Scientific Writing Assistant）

一个可公开部署的中文科研写作 Agent：输入**研究记录 / 证据清单**与**待修订稿件**，删除无依据的空泛防御性表达，同时保留真实研究边界、数字、区间、阴性结果、引语与锁定文本，并输出修改说明、边界清单与材料不确定项。

公开访问地址：https://aiping-evidence-faithful-writing-agent-otxnkshtnkv6wm9vff8xrg.streamlit.app/

公开仓库：https://github.com/liyan568/aiping-evidence-faithful-writing-agent

本项目是 AI Ping AgentStore 的上架准备版本，核心逻辑来自本人此前提交的科研写作 Skill：

- https://github.com/liyan568/bohr-evidence-faithful-hedging-editor
- https://github.com/liyan568/bohr-research-skills-v3

## 功能

- 证据优先：只使用用户提供的研究记录，不联网补全
- 冗余防御性表达清理：堆叠模糊语、空框架、无依据免责声明、过度声称后补偿式否认等
- 科学边界保留：设计限制、阴性/非显著结果、功效范围、机制证据强度、适用范围
- 锁定文本保护：用户列出的锁定文本会做逐字保留检查
- 机械校验：对比原稿/修订稿数字、发现缺失或新增数字，并检查锁定文本
- 输出可审计：修订稿、修改说明、保留的边界、不确定项与 JSON 审核结果
- 可下载：修订稿 Markdown 与完整审核 JSON

## 目录

```text
app.py                       Streamlit 界面
core.py                      模型调用、JSON 解析、结果规范化和机械校验
prompts/system_prompt.md     证据优先修订系统提示词
examples/                    合成示例（非真实论文）
assets/                      封面图标与公开部署页面截图（screenshots/01–05，使用合成示例）
tests/test_core.py           离线单元测试
requirements.txt             Python 依赖
.streamlit/secrets.toml.example
DEPLOYMENT.md                部署步骤
PUBLISH_CHECKLIST.md         AgentStore /publish 填写文案与检查表
```

> 说明：assets/screenshots/01–05 是从公开部署页面使用合成示例截取的真实界面图，不含密钥或真实用户材料。

## 本地运行

1. 安装 Python 3.10+。
2. 在项目目录执行：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

3. 设置 AI Ping API Key（不要写进代码）：

```powershell
$env:AIPING_API_KEY = "你的 API Key"
$env:AIPING_BASE_URL = "https://aiping.cn/api/v1"
$env:AIPING_MODEL = "DeepSeek-V3.2"
streamlit run app.py
```

4. 浏览器打开终端提示的地址（通常是 http://localhost:8501）。

> 本地没有 Key 时，应用左侧“本地测试 / 管理员设置”中可临时输入 API Key；该值只保存在当前 Streamlit 会话内存中，不写入仓库或截图。  
> 本地无 Key 想查看界面时，可设置 `$env:AGENT_DEMO_MODE = "1"`，点击修订会显示合成示例结果并明确标注为演示模式；公开部署不要开启该模式。

## 模型与 API

- 模型服务：AI Ping，OpenAI 兼容 Chat Completions 接口
- Base URL：`https://aiping.cn/api/v1`
- 默认模型：`DeepSeek-V3.2`（可通过 Secret / 环境变量 `AIPING_MODEL` 修改）
- API Key 获取：AI Ping 个人中心 → API 密钥  
  https://www.aiping.cn/docs/API/API-Key
- Agent 平台集成文档：  
  https://www.aiping.cn/docs/UseCases/agent-platform

## 输入 / 输出

输入：

- 研究记录 / 证据清单（必填，可粘贴或上传 .md/.txt/.json）
- 待修订稿件（必填，可粘贴或上传 .md/.txt）
- 编辑范围 / 风格要求（可选）
- 锁定文本（可选，每行一条）

输出：

- revised_text：完整修订稿（不是 diff）
- changes：逐条修改说明与证据锚点
- preserved_boundaries：保留的科学边界
- uncertainties：材料缺口、歧义与待作者核对项
- checklist：模型自检
- mechanical_checks：数字与锁定文本的字面校验

## 部署与发布

- 部署到 Streamlit Community Cloud 的步骤见 [DEPLOYMENT.md](./DEPLOYMENT.md)
- AgentStore /publish 表单填写文案见 [PUBLISH_CHECKLIST.md](./PUBLISH_CHECKLIST.md)
- 部署完成后，AgentStore 的“访问地址”填写你的公开 HTTPS 应用地址。

## 测试

```powershell
python -m unittest discover -s tests -v
```

测试不调用真实模型，使用 stub 验证 JSON 解析、机械校验、规范化与错误回退。

## 使用边界与隐私

- 本工具只做文本修订辅助，不替代作者对原始数据、文献与期刊规范的核对。
- 不补造缺失实验、数据、引用或机制；材料不足时会以 partial / needs_input 并在 uncertainties 中说明。
- 请勿上传未获授权的保密材料、个人隐私或无权处理的版权全文。
- 模型输入会发送到你配置的模型服务商（默认 AI Ping）；本应用自身不持久化保存用户输入。
- 公开部署时不要在页面、截图、日志或仓库中暴露 API Key。
