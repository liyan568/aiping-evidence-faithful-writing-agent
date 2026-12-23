"""Core logic for Evidence-Faithful Scientific Writing Assistant."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Callable

import requests

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_BASE_URL = os.getenv("AIPING_BASE_URL", "https://aiping.cn/api/v1")
DEFAULT_MODEL = os.getenv("AIPING_MODEL", "DeepSeek-V3.2")
DEFAULT_TIMEOUT = int(os.getenv("AIPING_TIMEOUT", "180"))
DEFAULT_MAX_TOKENS = int(os.getenv("AIPING_MAX_TOKENS", "8000"))

ALLOWED_STATUS = {"ok", "partial", "needs_input"}
NUM_RE = re.compile(r"(?<![A-Za-z0-9_])\d+(?:\.\d+)?%?")
FENCE = chr(96) * 3
FENCE_RE = re.compile(r"^\x60{3}(?:json|markdown|md|text)?\s*|\s*\x60{3}$", re.IGNORECASE | re.DOTALL)


class ModelCallError(RuntimeError):
    """Raised when the model provider call fails."""


def load_system_prompt(path: str | Path | None = None) -> str:
    p = Path(path) if path else BASE_DIR / "prompts" / "system_prompt.md"
    return p.read_text(encoding="utf-8")


def strip_code_fences(text: str) -> str:
    s = (text or "").strip()
    if s.startswith(FENCE) and s.endswith(FENCE):
        s = FENCE_RE.sub("", s).strip()
    return s


def build_user_prompt(evidence: str, manuscript: str, scope: str = "", locked_text: str = "") -> str:
    evidence = (evidence or "").strip()
    manuscript = (manuscript or "").strip()
    scope = (scope or "").strip()
    locked_text = (locked_text or "").strip()
    return f"""请严格按照系统提示，根据以下材料完成一次证据保真修订。

<scope_and_locks>
{scope or "（无额外范围或风格要求）"}
</scope_and_locks>

<locked_text>
{locked_text or "（无锁定文本）"}
</locked_text>

<evidence_record>
{evidence}
</evidence_record>

<manuscript>
{manuscript}
</manuscript>

