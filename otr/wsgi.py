from werkzeug.middleware.dispatcher import DispatcherMiddleware
from werkzeug.wrappers import Response

from app import create_app
from publicwhsapp import create_publicwhs_app

otr_app = create_app("otr")
mypen_app = create_app("mypen")
publicwhs_app = create_publicwhs_app()


def root_app(environ, start_response):
    """根路径及未挂载路径：不跳转，返回 404。"""
    response = Response("Not Found", status=404, mimetype="text/plain")
    return response(environ, start_response)


# /otr、/mypen：主库系列；/publicwhs：副库「我们的对外库」
application = DispatcherMiddleware(
    root_app,
    {
        "/otr": otr_app,
        "/mypen": mypen_app,
        "/publicwhs": publicwhs_app,
    },
)

# 兼容：部分工具期望 wsgi:app
app = application
