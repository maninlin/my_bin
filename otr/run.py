import os

from werkzeug.serving import run_simple
from werkzeug.wrappers import Request, Response

from wsgi import application as wsgi_application


def application(environ, start_response):
    """本地开发：访问 / 时跳到 /otr/；生产环境由反向代理挂载 /otr、/mypen、/publicwhs。"""
    req = Request(environ)
    if req.path == "/":
        res = Response("", status=302)
        res.headers["Location"] = "/otr/"
        return res(environ, start_response)
    return wsgi_application(environ, start_response)


if __name__ == "__main__":
    # macOS 上 5000 端口常被 AirPlay 占用
    port = int(os.environ.get("PORT", 5006))
    run_simple(
        "127.0.0.1",
        port,
        application,
        use_debugger=True,
        use_reloader=False,
    )
