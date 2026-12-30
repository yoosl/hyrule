"""Run the desktop map in a disposable, invisible WebView. No game saves required."""
import json
import sys
import tempfile
import time
import traceback
from pathlib import Path
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE/'src'), str(BASE/'.build/deps')]
from client import launch, wait_js
from service import Atlas, Resources


def check_search(win, wait, capture):
    """Drive WebView2's real IME event order, including the final composing input."""
    from System import Action
    js = win.run_js

    def send(command, **payload):
        jobs = []
        win.native.Invoke(Action(lambda:jobs.append(
            win.native.browser.webview.CoreWebView2.CallDevToolsProtocolMethodAsync(
                command, json.dumps(payload)))))
        assert jobs[0].Wait(5000)

    def compose(field, reading, text):
        js(f"$('{field}').focus();$('{field}').select()")
        send('Input.imeSetComposition', text=reading, selectionStart=len(reading), selectionEnd=len(reading))
        assert js(f"$('{field}').value")==reading
        js(f"""$('{field}').dispatchEvent(new KeyboardEvent('keydown',
             {{key:'Enter',isComposing:true,bubbles:true}}))""")
        assert js("!chosen && !atlasWorld.focus && $('pop').hidden")
        send('Input.insertText', text=text)
        assert js(f"$('{field}').value")==text

    # No enabled layers are needed for a full search.
    js("$('worldView').click();$('offWorld').click()")
    compose('worldSearch','shen miao','神庙')
    wait("!dirty && atlasWorld.query==='神庙' && atlasWorld.matches[0]?.t.id==='shrine'")
    assert js("all('#worldList .worldRow').every(b=>b.innerText.includes('神庙'))")
    compose('worldSearch','ping guo','苹果')
    wait("!dirty && atlasWorld.query==='苹果' && atlasWorld.matches[0]?.name==='苹果'")
    assert js("!atlasWorld.enabled.size && groups.length && $('worldList').firstElementChild.offsetHeight>0")
    js("document.querySelector('#worldList .worldRow').click()")
    wait("!flight && !$('pop').hidden && atlasWorld.focus?.name==='苹果'")
    js("closePop();$('worldSearch').select();$('worldSearch').focus()")
    send('Input.insertText', text='制造机 火箭')
    wait("atlasWorld.matches.length && atlasWorld.matches.every(p=>p.t.id==='device'&&p.info.includes('火箭'))")
    compose('worldSearch','jian shi bao lei','监视堡垒')
    wait("!dirty && atlasWorld.matches[0]?.name==='监视堡垒'")
    capture('search')
    js("$('worldSearch').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}))")
    wait("!flight && atlasWorld.focus?.name==='监视堡垒'")
    js("$('worldErase').click()")
    wait("!dirty && !groups.length && !atlasWorld.query && !!$('offWorld')")
    js("$('wardrobeView').click()")
    compose('search','hui yi fu','回忆服')
    wait("query==='回忆服' && visible.some(a=>a.name==='回忆服') && !!$('list').querySelector('[data-go]')")
    js("$('erase').click()")
    wait("!query && !flight && !dirty")
    print('PASS IME search, direct matches, selection, paste, clearing and wardrobe', flush=True)


