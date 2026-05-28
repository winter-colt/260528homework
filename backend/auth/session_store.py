from __future__ import annotations

import json
from datetime import datetime

import requests

from backend.config import (
    WEIBO_AUTH_STATE_PATH,
    WEIBO_LOGIN_URL,
    WEIBO_SEARCH_URL,
    WEIBO_VISITOR_URL,
    ensure_data_dirs,
)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


def _default_state() -> dict:
    return {
        "cookie_string": "",
        "last_saved_at": None,
        "last_verified_at": None,
        "last_verify_success": None,
        "last_verify_message": "尚未进行认证校验。",
    }


def _read_state() -> dict:
    ensure_data_dirs()
    if not WEIBO_AUTH_STATE_PATH.exists():
        return _default_state()
    state = json.loads(WEIBO_AUTH_STATE_PATH.read_text(encoding="utf-8"))
    return {**_default_state(), **state}


def _write_state(state: dict) -> None:
    ensure_data_dirs()
    WEIBO_AUTH_STATE_PATH.write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def manual_auth_guide() -> list[str]:
    return [
        "点击微博登录页，在浏览器中完成账号登录与访客验证。",
        "验证完成后，从浏览器开发者工具或 Cookie 导出插件复制当前微博 Cookie 字符串。",
        "回到平台的采集中心，粘贴 Cookie 并保存。",
        "保存后执行一次认证校验；校验通过后，再发起 remote 抓取。",
        "若远程抓取再次提示认证失效，重新完成浏览器验证并更新 Cookie。",
    ]


def build_session_with_saved_cookie() -> requests.Session:
    state = _read_state()
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    cookie_string = state.get("cookie_string", "").strip()
    if cookie_string:
        session.headers["Cookie"] = cookie_string
    return session


def auth_cookie_configured() -> bool:
    return bool(_read_state().get("cookie_string", "").strip())


def build_auth_status() -> dict:
    state = _read_state()
    configured = bool(state.get("cookie_string", "").strip())
    verify_success = state.get("last_verify_success")
    return {
        "configured": configured,
        "verified": verify_success,
        "last_saved_at": state.get("last_saved_at"),
        "last_verified_at": state.get("last_verified_at"),
        "message": (
            state.get("last_verify_message")
            if configured
            else "尚未配置微博人工认证 Cookie，远程抓取暂不可用。"
        ),
        "login_url": WEIBO_LOGIN_URL,
        "visitor_url": WEIBO_VISITOR_URL,
        "search_url_template": WEIBO_SEARCH_URL + "{keyword}",
        "guide": manual_auth_guide(),
        "risk_plan": [
            "先在浏览器完成人工认证，再由平台复用 Cookie 发起低频抓取。",
            "认证失效时不暴力重试，直接中止并提示用户更新认证。",
            "抓取保持单线程顺序执行，并配合随机休眠、有限重试和冷却时间，避免异常探测。",
        ],
    }


def save_manual_cookie(cookie_string: str) -> dict:
    state = _read_state()
    state["cookie_string"] = cookie_string.strip()
    state["last_saved_at"] = datetime.now().isoformat(timespec="seconds")
    state["last_verified_at"] = None
    state["last_verify_success"] = None
    state["last_verify_message"] = "Cookie 已保存，等待校验。"
    _write_state(state)
    return build_auth_status()


def clear_manual_cookie() -> dict:
    state = _default_state()
    state["last_verify_message"] = "已清空本地微博认证信息。"
    _write_state(state)
    return build_auth_status()


def verify_manual_cookie() -> dict:
    state = _read_state()
    cookie_string = state.get("cookie_string", "").strip()
    if not cookie_string:
        state["last_verified_at"] = datetime.now().isoformat(timespec="seconds")
        state["last_verify_success"] = False
        state["last_verify_message"] = "尚未保存 Cookie，无法进行认证校验。"
        _write_state(state)
        return build_auth_status()

    session = build_session_with_saved_cookie()
    verified = False
    message = "校验失败，请重新完成浏览器认证后再更新 Cookie。"

    try:
        response = session.get(WEIBO_VISITOR_URL, timeout=15)
        response.raise_for_status()
        if "Sina Visitor System" in response.text or "passport.weibo" in response.text:
            verified = False
            message = "当前 Cookie 未通过微博访客验证，请重新在浏览器完成认证。"
        else:
            verified = True
            message = "人工认证 Cookie 校验通过，可以尝试 remote 抓取。"
    except requests.RequestException as exc:
        verified = False
        message = f"认证校验请求失败：{exc}"

    state["last_verified_at"] = datetime.now().isoformat(timespec="seconds")
    state["last_verify_success"] = verified
    state["last_verify_message"] = message
    _write_state(state)
    return build_auth_status()
