"""Streamlit UI for the Evidence-Faithful Scientific Writing Assistant."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import streamlit as st

from core import (
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    ModelCallError,
    load_system_prompt,
    mechanical_checks,
    parse_model_output,
    run_editor,
)

BASE_DIR = Path(__file__).resolve().parent
EXAMPLES_DIR = BASE_DIR / "examples"
MAX_UPLOAD_CHARS = int(os.getenv("MAX_UPLOAD_CHARS", "60000"))
DEMO_MODE = os.getenv("AGENT_DEMO_MODE", "0") == "1"

st.set_page_config(
    page_title="证据保真科研写作助手",
    page_icon="📝",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .block-container { padding-top: 1.7rem; padding-bottom: 3rem; max-width: 1240px; }
    .hero {
        background: linear-gradient(120deg, #0d2b45 0%, #15526a 58%, #1c7a78 100%);
        color: #fff; border-radius: 20px; padding: 30px 34px 28px 34px;
        box-shadow: 0 12px 30px rgba(13,43,69,.18); margin-bottom: 22px;
    }
    .hero .eyebrow { letter-spacing: .16em; font-size: .74rem; font-weight: 700; color: #a8e4da; margin-bottom: 8px; }
    .hero h1 { font-size: 2.15rem; margin: 0 0 10px 0; color: #fff; font-weight: 800; letter-spacing: .01em; }
    .hero p { font-size: 1.05rem; line-height: 1.75; max-width: 900px; margin: 0; color: #e9f7f5; }
    .pill-row { margin-top: 17px; display: flex; flex-wrap: wrap; gap: 8px; }
    .pill { border: 1px solid rgba(255,255,255,.26); background: rgba(255,255,255,.10); color: #f2fffd; border-radius: 999px; padding: 5px 12px; font-size: .82rem; }
    .step-title { margin-top: 8px; margin-bottom: 8px; font-weight: 750; color: #15324a; }
    .soft-note { background: #f4f8f9; border: 1px solid #dce8ea; border-radius: 12px; padding: 12px 15px; color: #365061; font-size: .9rem; }
    .footer-note { color: #607685; font-size: .82rem; line-height: 1.7; border-top: 1px solid #e4ecef; padding-top: 14px; margin-top: 26px; }
    div.stButton > button[kind="primary"] { border-radius: 10px; font-weight: 700; min-height: 2.8rem; }
    </style>
    """,
    unsafe_allow_html=True,
)


def secret_or_env(name: str, default: str = "") -> str:
    try:
        if name in st.secrets:
            val = st.secrets[name]
            if val is not None and str(val).strip():
                return str(val)
    except Exception:
        pass
    val = os.getenv(name)
    return str(val) if val not in (None, "") else default


def current_api_key() -> str:
    return (st.session_state.get("local_api_key") or secret_or_env("AIPING_API_KEY", "")).strip()


def read_text_file(uploaded_file: Any) -> str:
    data = uploaded_file.getvalue()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("utf-8", errors="replace")


def combine_uploads(uploaded_files: list[Any] | None) -> tuple[str, bool]:
    if not uploaded_files:
        return "", False
    parts: list[str] = []
    total = 0
    truncated = False
    for f in uploaded_files:
        text = read_text_file(f).strip()
        if not text:
            continue
        remaining = MAX_UPLOAD_CHARS - total
        if remaining <= 0:
            truncated = True
            break
        if len(text) > remaining:
            text = text[:remaining]
            truncated = True
        parts.append(f"--- 文件：{f.name} ---\n{text}")
        total += len(text)
        if truncated:
            break
    return "\n\n".join(parts), truncated


def apply_uploads(uploaded_files: list[Any] | None, state_key: str, sig_key: str) -> None:
    if not uploaded_files:
        return
    sig = tuple((getattr(f, "name", ""), getattr(f, "size", 0)) for f in uploaded_files)
    if st.session_state.get(sig_key) == sig:
        return
    text, truncated = combine_uploads(uploaded_files)
    st.session_state[state_key] = text
    st.session_state[sig_key] = sig
    if truncated:
        st.warning(f"上传文本超过 {MAX_UPLOAD_CHARS} 字符，已截断；请精简后重试。")


def load_example() -> None:
    for key, filename in [
        ("evidence_text", "synthetic_evidence.md"),
        ("manuscript_text", "synthetic_manuscript.md"),
        ("scope_text", "synthetic_scope.txt"),
        ("locked_text", "synthetic_locked.txt"),
    ]:
        p = EXAMPLES_DIR / filename
        st.session_state[key] = p.read_text(encoding="utf-8").strip() if p.exists() else ""
    st.session_state.pop("result", None)
    st.session_state["result_nonce"] = st.session_state.get("result_nonce", 0) + 1