请完成内部六道检查后，只返回一个有效 JSON 对象。JSON 必须包含：
status, revised_text, summary, changes, preserved_boundaries, uncertainties, checklist。
revised_text 必须是完整可替换的正文，不是 diff；未修改内容原样保留。
不要输出代码围栏、解释性前后缀或 JSON 之外的任何文字。"""


def _extract_content(message: dict[str, Any]) -> str:
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                if isinstance(item.get("text"), str):
                    parts.append(item["text"])
                elif item.get("type") == "output_text" and isinstance(item.get("content"), str):
                    parts.append(item["content"])
        return "\n".join(parts)
    return "" if content is None else str(content)


def call_editor_model(
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    base_url: str = DEFAULT_BASE_URL,
    timeout: int = DEFAULT_TIMEOUT,
    max_tokens: int = DEFAULT_MAX_TOKENS,
) -> str:
    """Call an OpenAI-compatible chat-completions endpoint (AI Ping)."""
    if not api_key:
        raise ModelCallError("未配置 API Key。请在部署环境设置 AIPING_API_KEY，或在本地测试栏填写临时 Key。")
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.2,
        "max_tokens": int(max_tokens),
        "stream": False,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
    except requests.Timeout as exc:
        raise ModelCallError(f"模型请求超时（{timeout} 秒）。请缩短材料或稍后重试。") from exc
    except requests.RequestException as exc:
        raise ModelCallError(f"无法连接模型服务：{exc}") from exc
    if resp.status_code >= 400:
        detail = resp.text[:600].replace("\n", " ")
        raise ModelCallError(f"模型接口返回 HTTP {resp.status_code}：{detail}")
    try:
        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise ValueError("response has no choices")
        msg = choices[0].get("message") or {}
        text = _extract_content(msg)
        if not text.strip():
            raise ValueError("empty message content")
        return text.strip()
    except Exception as exc:
        raise ModelCallError(f"模型返回格式异常：{exc}") from exc


def extract_json_object(text: str) -> tuple[dict[str, Any] | None, str]:
    """Extract the first valid JSON object from model text."""
    s = strip_code_fences(text)
    start = s.find("{")
    if start < 0:
        return None, "no opening brace found"
    decoder = json.JSONDecoder()
    try:
        obj, _ = decoder.raw_decode(s[start:])
        if isinstance(obj, dict):
            return obj, ""
        return None, "decoded JSON is not an object"
    except Exception as first_err:
        end = s.rfind("}")
        if end > start:
            try:
                obj = json.loads(s[start : end + 1])
                if isinstance(obj, dict):
                    return obj, ""
            except Exception:
                pass
        return None, str(first_err)


def _as_items(value: Any, string_key: str = "summary") -> list[dict[str, Any]]:
    if value is None:
        return []
    if isinstance(value, str):
        return [{string_key: value}] if value.strip() else []
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list):
        out: list[dict[str, Any]] = []
        for item in value:
            if isinstance(item, dict):
                out.append(item)
            elif item is not None and str(item).strip():
                out.append({string_key: str(item)})
        return out
    return [{string_key: str(value)}]


def normalize_result(obj: dict[str, Any]) -> dict[str, Any]:
    status = str(obj.get("status", "")).strip()
    if status not in ALLOWED_STATUS:
        status = "ok" if str(obj.get("revised_text", "")).strip() else "partial"
    checklist = obj.get("checklist") if isinstance(obj.get("checklist"), dict) else {}
    return {
        "status": status,
        "revised_text": str(obj.get("revised_text") or ""),
        "summary": str(obj.get("summary") or ""),
        "changes": _as_items(obj.get("changes"), "summary"),
        "preserved_boundaries": _as_items(obj.get("preserved_boundaries"), "text"),
        "uncertainties": _as_items(obj.get("uncertainties"), "issue"),
        "checklist": checklist,
    }


def parse_model_output(text: str) -> dict[str, Any]:
    obj, err = extract_json_object(text)
    if obj is not None:
        return normalize_result(obj)
    fallback_text = strip_code_fences(text)
    return {
        "status": "partial",
        "revised_text": fallback_text,
        "summary": "模型未返回标准 JSON，已将原始输出展示为修订稿；请人工核对格式与内容。",
        "changes": [],
        "preserved_boundaries": [],
        "uncertainties": [
            {
                "issue": f"模型输出不是有效 JSON（{err}）",
                "materials": "model response",
                "handling": "已回退为原始文本，需人工核对格式与内容。",
            }
        ],
        "checklist": {},
    }


def _numbers(text: str) -> list[str]:
    out: list[str] = []
    for m in NUM_RE.finditer(text or ""):
        token = m.group(0)
        if token not in out:
            out.append(token)
    return out


def mechanical_checks(
    evidence_text: str,
    original_text: str,
    revised_text: str,
    locked_text: str = "",
) -> dict[str, Any]:
    """Deterministic safety-net checks; does not replace semantic review."""
    orig_nums = _numbers(original_text)
    rev_nums = _numbers(revised_text)
    ev_nums = _numbers(evidence_text)
    orig_set, rev_set, ev_set = set(orig_nums), set(rev_nums), set(ev_nums)
    missing = [x for x in orig_nums if x not in rev_set]
    new = [x for x in rev_nums if x not in orig_set and x not in ev_set]
    locked_lines = [ln.strip() for ln in (locked_text or "").splitlines() if ln.strip()]
    locked_missing = [ln for ln in locked_lines if ln not in revised_text]
    return {
        "original_numbers": orig_nums,
        "revised_numbers": rev_nums,
        "missing_numbers": missing,
        "new_numbers": new,
        "numeric_ok": not missing and not new,
        "locked_lines_total": len(locked_lines),
        "locked_lines_missing": locked_missing,
        "locked_ok": not locked_missing,
    }


def run_editor(
    evidence: str,
    manuscript: str,
    api_key: str = "",
    model: str = DEFAULT_MODEL,
    base_url: str = DEFAULT_BASE_URL,
    scope: str = "",
    locked_text: str = "",
    system_prompt: str | None = None,
    completion_fn: Callable[[str, str], str] | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    max_tokens: int = DEFAULT_MAX_TOKENS,
) -> dict[str, Any]:
    """Run the editor and attach deterministic checks.

    completion_fn is for tests: it receives (system_prompt, user_prompt) and
    returns raw model text.
    """
    if not (evidence or "").strip() or not (manuscript or "").strip():
        return {
            "status": "needs_input",
            "revised_text": (manuscript or "").strip(),
            "summary": "请先填写研究记录和待修订稿件。",
            "changes": [],
            "preserved_boundaries": [],
            "uncertainties": [
                {
                    "issue": "缺少研究记录或待修订稿件",
                    "materials": "user input",
                    "handling": "不进行修改，等待用户补充材料。",
                }
            ],
            "checklist": {},
            "mechanical_checks": mechanical_checks(evidence, manuscript, manuscript, locked_text),
        }
    system = system_prompt or load_system_prompt()
    user = build_user_prompt(evidence, manuscript, scope=scope, locked_text=locked_text)
    if completion_fn is not None:
        raw = completion_fn(system, user)
    else:
        raw = call_editor_model(
            api_key=api_key,
            model=model,
            system_prompt=system,
            user_prompt=user,
            base_url=base_url,
            timeout=timeout,
            max_tokens=max_tokens,
        )
    result = parse_model_output(raw)
    result["mechanical_checks"] = mechanical_checks(evidence, manuscript, result.get("revised_text", ""), locked_text)
    return result
