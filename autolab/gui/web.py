"""Role-authenticated FastAPI application for AutoLab's portals."""
from __future__ import annotations

import html
import secrets
from urllib.parse import parse_qs

import gradio as gr
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from autolab.data.portal_store import SESSION_TTL_SECONDS, PortalStore
from autolab.gui.app import build_app
from autolab.gui.portals import (
    SESSION_COOKIE,
    build_student_portal,
    build_teacher_portal,
)

_PAGE_CSS = """
:root { color-scheme: light; font-family: Inter, ui-sans-serif, system-ui, sans-serif; }
* { box-sizing: border-box; }
body { margin: 0; color: #172033; background: #f4f7fb; }
.shell { max-width: 1080px; margin: 0 auto; padding: 48px 24px; }
.hero { border-radius: 24px; padding: 44px; color: white;
  background: linear-gradient(120deg, #172554, #1d4ed8 58%, #0891b2);
  box-shadow: 0 24px 60px #10245226; }
.eyebrow { text-transform: uppercase; letter-spacing: .16em; font-size: .76rem;
  font-weight: 700; opacity: .8; }
h1 { margin: 12px 0; font-size: clamp(2.2rem, 6vw, 4rem); line-height: 1.03; }
.hero p { max-width: 690px; color: #e0f2fe; font-size: 1.08rem; line-height: 1.6; }
.cards { display: grid; grid-template-columns: repeat(auto-fit,minmax(230px,1fr));
  gap: 18px; margin: 24px 0; }
.card { background: white; border: 1px solid #e4eaf3; border-radius: 18px;
  padding: 24px; box-shadow: 0 10px 24px #1725540a; }
.card h2 { margin: 0 0 8px; color: #172554; }
.card p, .muted { color: #58677f; line-height: 1.55; }
a.button, button { display: inline-block; border: 0; border-radius: 10px;
  padding: 12px 17px; color: white; background: #2563eb; font: inherit;
  font-weight: 700; text-decoration: none; cursor: pointer; }
a.button.secondary { color: #1d4ed8; background: #eaf1ff; }
.form-card { max-width: 480px; margin: 5vh auto; background: white;
  border: 1px solid #e4eaf3; border-radius: 20px; padding: 32px;
  box-shadow: 0 16px 48px #17255412; }
label { display: block; margin: 16px 0 6px; font-size: .92rem; font-weight: 650; }
input { width: 100%; padding: 12px 13px; border: 1px solid #cad4e3;
  border-radius: 9px; font: inherit; }
input:focus { outline: 3px solid #bfdbfe; border-color: #2563eb; }
.form-card button { width: 100%; margin-top: 20px; }
.error { border-radius: 8px; padding: 12px; color: #991b1b; background: #fef2f2; }
.note { margin-top: 24px; border-left: 4px solid #0e7490; padding: 12px 16px;
  color: #43536b; background: #ecfeff; border-radius: 0 10px 10px 0; }
.footer { padding: 12px 0; color: #64748b; font-size: .9rem; }
@media (max-width: 600px) { .shell { padding: 22px 14px; } .hero { padding: 28px; } }
"""


