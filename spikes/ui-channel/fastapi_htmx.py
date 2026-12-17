"""Spike (#45): the Channel form in FastAPI + Jinja2 + HTMX. Run: uvicorn spikes.ui-channel.fastapi_htmx:app (see README)."""
from pathlib import Path

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from newsreel import config_model as cm
from newsreel.util import cfg

HERE = Path(__file__).parent
app = FastAPI()
tpl = Jinja2Templates(directory=HERE / 'templates')
FIELDS = ('name', 'handle', 'promise', 'language', 'timezone', 'audience')


@app.get('/', response_class=HTMLResponse)
def page(request: Request):
    return tpl.TemplateResponse(request, 'channel.html', {'c': cfg('channel'), 'fields': FIELDS, 'result': None})


@app.post('/channel', response_class=HTMLResponse)
def save(request: Request, name: str = Form(''), handle: str = Form(''), promise: str = Form(''),
         language: str = Form(''), timezone: str = Form(''), audience: str = Form('')):
    r = cm.save({'channel': dict(name=name, handle=handle, promise=promise, language=language, timezone=timezone, audience=audience)})
    return tpl.TemplateResponse(request, 'result.html', {'result': r})