def check():
    with tempfile.TemporaryDirectory(dir=BASE/'.build', prefix='symbols-') as tmp:
        home = Path(tmp)
        if '--fallback' in sys.argv:
            with patch('service.local_icons', return_value={}):
                assets = Resources()
        else:
            assets = Resources()
        app = Atlas(assets, home, lambda:(home/'empty', None, ''))
        results = []

        def run(win):
            js = win.run_js
            def wait(expr):
                wait_js(win, expr, 20)

            def capture(name):
                if '--screens' not in sys.argv:
                    return
                from System import Action
                from System.IO import FileStream, FileMode
                from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat as Format
                time.sleep(.6)
                folder = BASE/'.build/screens'
                folder.mkdir(exist_ok=True)
                stream = FileStream(str(folder/('symbols-'+name+'.png')), FileMode.Create)
                jobs = []
                try:
                    def take():
                        jobs.append(win.native.browser.webview.CoreWebView2.CapturePreviewAsync(Format.Png, stream))
                    win.native.Invoke(Action(take))
                    assert jobs[0].Wait(7000)
                finally:
                    stream.Dispose()

            try:
                wait("viewReady && desk.ready && atlasWorld.loaded && document.querySelector('.mk')")
                wait("all('.mk img').length>0 && all('.mk img').every(im=>im.naturalWidth)")
                print('Native textures', js('MapSymbols.nativeCount'), flush=True)
                if '--fallback' in sys.argv:
                    assert js('MapSymbols.nativeCount') == 0
                assert js("all('.mk').every(n=>n.querySelector('[data-glyph]') && n.getAttribute('aria-label'))")
                assert js("Object.keys(kinds).every(id=>MapSymbols.kind(id)===id)")
                assert js("new Set(kinds.shop.rows.map(p=>MapSymbols.kind('shop',p.info))).size===5")
                capture('clothes')
                check_search(win,wait,capture)
                # Empty icon layer: passive labels must not reveal shrine locations.
                js("exploreMode(true);$('offWorld').click();flyTo(344,-1009,1.4)")
                wait("!flight && labels && !groups.length && !selected && !atlasWorld.focus")
                names=js("""(()=>{
                    const fill=ctx.fillText,labels=[]
                    try{ctx.fillText=name=>labels.push(name);drawLand()}
                    finally{ctx.fillText=fill}
                    return labels
                })()""")
                assert '河畔驿站' in names and '塔吉卡兹神庙' not in names,names
                js("""exploreMode(true);atlasWorld.expanded=new Set(families.keys())
                   atlasWorld.enabled=new Set(['shrine','tower','root','stable','town','cave','well','device','tear'])
                   worldRefresh(true);flyTo(0,0,.225)""")
                wait("!flight && all('.worldMark').length>10 && all('.kindLabel img').length===Object.keys(kinds).length")
                wait("all('.mapGlyph').every(im=>im.complete && im.naturalWidth)")
                print('Categories and markers', js("[Object.keys(kinds).length,all('.worldMark').length]"), flush=True)
                capture('ground')
                js("""window.sample=kinds.shrine.rows.find(p=>p.l==='ground')
                   atlasWorld.connected=true;atlasWorld.done.add(sample.rule);atlasWorld.missing.delete(sample.rule)
                   atlasWorld.category='shrine';worldRefresh(true);inspectPlace(sample)""")
                wait("!flight && document.querySelector('.worldMark.target.complete [data-glyph=shrine]')?.naturalWidth")
                assert js("""getComputedStyle(document.querySelector('.worldMark.target'),':after').content!=='none'""")
                assert js("!$('pop').hidden && $('pop').querySelector('h3').textContent.includes(sample.name)")
                capture('focus')
                js("atlasWorld.hide=true;worldRefresh(true)")
                wait("!atlasWorld.pins.includes(sample) && !document.querySelector('.worldMark.target')")
                for layer, kind in [('depths','root'), ('sky','shrine')]:
                    js(f"""atlasWorld.hide=false;atlasWorld.category='{kind}'
                        document.querySelector('[data-layer={layer}]').click();worldRefresh(true)""")
                    wait(f"""!flight && layer==='{layer}' && document.querySelector('.worldMark [data-glyph={kind}]')?.naturalWidth""")
                    capture(layer)
                results.append('ok')
            except Exception:
                results.append(traceback.format_exc())
            finally:
                win.destroy()

        launch(app, run, True)
        assert results == ['ok'], results
        print('PASS map symbols, shops, completion, selection, filters and all layers')


if __name__ == '__main__':
    check()
