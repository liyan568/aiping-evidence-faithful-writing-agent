# 部署与发布步骤

当前已部署地址：https://aiping-evidence-faithful-writing-agent-otxnkshtnkv6wm9vff8xrg.streamlit.app/

目标：把本项目变成一个公开可访问的 HTTPS 网页，然后把该 URL 填到 AgentStore 的 /publish。

## 路线 A：Streamlit Community Cloud（推荐起步）

### 1. 把项目放进公开 GitHub 仓库

在 GitHub 新建一个**公开**仓库，例如：

```text
aiping-evidence-faithful-writing-agent
```

在本项目目录执行（或让 Codex 代你执行）：

```powershell
git init -b main
git add .
git commit -m "Add evidence-faithful scientific writing agent"
gh repo create <你的GitHub用户名>/aiping-evidence-faithful-writing-agent --public --source . --remote origin --push
```

提交前确认：

- `.streamlit/secrets.toml` 没有被提交（.gitignore 已忽略）
- 没有 API Key、手机号、学校账号等敏感信息
- 仓库是 Public

### 2. 在 Streamlit Community Cloud 部署

1. 打开 https://share.streamlit.io/ ，用 GitHub 账号登录
2. 点击 **Create app** / **New app**
3. 选择刚创建的仓库、分支 `main`、入口文件 `app.py`
4. App URL 填一个好记的名字（例如 `evidence-faithful-writing`）
5. 点击 **Deploy**
6. 部署完成后，打开 **App settings → Secrets**，填入：

```toml
AIPING_API_KEY = "你的 AI Ping API Key"
AIPING_BASE_URL = "https://aiping.cn/api/v1"
AIPING_MODEL = "DeepSeek-V3.2"
```

保存后应用会自动重启。不要把 `secrets.toml` 提交到 GitHub，也不要把 Key 发到聊天或截图里。

### 3. 验证公开访问

用 Edge 的无痕窗口打开 `https://<你的应用>.streamlit.app`，确认：

- 不登录也能打开
- 页面上方标题、输入框与按钮正常显示
- 用合成示例点击一次“开始证据保真修订”，得到结果而不是报错
- 没有出现 API Key、手机号等敏感信息

Streamlit Community Cloud 空闲后会休眠，第一次打开可能需等待 20–60 秒唤醒。

## 路线 B：Hugging Face Spaces / ModelScope 创空间 / 自有云服务器

如果 Streamlit Cloud 访问不稳定，也可以：

- Hugging Face Spaces：新建 Space，SDK 选 Streamlit，上传本项目，在 Settings → Variables and secrets 里添加 `AIPING_API_KEY`；
- ModelScope 创空间：创建 Streamlit 应用并配置环境变量；
- 自有服务器 / 容器：`streamlit run app.py --server.port 8501 --server.address 0.0.0.0`，再用 Nginx + HTTPS 反向代理暴露公网地址。

无论哪种方式，必须保证：

1. 公开 HTTPS URL 可直接打开（不要发 localhost / 内网地址）；
2. API Key 只存在服务端环境变量 / Secrets；
3. 页面无第三方未授权素材与个人敏感信息。

## 路线 C：先不部署，在本地运行

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:AIPING_API_KEY = "你的 API Key"
streamlit run app.py
```

本地地址（如 `http://localhost:8501`）不能给 AgentStore 作为访问地址，只用于测试和截图。

## 部署后更新

- 修改代码：提交并 push 到 GitHub，Streamlit Cloud 会自动重新部署
- 修改模型：在 Streamlit Secrets 中改 `AIPING_MODEL` 或 `AIPING_BASE_URL`
- 修改 API Key：在 Streamlit Secrets 更新 `AIPING_API_KEY`
- 不要把 `AGENT_DEMO_MODE=1` 放到公开部署环境