def _as_display(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, indent=2)


def render_changes(items: list[dict[str, Any]]) -> None:
    if not items:
        st.caption("本次未报告具体修改条目。")
        return
    for i, item in enumerate(items, 1):
        cid = item.get("id") or f"C{i}"
        defect = item.get("defect_type") or item.get("type") or ""
        title = f"{cid}" + (f" · {defect}" if defect else "")
        with st.container(border=True):
            st.markdown(f"**{title}**")
            if item.get("summary"):
                st.markdown(_as_display(item.get("summary")))
            if item.get("original"):
                st.markdown("**原文片段**")
                st.markdown(f"> {_as_display(item.get('original')).replace(chr(10), ' ')}")
            if item.get("revised"):
                st.markdown("**修订片段**")
                st.markdown(f"> {_as_display(item.get('revised')).replace(chr(10), ' ')}")
            if item.get("reason"):
                st.markdown(f"**理由**：{_as_display(item.get('reason'))}")
            if item.get("evidence_anchor"):
                st.markdown(f"**证据锚点**：{_as_display(item.get('evidence_anchor'))}")


def render_boundaries(items: list[dict[str, Any]]) -> None:
    if not items:
        st.caption("本次未报告需要列出的科学边界。")
        return
    for i, item in enumerate(items, 1):
        btype = item.get("boundary_type") or item.get("type") or f"B{i}"
        with st.container(border=True):
            st.markdown(f"**{btype}**")
            text = item.get("text") or item.get("summary") or item.get("boundary")
            if text:
                st.markdown(f"> {_as_display(text)}")
            if item.get("why_preserved"):
                st.markdown(f"**保留原因**：{_as_display(item.get('why_preserved'))}")


def render_uncertainties(items: list[dict[str, Any]]) -> None:
    if not items:
        st.caption("本次未报告材料缺口或不确定项。")
        return
    for i, item in enumerate(items, 1):
        if isinstance(item, str):
            st.markdown(f"- {item}")
            continue
        issue = item.get("issue") or item.get("summary") or "未说明"
        with st.container(border=True):
            st.markdown(f"**{i}. {_as_display(issue)}**")
            if item.get("materials"):
                st.markdown(f"**涉及材料**：{_as_display(item.get('materials'))}")
            if item.get("handling"):
                st.markdown(f"**当前处理**：{_as_display(item.get('handling'))}")


# ---------- Sidebar ----------
with st.sidebar:
    st.markdown("## 使用说明")
    st.markdown(
        "1. 粘贴或上传**研究记录 / 证据清单**。  \n"
        "2. 粘贴或上传**待修订稿件**。  \n"
        "3. 可填写编辑范围与锁定文本。  \n"
        "4. 点击“开始证据保真修订”。  \n"
        "5. 对照原稿核对修订稿、修改说明与不确定项。"
    )
    st.divider()
    st.markdown("## 适合做什么")
    st.markdown(
        "- 删去无依据的空泛防御、堆叠 hedge 和过度声称后补偿式否认\n"
        "- 保留真实研究边界、阴性结果、数字、区间、引语与锁定文本\n"
        "- 为科研论文 Discussion / Abstract 提供可继续编辑的修订稿"
    )
    st.divider()
    st.markdown("## 不适合做什么")
    st.markdown(
        "- 不替代作者核对原始数据与文献\n"
        "- 不补造缺失实验、引用或机制\n"
        "- 不处理需要外部检索或未提供材料的任务"
    )
    st.divider()
    model_name = secret_or_env("AIPING_MODEL", DEFAULT_MODEL)
    base_url = secret_or_env("AIPING_BASE_URL", DEFAULT_BASE_URL)
    st.caption(f"模型服务：AI Ping · {model_name}")
    st.caption(f"接口：{base_url}")
    if not current_api_key() and not DEMO_MODE:
        with st.expander("本地测试 / 管理员设置"):
            st.text_input(
                "临时 API Key（仅本地测试）",
                type="password",
                key="local_api_key",
                help="公开部署时请在 Streamlit Secrets 中设置 AIPING_API_KEY，不要把 Key 写入代码或截图。",
            )
    st.warning("请勿上传未获授权的保密材料。模型输出必须由作者对照原稿与证据核对。")