def _page(content: str, *, title: str = "AutoLab") -> HTMLResponse:
    return HTMLResponse(
        f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#172554">
<title>{html.escape(title)}</title><style>{_PAGE_CSS}</style></head>
<body>{content}</body></html>"""
    )


def _login_page(role: str, error: str = "") -> HTMLResponse:
    is_student = role == "student"
    title = "Student sign in" if is_student else "Teacher sign in"
    username_field = (
        '<label for="student_id">Student ID</label>'
        '<input id="student_id" name="student_id" required maxlength="64" '
        'autocomplete="username">'
        if is_student
        else '<label for="username">Username</label>'
        '<input id="username" name="username" value="teacher" required '
        'autocomplete="username">'
    )
    fields = username_field + (
        '<label for="password">Password</label>'
        '<input id="password" name="password" type="password" required '
        'autocomplete="current-password">'
    )
    extra = (
        '<p class="muted">Accounts are created by your instructor. '
        '<a href="/activate">Activate a roster account</a>.</p>'
        if is_student
        else '<p class="muted">Teacher access is managed on this installation.</p>'
    )
    error_html = f'<p class="error">{html.escape(error)}</p>' if error else ""
    content = f"""
<main class="shell"><section class="form-card">
<p class="eyebrow">AutoLab secure portal</p><h1>{title}</h1>
{error_html}<form method="post" action="/login/{role}">
{fields}<button type="submit">Sign in</button></form>{extra}
<p class="footer"><a href="/">← Back to AutoLab</a></p>
</section></main>"""
    return _page(content, title=f"AutoLab · {title}")


def _activation_page(error: str = "", success: bool = False) -> HTMLResponse:
    message = (
        '<p class="note">Account activated. You can now sign in.</p>'
        if success
        else (
            f'<p class="error">{html.escape(error)}</p>'
            if error else
            '<p class="muted">Use the one-time activation code provided by your instructor.</p>'
        )
    )
    content = f"""
<main class="shell"><section class="form-card">
<p class="eyebrow">Student onboarding</p><h1>Activate account</h1>{message}
<form method="post" action="/activate">
<label for="student_id">Student ID</label>
<input id="student_id" name="student_id" required maxlength="64" autocomplete="username">
<label for="activation_code">One-time activation code</label>
<input id="activation_code" name="activation_code" required autocomplete="off">
<label for="password">Create a password (12+ characters)</label>
<input id="password" name="password" type="password" required minlength="12"
maxlength="1024" autocomplete="new-password">
<button type="submit">Activate account</button></form>
<p class="footer"><a href="/login/student">← Student sign in</a></p>
</section></main>"""
    return _page(content, title="AutoLab · Activate account")


def _form_values(body: bytes) -> dict[str, str]:
    parsed = parse_qs(body.decode("utf-8", errors="replace"), keep_blank_values=True)
    return {key: values[0] for key, values in parsed.items()}


def _home_page(auth_session: dict | None = None) -> HTMLResponse:
    sign_out = (
        '<form method="post" action="/logout"><button type="submit">Sign out</button></form>'
        if auth_session
        else ""
    )
    content = f"""
<main class="shell">
<section class="hero"><p class="eyebrow">University lab learning</p>
<h1>AutoLab</h1><p>One secure workspace for lab submissions, instructor review,
and evidence-based assessment.</p>
<a class="button" href="/login/student">Student sign in</a>
<a class="button secondary" href="/login/teacher">Teacher sign in</a></section>
<aside class="note">Student files remain on this server. Automated integrity signals
are advisory only and must never trigger an automatic penalty. Campus access must
be behind HTTPS; the current launch configuration remains local-only.</aside>
<footer class="footer">AutoLab is a research prototype. Course-specific results
require local manuals, rubrics, data, and evaluation.</footer>
{sign_out}</main>"""
    return _page(content, title="AutoLab · Secure lab portals")


def create_web_app(
    teacher_password: str,
    store: PortalStore | None = None,
    *,
    secure_cookies: bool = False,
) -> FastAPI:
    if not teacher_password or not teacher_password.strip():
        raise ValueError("A non-empty teacher portal password is required.")

    store = store or PortalStore()
    app = FastAPI(title="AutoLab")

    @app.middleware("http")
    async def protect_portal_routes(request: Request, call_next):
        path = request.url.path
        required_role = None
        if path == "/student" or path.startswith("/student/"):
            required_role = "student"
        elif path in {"/teacher", "/research"} or path.startswith(
            ("/teacher/", "/research/")
        ):
            required_role = "teacher"
        if required_role is None:
            return await call_next(request)

        auth_session = store.get_auth_session(
            request.cookies.get(SESSION_COOKIE)
        )
        if auth_session is None:
            return RedirectResponse(
                f"/login/{required_role}", status_code=303
            )
        if auth_session["role"] != required_role:
            return Response("This account cannot access that portal.", status_code=403)
        request.state.auth_session = auth_session
        return await call_next(request)

    def set_session_cookie(response: Response, token: str) -> None:
        response.set_cookie(
            SESSION_COOKIE,
            token,
            max_age=SESSION_TTL_SECONDS,
            httponly=True,
            secure=secure_cookies,
            samesite="lax",
            path="/",
        )

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        return _home_page(
            store.get_auth_session(request.cookies.get(SESSION_COOKIE))
        )

    @app.get("/login/student", response_class=HTMLResponse)
    def student_login_page():
        return _login_page("student")

    @app.post("/login/student", response_class=HTMLResponse)
    async def student_login(request: Request):
        values = _form_values(await request.body())
        account = store.authenticate_student(
            values.get("student_id", ""), values.get("password", "")
        )
        if account is None:
            response = _login_page("student", "Student ID or password is incorrect.")
            response.status_code = 401
            return response
        token = store.create_auth_session("student", account["student_id"])
        response = RedirectResponse("/student/", status_code=303)
        set_session_cookie(response, token)
        return response

    @app.get("/login/teacher", response_class=HTMLResponse)
    def teacher_login_page():
        return _login_page("teacher")

    @app.post("/login/teacher", response_class=HTMLResponse)
    async def teacher_login(request: Request):
        values = _form_values(await request.body())
        valid_user = values.get("username", "") == "teacher"
        valid_password = secrets.compare_digest(
            values.get("password", ""), teacher_password
        )
        if not (valid_user and valid_password):
            response = _login_page("teacher", "Username or password is incorrect.")
            response.status_code = 401
            return response
        token = store.create_auth_session("teacher", "teacher")
        response = RedirectResponse("/teacher/", status_code=303)
        set_session_cookie(response, token)
        return response

    @app.get("/activate", response_class=HTMLResponse)
    def activate_page():
        return _activation_page()

    @app.post("/activate", response_class=HTMLResponse)
    async def activate_student(request: Request):
        values = _form_values(await request.body())
        try:
            store.activate_student_account(
                values.get("student_id", ""),
                values.get("activation_code", ""),
                values.get("password", ""),
            )
        except ValueError as exc:
            response = _activation_page(str(exc))
            response.status_code = 400
            return response
        return _activation_page(success=True)

    @app.post("/logout")
    def logout(request: Request):
        token = request.cookies.get(SESSION_COOKIE)
        store.revoke_auth_session(token)
        response = RedirectResponse("/", status_code=303)
        response.delete_cookie(
            SESSION_COOKIE, path="/", secure=secure_cookies, httponly=True,
            samesite="lax",
        )
        return response

    gr.mount_gradio_app(
        app,
        build_student_portal(store),
        path="/student",
        server_name="127.0.0.1",
        max_file_size="25mb",
    )
    gr.mount_gradio_app(
        app,
        build_teacher_portal(store),
        path="/teacher",
        server_name="127.0.0.1",
        max_file_size="25mb",
    )
    gr.mount_gradio_app(
        app,
        build_app(),
        path="/research",
        server_name="127.0.0.1",
    )
    return app


