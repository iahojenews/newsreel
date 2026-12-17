"""Spike (#45): the Channel form in NiceGUI. Needs Python >= 3.11 (NiceGUI 4). Run: python nicegui_app.py"""
from nicegui import ui

from newsreel import config_model as cm
from newsreel.util import cfg

FIELDS = ('name', 'handle', 'promise', 'language', 'timezone', 'audience')


@ui.page('/')
def page():
    ui.label('Channel').classes('text-h4')
    inputs = {f: ui.input(f, value=cfg(f'channel.{f}') or '') for f in FIELDS}
    out = ui.column()

    def save():
        r = cm.save({'channel': {f: i.value for f, i in inputs.items()}})
        out.clear()
        with out:
            if r['ok']:
                ui.label('Saved' if r.get('saved') else 'Nothing changed')
            else:
                for e in r['errors']:
                    ui.label(e).classes('text-negative')
    ui.button('Save', on_click=save)


if __name__ in ('__main__', '__mp_main__'):
    ui.run(host='127.0.0.1', port=8766, reload=False, show=False)