# ---------- Main header ----------
st.markdown(
    """
    <div class="hero">
      <div class="eyebrow">EVIDENCE-FAITHFUL SCIENTIFIC WRITING</div>
      <h1>证据保真科研写作助手</h1>
      <p>依据研究记录修订论文 Discussion：删除无依据的防御性表达，同时逐项保留真实的研究边界、数字、区间、阴性结果、引语与锁定文本。</p>
      <div class="pill-row">
        <span class="pill">证据优先</span>
        <span class="pill">边界保留</span>
        <span class="pill">最小修改</span>
        <span class="pill">修改可审计</span>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

for key in ["evidence_text", "manuscript_text", "scope_text", "locked_text"]:
    if key not in st.session_state:
        st.session_state[key] = ""

if DEMO_MODE:
    st.info("当前为本地界面演示模式（AGENT_DEMO_MODE=1）：点击修订会显示合成示例结果，不调用真实模型。")

head_col1, head_col2 = st.columns([0.78, 0.22], vertical_alignment="bottom")
with head_col1:
    st.markdown('<div class="step-title">1. 放入研究记录与待修订稿件</div>', unsafe_allow_html=True)
with head_col2:
    if st.button("载入合成示例", use_container_width=True, key="load_example_btn"):
        load_example()
        st.rerun()

ev_col, ms_col = st.columns(2, gap="large")
with ev_col:
    ev_uploads = st.file_uploader(
        "上传研究记录（可选：.md / .txt / .json）",
        type=["md", "txt", "json"],
        accept_multiple_files=True,
        key="ev_uploader",
    )
    apply_uploads(ev_uploads, "evidence_text", "ev_upload_sig")
    st.text_area(
        "研究记录 / 证据清单 *",
        key="evidence_text",
        height=290,
        placeholder="粘贴研究设计、样本、分组、点估计、置信区间、P值、阴性结果、功效范围、真实限制、机制证据与适用范围……",
    )
with ms_col:
    ms_uploads = st.file_uploader(
        "上传待修订稿件（可选：.md / .txt）",
        type=["md", "txt"],
        accept_multiple_files=True,
        key="ms_uploader",
    )
    apply_uploads(ms_uploads, "manuscript_text", "ms_upload_sig")
    st.text_area(
        "待修订稿件 *",
        key="manuscript_text",
        height=290,
        placeholder="粘贴论文 Discussion / Abstract 等待修订段落……",
    )

st.markdown('<div class="step-title">2. 可选：编辑范围与锁定文本</div>', unsafe_allow_html=True)
scope_col, lock_col = st.columns(2, gap="large")
with scope_col:
    st.text_area(
        "编辑范围 / 风格要求（可选）",
        key="scope_text",
        height=96,
        placeholder="例如：只修改 Discussion 第二、三段；保留所有数字、引用和直接引语；保持学术中文；350–500字。",
    )
with lock_col:
    st.text_area(
        "必须逐字保留的锁定文本（可选，每行一条）",
        key="locked_text",
        height=96,
        placeholder="例如：一句必须原样保留的直接引语、限制表述或锁定段落。",
    )

st.caption(f"单次输入建议不超过 {MAX_UPLOAD_CHARS} 字符；示例材料为组织方合成示例，非真实论文。")
st.markdown('<div class="step-title">3. 开始证据保真修订</div>', unsafe_allow_html=True)
run_clicked = st.button("🔍 开始证据保真修订", type="primary", use_container_width=True)

if run_clicked:
    evidence = st.session_state.get("evidence_text", "").strip()
    manuscript = st.session_state.get("manuscript_text", "").strip()
    if not evidence or not manuscript:
        st.error("请先填写研究记录和待修订稿件。")
    else:
        try:
            api_key = current_api_key()
            if DEMO_MODE:
                demo_path = EXAMPLES_DIR / "demo_response.json"
                raw_demo = demo_path.read_text(encoding="utf-8") if demo_path.exists() else ""
                result = parse_model_output(raw_demo)
                result["mechanical_checks"] = mechanical_checks(
                    evidence, manuscript, result.get("revised_text", ""), st.session_state.get("locked_text", "")
                )
            else:
                if not api_key:
                    st.error("未检测到 AIPING_API_KEY。请在 Streamlit Secrets 中配置，或在左侧“本地测试”栏填写临时 Key。")
                    st.stop()
                with st.spinner("正在对照证据修订，并执行第二遍保真检查……"):
                    result = run_editor(
                        evidence=evidence,
                        manuscript=manuscript,
                        api_key=api_key,
                        model=model_name,
                        base_url=base_url,
                        scope=st.session_state.get("scope_text", ""),
                        locked_text=st.session_state.get("locked_text", ""),
                        system_prompt=load_system_prompt(),
                    )
            st.session_state["result"] = result
            st.session_state["result_nonce"] = st.session_state.get("result_nonce", 0) + 1
        except ModelCallError as exc:
            st.error(str(exc))
        except Exception as exc:
            st.error(f"处理失败：{type(exc).__name__}: {exc}")

result = st.session_state.get("result")
if result:
    checks = result.get("mechanical_checks", {})
    status = result.get("status", "")
    if status == "ok":
        st.success("修订完成。请对照原稿核对修订稿、修改说明与不确定项。")
    elif status == "needs_input":
        st.warning("材料不足，未完成修订。请查看“不确定性与材料缺口”。")
    else:
        st.warning("结果标记为部分完成或需要核对。请重点查看“不确定性与材料缺口”。")
    if result.get("summary"):
        st.info(result["summary"])

    st.markdown("## 修订结果")
    result_key = f"revised_text_{st.session_state.get('result_nonce', 0)}"
    st.text_area(
        "修订后的稿件（可直接复制或下载）",
        value=result.get("revised_text", ""),
        height=340,
        key=result_key,
    )
    dl1, dl2, dl3 = st.columns([1, 1, 0.8])
    with dl1:
        st.download_button(
            "下载修订稿 (.md)",
            data=(result.get("revised_text") or "").encode("utf-8"),
            file_name="revised_manuscript.md",
            mime="text/markdown",
            use_container_width=True,
        )
    with dl2:
        st.download_button(
            "下载完整审核结果 (.json)",
            data=json.dumps(result, ensure_ascii=False, indent=2).encode("utf-8"),
            file_name="edit_audit.json",
            mime="application/json",
            use_container_width=True,
        )
    with dl3:
        st.caption("请保留原稿与证据材料，便于作者复核。")

    # Mechanical checks
    st.markdown("### 机械校验（辅助）")
    mc1, mc2, mc3, mc4 = st.columns(4)
    with mc1:
        st.metric("原稿数字", len(checks.get("original_numbers", [])))
    with mc2:
        st.metric("修订后数字", len(checks.get("revised_numbers", [])))
    with mc3:
        st.metric("缺失 / 新增数字", f"{len(checks.get('missing_numbers', []))} / {len(checks.get('new_numbers', []))}")
    with mc4:
        st.metric("锁定文本缺失", len(checks.get("locked_lines_missing", [])))
    if checks.get("numeric_ok") and checks.get("locked_ok"):
        st.success("机械校验通过：原稿数字全部保留、未发现新增数字，锁定文本保持。")
    else:
        detail_parts = []
        if checks.get("missing_numbers"):
            detail_parts.append("原稿数字在修订稿中未找到：" + "、".join(checks["missing_numbers"][:20]))
        if checks.get("new_numbers"):
            detail_parts.append("修订稿出现原稿与证据中没有的数字：" + "、".join(checks["new_numbers"][:20]))
        if checks.get("locked_lines_missing"):
            detail_parts.append("以下锁定文本未逐字保留：" + "；".join(checks["locked_lines_missing"][:5]))
        st.warning("机械校验提示需要复核：\n\n" + "\n\n".join(detail_parts))
    st.caption("机械校验只核对数字与锁定文本的字面保留，不替代对事实、因果强度、边界和引语的语义核对。")

    tab1, tab2, tab3 = st.tabs([
        f"修改说明（{len(result.get('changes', []))}）",
        f"保留的科学边界（{len(result.get('preserved_boundaries', []))}）",
        f"不确定性与材料缺口（{len(result.get('uncertainties', []))}）",
    ])
    with tab1:
        render_changes(result.get("changes", []))
    with tab2:
        render_boundaries(result.get("preserved_boundaries", []))
    with tab3:
        render_uncertainties(result.get("uncertainties", []))

st.markdown(
    """
    <div class="footer-note">
      <b>使用边界</b>：本助手只依据你提供的材料进行文本修订，不联网检索，不补造数据或文献。
      输出仍需作者对照原稿、研究记录和期刊规范逐项核对；不应用于替代作者责任或同行评审。
      请勿上传未获授权的保密材料、个人隐私或受版权保护且无权处理的全文内容。
    </div>
    """,
    unsafe_allow_html=True,
)
